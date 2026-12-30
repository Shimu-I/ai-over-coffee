import tempfile
import unittest
from pathlib import Path

from aoc import db


class MigrationTests(unittest.TestCase):
    def test_v1_database_upgrades_without_losing_anything(self):
        with tempfile.TemporaryDirectory() as d:
            conn = db.connect(Path(d) / "old.db")
            # build exactly what patch 001 shipped: schema version 1 only
            conn.executescript("BEGIN; CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL, applied_at TEXT NOT NULL);"
                               + db.MIGRATIONS[0] + "INSERT INTO schema_version VALUES (1, 'x'); COMMIT;")
            conn.execute("INSERT INTO sources(id,name,kind) VALUES ('s','S','company')")
            conn.execute("INSERT INTO editions(edition_date,status) VALUES ('2026-11-24','sent')")
            conn.commit()
            self.assertEqual(db.current_version(conn), 1)

            self.assertEqual(db.migrate(conn), db.SCHEMA_VERSION)
            row = conn.execute("SELECT edition_date, status, kind, story_count FROM editions").fetchone()
            self.assertEqual(tuple(row), ("2026-11-24", "sent", "real", None))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0], 1)
            conn.execute("INSERT INTO articles(source_id,url,url_norm,title,fetched_at) VALUES ('s','u','u','t','now')")
            conn.execute("INSERT INTO article_seen(article_id,source_id,seen_at) VALUES (1,'s','now')")
            conn.close()

    def test_migrating_twice_is_harmless(self):
        with tempfile.TemporaryDirectory() as d:
            conn = db.init_db(Path(d) / "t.db")
            self.assertEqual(db.migrate(conn), db.SCHEMA_VERSION)
            self.assertEqual(db.SCHEMA_VERSION, 4)
            conn.close()


if __name__ == "__main__":
    unittest.main()
