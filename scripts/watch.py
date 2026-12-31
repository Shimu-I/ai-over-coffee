#!/usr/bin/env python3
"""The health checker: was today's paper sent, and do the parts around it work?

.github/workflows/health.yml runs it several times a day. It saves the result for the notebook page, and emails you when
it finds something new. It uses only Python itself, so a broken library cannot break the checker.
It also puts each PDF in the notebook's archive, because GitHub deletes them after 90 days (`--keep` does only that).
"""

from __future__ import annotations

import base64
import io
import json
import os
import sys
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable, Mapping
from datetime import date, datetime, time as dtime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from aoc.delivery.mailer import MailSettings, build_plain_message, send_email  # noqa: E402
from aoc.names import day_of, rename  # noqa: E402

TZ = ZoneInfo("Asia/Dhaka")
DUE = dtime(6, 40)                  # by now the 06:00 start, or GitHub's own, should have sent the paper
KEY_HELP = "https://github.com/Shimu-I/ai-over-coffee/blob/master/docs/MORNING-KEY.md"
FREE_SPACE = 500_000_000           # Supabase's free plan
WEEKLY = {"key", "space", "sources"}      # not urgent: emailed once a week, not once a day
Fetch = Callable[..., Any]


class Unreachable(Exception):
    pass


def fetch(url: str, headers: Mapping[str, str] | None = None, body: Any = None, method: str | None = None) -> Any:
    """The answer as JSON (or None if it is not JSON). Errors never repeat the request, which can hold a key."""
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers=dict(headers or {}), method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        raise Unreachable(f"error {exc.code}") from None
    except (OSError, ValueError) as exc:
        raise Unreachable(type(exc).__name__) from None
    try:
        return json.loads(raw)
    except ValueError:
        return None


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kw: Any) -> None:
        return None


def download(url: str, headers: Mapping[str, str]) -> bytes:
    """GitHub answers with a temporary address elsewhere, which must not be sent our GitHub token."""
    try:
        try:
            with urllib.request.build_opener(_Stay).open(urllib.request.Request(url, headers=dict(headers)), timeout=20) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            place = exc.headers.get("Location", "")
            if exc.code not in (301, 302, 303, 307, 308) or not place.startswith("https://"):
                raise Unreachable(f"error {exc.code}") from None
        with urllib.request.urlopen(place, timeout=60) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        raise Unreachable(f"error {exc.code}") from None
    except (OSError, ValueError) as exc:
        raise Unreachable(type(exc).__name__) from None


