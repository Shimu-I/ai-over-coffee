import json
import os
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock

from pypdf import PdfReader

from aoc import db, notebook, runner
from aoc.config import load_config
from aoc.delivery import reports
from aoc.delivery.mailer import SendResult
from aoc.delivery.template import html_body, report_html, report_text
from aoc.editorial import fixtures, pipeline

from helpers import ROOT, make_root

KEY = "k" * 43
CFG = load_config(ROOT)
MAIL = {"AOC_SMTP_USER": "me@x.test", "AOC_SMTP_PASSWORD": "p", "AOC_MAIL_TO": "me@x.test", "AOC_NOTES_KEY": KEY}


def item(i, kind="story", where="front", topic="LLMs"):
    return {"id": f"s_{i}", "kind": kind, "where": where, "title": f"Title {i} <b>", "url": f"https://x.test/{i}",
            "source": "Lab", "topic": topic}


def data(read=(), postponed=(), days=2):
    eds = [{"day": f"2026-12-2{d + 1}", "items": [item(f"{d}{n}", where="front" if n < 2 else "more") for n in range(4)]
            + [item(f"{d}q", "question"), item(f"{d}t", "todo")]} for d in range(days)]
    marks = [{"day": f"2026-12-2{int(i[0]) + 1}", "item": f"s_{i}", "status": s, "note": None}
             for s, ids in (("read", read), ("postponed", postponed)) for i in ids]
    return {"editions": eds, "marks": marks}


class ReportTests(unittest.TestCase):
    def report(self, d):
        return notebook.make_report("week", date(2026, 12, 21), date(2026, 12, 27), d)

    def test_counts_read_postponed_missed_and_answers(self):
        d = data(read=["00", "02"], postponed=["10"])
        d["marks"] += [{"day": "2026-12-21", "item": "s_0q", "status": None, "note": "My <i>answer</i>"},
                       {"day": "2026-12-21", "item": "s_0t", "status": "done", "note": None},
                       {"day": "2026-12-21", "item": "s_gone", "status": "read", "note": None}]     # no longer in the edition
        r = self.report(d)
        self.assertEqual((r.stories, len(r.read), len(r.postponed), r.unread), (8, 2, 1, 5))
        self.assertEqual((r.front, r.front_read, len(r.missed_front)), (4, 1, 2))
        self.assertEqual((r.editions, r.active_days, len(r.answers), r.todos_done), (2, 2, 1, 1))
        self.assertEqual(r.topics, [("LLMs", 2, 8)])
        page = report_html(r, "AI Over Coffee")
        self.assertIn("My &lt;i&gt;answer", page)
        self.assertNotIn("<b>", page)
        self.assertIn("Read 2, postponed 1, not read 5 (of 8 stories).", report_text(r))

    def test_verdicts(self):
        self.assertEqual(self.report(data()).verdict[0], "No reading marked")
        self.assertEqual(self.report(data(read=["00", "01", "10"])).verdict[0], "You are keeping up")
        self.assertEqual(self.report(data(read=["00", "02"])).verdict[0], "You are partly keeping up")
        self.assertEqual(self.report(data(postponed=["02"], days=5)).verdict[0], "You are falling behind")

    def test_a_report_is_sent_once_and_a_missed_day_only_delays_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn = db.init_db(Path(tmp) / "t.db")
            self.addCleanup(conn.close)
            due = lambda d: [k for _, k, _, _ in notebook.due_reports(conn, d)]  # noqa: E731
            self.assertEqual(due(date(2026, 12, 30)), ["week-2026-12-21"])           # Wednesday: Monday's run was missed
            notebook.mark_reported(conn, "week-2026-12-21")
            self.assertEqual(due(date(2026, 12, 30)), [])
            self.assertEqual(due(date(2027, 1, 1)), ["month-2026-12"])
            self.assertEqual(due(date(2027, 1, 4)), ["week-2026-12-28", "month-2026-12"])
            self.assertEqual(due(date(2027, 1, 15)), ["week-2027-01-04"])            # too old to be useful


class NotebookTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = make_root(Path(tmp.name))
        (self.root / "site").mkdir()
        (self.root / "site" / "config.json").write_text(json.dumps(
            {"page": "https://me.test/n/", "api": "https://db.test/", "key": "sb_publishable_x"}))
        env = mock.patch.dict(os.environ, MAIL)
        env.start()
        self.addCleanup(env.stop)
        self.conn = db.init_db(self.root / "t.db")
        self.addCleanup(self.conn.close)

    def test_off_without_a_page_or_a_key(self):
        self.assertTrue(notebook.Notebook.load(self.root).ready)
        with mock.patch.dict(os.environ, {"AOC_NOTES_KEY": ""}):
            nb = notebook.Notebook.load(self.root)
            self.assertFalse(nb.ready)
            self.assertEqual(nb.link("2026-12-30", private=True), "")
        (self.root / "site" / "config.json").unlink()
        self.assertFalse(notebook.Notebook.load(self.root).ready)

    def test_the_private_key_is_never_in_the_pdf_or_the_database(self):
        now = datetime(2026, 12, 30, 1, tzinfo=timezone.utc)
        with mock.patch.object(pipeline, "select_stories", lambda *a: fixtures.sample_selection(now)):
            built = pipeline.build_edition(self.conn, load_config(self.root), self.root, kind="real", now=now)
        page = PdfReader(str(built.path)).pages[4]
        links = [a.get_object()["/A"]["/URI"] for a in page["/Annots"] if "/A" in a.get_object()]
        self.assertEqual(links, ["https://me.test/n/#2026-12-30"])
        self.assertNotIn(KEY.encode(), built.path.read_bytes())
        self.assertNotIn(KEY, "".join(self.conn.iterdump()))
        self.assertIn(f"#2026-12-30.{KEY}", html_body({}, "real", "P", "T", notebook.Notebook.load(self.root).link("2026-12-30", True)))

    def test_reports_go_out_and_failures_are_kept_for_tomorrow(self):
        sent = []

        def send(settings, msg, **kw):
            sent.append(msg)
            return SendResult(True, 1, None, False)
        today = date(2026, 12, 30)
        with mock.patch.object(notebook.Notebook, "call", side_effect=notebook.NotebookError("HTTP 503")):
            self.assertIn("try again", reports.send_due_reports(self.conn, CFG, self.root, today, send)[0])
        with mock.patch.object(notebook.Notebook, "call", return_value=data(read=["00"])):
            self.assertIn("weekly reading report sent", reports.send_due_reports(self.conn, CFG, self.root, today, send)[0])
            self.assertEqual(reports.send_due_reports(self.conn, CFG, self.root, today, send), [])
        self.assertEqual(len(sent), 1)
        self.assertIn("your week in reading", sent[0]["Subject"])
        self.assertEqual(list(sent[0].iter_attachments()), [])
        full = data(read=["00"])
        full["marks"].append({"day": "2026-12-21", "item": "s_0q", "status": None, "note": "=1+1, \u09ac\u09be\u0982\u09b2\u09be"})
        with mock.patch.object(notebook.Notebook, "call", return_value=full):
            reports.send_due_reports(self.conn, CFG, self.root, date(2027, 1, 1), send)
        (backup,) = sent[-1].iter_attachments()              # the month's answers, so there is a copy outside the notebook
        self.assertEqual(backup.get_filename(), "My answers, December 2026.csv")
        self.assertIn("'=1+1, \u09ac\u09be\u0982\u09b2\u09be", backup.get_payload(decode=True).decode("utf-8-sig"))

    def test_numbers_go_on_when_the_history_was_lost(self):
        papers = [{"day": f"2026-12-{d}", "serial": f"No. {d}", "title": "T", "kept": True} for d in range(10, 31)]
        now = datetime(2026, 12, 30, 1, tzinfo=timezone.utc)
        rep = runner.RunReport()
        with mock.patch.object(notebook.Notebook, "call", return_value=papers):
            runner._restore_numbers(self.conn, self.root, "2026-12-30", rep)
            runner._restore_numbers(self.conn, self.root, "2026-12-30", rep)
        self.assertEqual(len(rep.lines), 1)
        with mock.patch.object(pipeline, "select_stories", lambda *a: fixtures.sample_selection(now)):
            built = pipeline.build_edition(self.conn, load_config(self.root), self.root, kind="real", now=now)
        self.assertTrue(built.path.name.startswith("No. 21, 30 December 2026"), built.path.name)
        with mock.patch.object(notebook.Notebook, "call", side_effect=notebook.NotebookError("HTTP 503")):
            runner._restore_numbers(self.conn, self.root, "2026-12-30", rep)            # never stops the paper


if __name__ == "__main__":
    unittest.main()
