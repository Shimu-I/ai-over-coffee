import os
import shutil
import tempfile
import unittest
from pathlib import Path

from aoc import scheduler
from aoc.config import load_config

from helpers import ROOT

CFG = load_config(ROOT)
HAVE_ANALYZE = shutil.which("systemd-analyze") is not None


class FakeRunner:
    """Records commands; answers from a script of (prefix, (rc, out, err))."""

    def __init__(self, script=None, default=(0, "", "")):
        self.calls, self.script, self.default = [], script or [], default

    def __call__(self, cmd):
        self.calls.append(cmd)
        for prefix, answer in self.script:
            if cmd[: len(prefix)] == list(prefix):
                return answer
        return self.default

    def index(self, prefix):
        for i, c in enumerate(self.calls):
            if c[: len(prefix)] == list(prefix):
                return i
        return -1


def cfg_with(**sched):
    cfg = load_config(ROOT)
    cfg["schedule"].update(sched)
    return cfg


class CalendarTests(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(scheduler.calendar_specs(CFG), {
            "tick": "*-*-* *:07:00", "daily": "*-*-* 06:30:00 Asia/Dhaka", "health": "*-*-* 08:00:00 Asia/Dhaka"})

    def test_collection_interval_variants(self):
        self.assertEqual(scheduler.calendar_specs(cfg_with(collect_every_minutes=30))["tick"], "*-*-* *:0/30:00")
        self.assertEqual(scheduler.calendar_specs(cfg_with(collect_every_minutes=120))["tick"], "*-*-* 0/2:07:00")
        self.assertEqual(scheduler.calendar_specs(cfg_with(collect_every_minutes=45))["tick"], "*-*-* *:07:00")  # no clean divisor

    def test_unknown_time_zone_falls_back_to_machine_time(self):
        self.assertEqual(scheduler.calendar_specs(cfg_with(timezone="Not/AZone"))["daily"], "*-*-* 06:30:00")

    def test_bad_times_fall_back_to_defaults(self):
        specs = scheduler.calendar_specs(cfg_with(edition_time="soon", health_check_time="7:5"))
        self.assertTrue(specs["daily"].startswith("*-*-* 06:30:00"))
        self.assertTrue(specs["health"].startswith("*-*-* 07:05:00"))

    @unittest.skipUnless(HAVE_ANALYZE, "systemd-analyze not installed")
    def test_systemd_itself_accepts_every_schedule(self):
        for variant in ({}, {"collect_every_minutes": 30}, {"collect_every_minutes": 180}, {"timezone": "Europe/London"}):
            for name, spec in scheduler.calendar_specs(cfg_with(**variant)).items():
                ok, msg = scheduler.validate_calendar(spec, scheduler.default_runner)
                self.assertTrue(ok, f"{name}: {spec}: {msg}")

    @unittest.skipUnless(HAVE_ANALYZE, "systemd-analyze not installed")
    def test_systemd_understands_the_daily_time_in_dhaka(self):
        rc, out, _ = scheduler.default_runner(["systemd-analyze", "calendar", scheduler.calendar_specs(CFG)["daily"]])
        self.assertEqual(rc, 0)
        self.assertIn("Normalized form: *-*-* 06:30:00 Asia/Dhaka", out)

    @unittest.skipUnless(HAVE_ANALYZE, "systemd-analyze not installed")
    def test_a_nonsense_schedule_is_rejected(self):
        ok, msg = scheduler.validate_calendar("whenever I feel like it", scheduler.default_runner)
        self.assertFalse(ok)


class UnitTextTests(unittest.TestCase):
    def units(self, root="/home/me/ai-over-coffee", cfg=CFG):
        return scheduler.render_units(cfg, Path(root))

    def test_six_files_with_matching_names(self):
        self.assertEqual(sorted(self.units()), [f"aoc-{j}.{s}" for j in ("daily", "health", "tick") for s in ("service", "timer")])

    def test_services_run_through_bash_in_the_project_with_aoc_home(self):
        text = self.units()["aoc-daily.service"]
        self.assertIn("Type=oneshot", text)
        self.assertIn('ExecStart=/bin/bash "/home/me/ai-over-coffee/scripts/aoc" daily', text)
        self.assertIn("WorkingDirectory=/home/me/ai-over-coffee", text)
        self.assertIn('Environment="AOC_HOME=/home/me/ai-over-coffee"', text)
        self.assertIn("health --notify", self.units()["aoc-health.service"])

    def test_only_the_daily_job_retries_and_needs_human_exit_is_not_retried(self):
        u = self.units()
        self.assertIn("Restart=on-failure", u["aoc-daily.service"])
        self.assertIn("RestartPreventExitStatus=3", u["aoc-daily.service"])
        self.assertIn("StartLimitBurst=6", u["aoc-daily.service"])
        for name in ("aoc-tick.service", "aoc-health.service"):
            self.assertNotIn("Restart=", u[name])

    def test_timers_catch_up_missed_runs(self):
        u = self.units()
        for job in ("tick", "daily", "health"):
            t = u[f"aoc-{job}.timer"]
            self.assertIn("Persistent=true", t)
            self.assertIn(f"Unit=aoc-{job}.service", t)
            self.assertIn("WantedBy=timers.target", t)
        self.assertIn("OnCalendar=*-*-* 06:30:00 Asia/Dhaka", u["aoc-daily.timer"])

    def test_awkward_paths_are_escaped(self):
        text = self.units('/mnt/My Drive/100%/a"b$c')["aoc-tick.service"]
        self.assertIn("WorkingDirectory=/mnt/My Drive/100%%/a\"b$$c", text)
        self.assertIn('ExecStart=/bin/bash "/mnt/My Drive/100%%/a\\"b$$c/scripts/aoc" tick', text)

    @unittest.skipUnless(HAVE_ANALYZE, "systemd-analyze not installed")
    def test_systemd_verify_accepts_the_generated_files(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "bad.service"
            bad.write_text("[Service]\nExecStart=not-an-absolute-path\n")
            rc, _, _ = scheduler.default_runner(["systemd-analyze", "verify", str(bad)])
            if rc == 0:
                self.skipTest("this systemd's verify is not strict enough to be a useful check")
            for name, text in self.units("/opt/ai-over-coffee").items():
                (Path(d) / name).write_text(text)
            rc, out, err = scheduler.default_runner(["systemd-analyze", "verify"] + [str(Path(d) / n) for n in self.units()])
            self.assertEqual(rc, 0, out + err)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "proj"
        (self.root / "scripts").mkdir(parents=True)
        (self.root / "scripts" / "aoc").write_text("#!/bin/bash\n")
        self.udir = Path(self.tmp.name) / "units"

    def install(self, runner, **kw):
        return scheduler.install(CFG, self.root, runner=runner, target_dir=self.udir, **kw)

    def good_runner(self, linger="Linger=yes\n"):
        return FakeRunner([(("loginctl", "show-user"), (0, linger, ""))])

    def test_install_writes_files_then_enables_timers_in_order(self):
        r = self.good_runner()
        res = self.install(r)
        self.assertTrue(res.ok, res.lines)
        self.assertEqual(sorted(p.name for p in self.udir.iterdir()), sorted(scheduler.render_units(CFG, self.root)))
        reload_i = r.index(["systemctl", "--user", "daemon-reload"])
        enable_i = r.index(["systemctl", "--user", "enable", "--now"])
        self.assertTrue(0 <= reload_i < enable_i)
        self.assertEqual(r.calls[enable_i][-3:], scheduler.TIMER_NAMES)
        self.assertGreater(r.index(["systemctl", "--user", "start", "--no-block", "aoc-tick.service"]), enable_i)
        self.assertLess(r.index(["systemd-analyze", "calendar"]), r.index(["systemctl", "--user", "--version"]))

    def test_second_install_changes_nothing(self):
        self.install(self.good_runner())
        before = {p.name: p.stat().st_mtime_ns for p in self.udir.iterdir()}
        res = self.install(self.good_runner())
        self.assertEqual(res.changed, [])
        self.assertEqual({p.name: p.stat().st_mtime_ns for p in self.udir.iterdir()}, before)

    def test_changed_settings_rewrite_only_what_changed(self):
        self.install(self.good_runner())
        cfg = load_config(ROOT)
        cfg["schedule"]["edition_time"] = "07:00"
        res = scheduler.install(cfg, self.root, runner=self.good_runner(), target_dir=self.udir)
        self.assertEqual(res.changed, ["aoc-daily.timer"])

    def test_linger_off_is_called_out_and_can_be_fixed(self):
        res = self.install(self.good_runner("Linger=no\n"))
        self.assertTrue(any("loginctl enable-linger" in l for l in res.lines))
        r = self.good_runner("Linger=no\n")
        res = self.install(r, enable_linger=True)
        self.assertGreaterEqual(r.index(["loginctl", "enable-linger"]), 0)
        self.assertTrue(any("linger enabled" in l for l in res.lines))

    def test_no_systemd_means_no_files_written(self):
        res = self.install(FakeRunner([(("systemctl", "--user", "--version"), (127, "", "not found"))]))
        self.assertFalse(res.ok)
        self.assertFalse(self.udir.exists())

    def test_a_rejected_schedule_stops_before_writing_anything(self):
        res = self.install(FakeRunner([(("systemd-analyze", "calendar"), (1, "", "Failed to parse calendar"))]))
        self.assertFalse(res.ok)
        self.assertIn("config.yaml", " ".join(res.lines))
        self.assertFalse(self.udir.exists())

    def test_missing_systemd_analyze_is_not_fatal(self):
        res = self.install(FakeRunner([(("systemd-analyze",), (127, "", ""))]))
        self.assertTrue(res.ok, res.lines)

    def test_failed_enable_is_reported(self):
        res = self.install(FakeRunner([(("systemctl", "--user", "enable"), (1, "", "Failed to connect to bus"))]))
        self.assertFalse(res.ok)
        self.assertIn("Failed to connect to bus", " ".join(res.lines))

    def test_dry_run_touches_nothing_but_shows_the_files(self):
        r = FakeRunner()
        res = self.install(r, dry_run=True)
        self.assertTrue(res.ok)
        self.assertFalse(self.udir.exists())
        self.assertFalse(any(c[0] == "systemctl" for c in r.calls))
        self.assertIn("Persistent=true", "\n".join(res.lines))

    def test_wrong_folder_is_refused(self):
        res = scheduler.install(CFG, Path(self.tmp.name) / "empty", runner=FakeRunner(), target_dir=self.udir)
        self.assertFalse(res.ok)

    def test_uninstall_removes_only_our_files(self):
        self.install(self.good_runner())
        (self.udir / "other.service").write_text("[Service]\n")
        r = FakeRunner()
        res = scheduler.uninstall(runner=r, target_dir=self.udir)
        self.assertEqual([p.name for p in self.udir.iterdir()], ["other.service"])
        self.assertGreaterEqual(r.index(["systemctl", "--user", "disable", "--now"]), 0)
        self.assertIn("6 unit file(s)", res.lines[0])


class StatusTests(unittest.TestCase):
    def test_timers_state(self):
        def runner(active):
            def fn(cmd):
                if cmd[:3] == ["systemctl", "--user", "--version"]:
                    return 0, "", ""
                if cmd[3:4] == ["aoc-daily.timer"] or cmd[3] in active:
                    return 0, "active\n", ""
                return 3, "inactive\n", ""
            return fn
        self.assertEqual(scheduler.timers_state(runner(set(scheduler.TIMER_NAMES))), "active")
        self.assertEqual(scheduler.timers_state(runner({"aoc-daily.timer"})), "partial")
        self.assertEqual(scheduler.timers_state(lambda c: (127, "", "")), "unavailable")

    def test_status_rows_are_parsed(self):
        def fn(cmd):
            unit = cmd[3]
            if unit.endswith(".timer"):
                return 0, "UnitFileState=enabled\nActiveState=active\nNextElapseUSecRealtime=Tue 2026-12-15 06:30:00 +06\nLastTriggerUSec=Mon 2026-12-14 06:30:01 +06\n", ""
            return 0, "Result=success\nExecMainStatus=0\n", ""
        rows = scheduler.status(fn)
        self.assertEqual([r["job"] for r in rows], ["tick", "daily", "health"])
        self.assertEqual(rows[1]["enabled"], "enabled")
        self.assertEqual(rows[1]["last_result"], "success")

    def test_not_installed_looks_clear(self):
        rows = scheduler.status(lambda c: (1, "", "not found"))
        self.assertEqual(rows[0]["enabled"], "not installed")


if __name__ == "__main__":
    unittest.main()