class Watch:
    def __init__(self, env: Mapping[str, str], now: datetime, get: Fetch = fetch, site: dict[str, str] | None = None,
                 grab: Callable[..., bytes] = download) -> None:
        self.grab = grab
        self.env, self.get, self.now = env, get, now.astimezone(TZ)
        self.day = self.now.date().isoformat()
        self.repo = f"https://api.github.com/repos/{env['GITHUB_REPOSITORY']}/actions"
        self.site = site if site is not None else json.loads((ROOT / "site" / "config.json").read_text(encoding="utf-8"))
        self.notes_key = env.get("AOC_NOTES_KEY", "").strip()
        self.sent = False

    def github(self, path: str, **kw: Any) -> Any:
        return self.get(f"{self.repo}/{path}", {"Authorization": f"Bearer {self.env['GH_TOKEN']}", "Accept": "application/vnd.github+json"}, **kw)

    def notes(self, name: str, /, **args: Any) -> Any:
        return self.get(f"{self.site['api']}/rest/v1/rpc/{name}", {"Content-Type": "application/json", "apikey": self.site["key"]},
                        body={"k": self.notes_key, **args})

    def clock(self, stamp: str) -> str:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(TZ).strftime("%H:%M")

    # Each check answers (state, detail, link). The states are ok, wait and bad.
    def paper(self) -> tuple[str, str, str]:
        made = self.made(self.day)
        if made:
            self.sent = True
            return "ok", f"Sent at {self.clock(min(a['created_at'] for a in made))}.", ""
        start = datetime.combine(self.now.date(), dtime(0), tzinfo=TZ).astimezone(timezone.utc)
        runs = self.github(f"workflows/daily.yml/runs?per_page=20&created=%3E%3D{start:%Y-%m-%dT%H:%M:%SZ}")["workflow_runs"]
        if any(r["status"] != "completed" for r in runs):
            return "wait", "It is being made right now.", ""
        if self.now.time() < DUE:
            return "wait", "Not due yet. It comes at about 06:00.", ""
        if not runs:
            return "bad", "Not sent. No run has started today.", ""
        return "bad", f"Not sent. The last try, at {self.clock(runs[0]['created_at'])}, did not work.", runs[0]["html_url"]

    def made(self, day: str) -> list[dict[str, Any]]:
        """This project's own PDFs of that day; a stranger's pull request can upload some too, and those do not count."""
        return [a for a in self.github(f"artifacts?name=edition-{day}&per_page=100")["artifacts"]
                if (run := a.get("workflow_run") or {}).get("head_branch") in ("master", "main")
                and run.get("head_repository_id") == run.get("repository_id") and not a.get("expired")]

    def keep(self, again: str = "") -> tuple[int, list[str]]:
        """Put every PDF that GitHub still has, and the notebook does not, in the notebook. Returns how many it holds now."""
        kept, failed = 0, []
        oldest = (self.now - timedelta(days=89)).date().isoformat()
        for p in self.notes("nb_papers"):
            if p["kept"] and p["day"] != again:
                kept += 1
                continue
            if p["day"] < oldest:
                continue
            try:
                made = self.made(p["day"])
                if not made:
                    continue
                newest = max(made, key=lambda a: a["created_at"])
                raw = self.grab(f"{self.repo}/artifacts/{newest['id']}/zip", {"Authorization": f"Bearer {self.env['GH_TOKEN']}"})
                with zipfile.ZipFile(io.BytesIO(raw)) as z:
                    name = next(n for n in z.namelist() if day_of(n) == p["day"])
                    pdf = z.read(name)
                self.notes("nb_keep", d=p["day"], name=rename(name, p["serial"], p["title"]), pdf=base64.b64encode(pdf).decode())
                kept += 1
            except (Unreachable, zipfile.BadZipFile, KeyError, StopIteration) as exc:
                d = date.fromisoformat(p["day"])
                failed.append(f"{d.day} {d:%B} ({exc if isinstance(exc, Unreachable) else type(exc).__name__})")
        return kept, failed

    def archive(self) -> tuple[str, str, str]:
        kept, failed = self.keep()
        if failed:
            return "bad", f"Could not be added: {', '.join(failed[:5])}. It is tried again at the next check.", ""
        return "ok", f"{kept} {'paper is' if kept == 1 else 'papers are'} ready to open on any day.", ""

    def switched_on(self) -> tuple[str, str, str]:
        state = self.github("workflows/daily.yml")["state"]
        if state == "active":
            return "ok", "The daily job is switched on.", ""
        if state == "disabled_inactivity":       # GitHub does this after 60 days without changes to the project
            self.github("workflows/daily.yml/enable", method="PUT")
            return "ok", "GitHub had switched the daily job off, so it was switched back on.", ""
        return "bad", "The daily job is switched off on GitHub.", f"https://github.com/{self.env['GITHUB_REPOSITORY']}/actions/workflows/daily.yml"

    def starter(self) -> tuple[str, str, str]:
        if self.env.get("STARTED_BY") != "supabase":
            since = (self.now - timedelta(hours=26)).astimezone(timezone.utc)
            runs = self.github(f"workflows/health.yml/runs?per_page=30&created=%3E%3D{since:%Y-%m-%dT%H:%M:%SZ}")["workflow_runs"]
            if not any("supabase" in (r.get("display_title") or "") for r in runs):
                return "bad", "Supabase has started nothing for a day. Its GitHub key may have expired.", KEY_HELP
        return "ok", "Supabase can start the paper at 06:00.", ""

    def upkeep(self) -> list[dict[str, str]]:
        """Slow problems, told well ahead: the key's end, the space, and news sources that stopped working."""
        out = []

        def add(name: str, title: str, detail: str, link: str = "") -> None:
            out.append({"id": name, "name": title, "state": "bad", "detail": detail, "link": link})
        try:
            system = self.notes("nb_system") or {}
            if system.get("key_ends"):
                ends = datetime.strptime(system["key_ends"].replace(" UTC", ""), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                left = (ends - self.now).days
                if left <= 20:
                    add("key", "GitHub key", f"The key for the 6:00 start ends in {max(left, 0)} days. Make a new one.", KEY_HELP)
            full = round(100 * system.get("bytes", 0) / FREE_SPACE)
            if full >= 75:
                add("space", "Notebook space", f"{full}% full. New PDFs stop being added at 90%; the paper itself goes on.")
            today = self.notes("nb_range", d1=self.day, d2=self.day)["editions"]
            news = next((i for i in today[0]["items"] if i["kind"] == "sources"), None) if today else None
            if news and (4 * len(news["failing"]) >= news["tried"] or 2 * news["ok"] < news["tried"]):
                names = ", ".join(news["failing"][:6]) or "different ones"
                add("sources", "News sources", f"Only {news['ok']} of {news['tried']} answered today. Not working for days: {names}.")
        except (Unreachable, KeyError, TypeError, ValueError, IndexError) as exc:
            print(f"upkeep not checked: {type(exc).__name__}")       # the storage has its own check
        return out

    def notebook(self) -> tuple[str, str, str]:
        found = self.notes("nb_range", d1=self.day, d2=self.day)["editions"]
        if found:
            return "ok", "Today's paper is in your notebook.", ""
        return ("bad", "It works, but today's paper is not in it.", "") if self.sent else ("ok", "It answers.", "")

    def page(self) -> tuple[str, str, str]:
        self.get(self.site["page"])
        return "ok", "The page opens.", ""

    def run(self) -> list[dict[str, str]]:
        todo = [("paper", "Today's paper", self.paper), ("job", "The daily job", self.switched_on)]
        if self.notes_key and self.site.get("api"):
            todo += [("starter", "The 6:00 start", self.starter), ("notebook", "Notebook storage", self.notebook),
                     ("archive", "Past papers", self.archive), ("page", "Notebook page", self.page)]
        out = []
        for name, title, check in todo:
            try:
                state, detail, link = check()
            except Unreachable as exc:
                state, detail, link = "bad", f"It could not be checked: {exc}.", ""
            except (KeyError, TypeError, ValueError, IndexError) as exc:
                state, detail, link = "bad", f"It gave an answer that makes no sense ({type(exc).__name__}).", ""
            out.append({"id": name, "name": title, "state": state, "detail": detail, "link": link})
        return out + (self.upkeep() if self.notes_key and self.site.get("api") else [])

    def already_mailed(self) -> set[str]:
        """What you were told about lately, so the same problem is emailed once a day (or once a week)."""
        told: set[str] = set()
        try:
            for r in self.notes("nb_health") if self.notes_key else []:
                age = (self.now.date() - datetime.fromisoformat(r["at"]).astimezone(TZ).date()).days
                told |= {m for m in r["report"].get("mailed") or [] if age < (7 if m in WEEKLY else 1)}
        except (Unreachable, KeyError, TypeError, ValueError):
            pass
        try:                                      # the daily run emails its own error
            if self.github(f"artifacts?name=alert-{self.day}")["total_count"]:
                told.add("paper")
        except (Unreachable, KeyError, TypeError):
            pass
        return told


def compose(checks: list[dict[str, str]], run_url: str, page: str) -> tuple[str, str]:
    bad = [c for c in checks if c["state"] == "bad"]
    paper = any(c["id"] == "paper" for c in bad)
    subject = "AI Over Coffee: today's paper was not sent" if paper else "AI Over Coffee: the health check found a problem"
    lines = ["The health check found this:", ""]
    for c in bad:
        lines += [f"PROBLEM  {c['name']}: {c['detail']}"] + ([f"         {c['link']}"] if c["link"] else [])
    fine = [c for c in checks if c["state"] != "bad"]
    if fine:
        lines += ["", "The rest:"] + [f"  {c['name']}: {c['detail']}" for c in fine]
    if paper:
        lines += ["", "The paper is tried again until about 15:17 Dhaka time."]
    lines += ["", "The same problem is emailed once a day at most.", f"Your notebook shows the latest check: {page}", f"This check: {run_url}"]
    return subject, "\n".join(lines) + "\n"


def main(env: Mapping[str, str] | None = None, now: datetime | None = None, get: Fetch = fetch, send=send_email,
         site: dict[str, str] | None = None, grab: Callable[..., bytes] = download, only_keep: bool = False) -> int:
    env = os.environ if env is None else env
    w = Watch(env, now or datetime.now(timezone.utc), get, site, grab)
    if only_keep:
        if not w.notes_key or not w.site.get("api"):
            return 0
        try:
            kept, failed = w.keep(again=w.day)         # today's again, in case it was made a second time
        except (Unreachable, KeyError, TypeError) as exc:
            kept, failed = 0, [str(exc)]
            settings = MailSettings.from_env(env)          # with Supabase down, nothing else would tell you
            if not settings.missing():
                check = {"id": "notebook", "name": "Notebook storage", "state": "bad", "link": "https://supabase.com/dashboard",
                         "detail": f"It does not answer ({exc}). The paper was sent, but the notebook and the health check are not working."}
                send(settings, build_plain_message(settings, *compose([check], env.get("RUN_URL", ""), w.site.get("page", ""))))
        print(f"{kept} papers in the notebook." + (f" Not added: {', '.join(failed)}" if failed else ""))
        return 1 if failed else 0
    checks = w.run()
    for c in checks:
        print(f"{c['state']:<5}{c['name']}: {c['detail']}")
    bad = {c["id"] for c in checks if c["state"] == "bad"}
    code, mailed = 0, []
    told = w.already_mailed() if bad else set()
    if bad - told:
        settings = MailSettings.from_env(env)
        if settings.missing():
            print("No email: email is not set up.")
        else:
            res = send(settings, build_plain_message(settings, *compose(checks, env.get("RUN_URL", ""), w.site.get("page", ""))))
            print("Problem emailed." if res.ok else f"The email could not be sent: {res.error}")
            code, mailed = (0, sorted(bad - told | (bad - WEEKLY))) if res.ok else (1, [])
    if w.notes_key:
        try:
            w.notes("nb_check", report={"checks": checks, "mailed": mailed})
        except Unreachable as exc:
            print(f"The result could not be saved: {exc}")
            code = 1
    return code


if __name__ == "__main__":
    raise SystemExit(main(only_keep="--keep" in sys.argv[1:]))
