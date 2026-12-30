import logging
import logging.handlers
import tempfile
import unittest
from pathlib import Path

from aoc.config import load_config
from aoc.logsetup import setup_logging

from helpers import make_root


class LogSetupTests(unittest.TestCase):
    def tearDown(self):
        logger = logging.getLogger("aoc")
        for h in list(logger.handlers):
            logger.removeHandler(h)
            h.close()

    def test_writes_to_a_rotating_file_and_is_safe_to_call_twice(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_root(Path(d))
            path = setup_logging(root, load_config(root))
            setup_logging(root, load_config(root))
            handlers = [h for h in logging.getLogger("aoc").handlers if isinstance(h, logging.handlers.RotatingFileHandler)]
            self.assertEqual(len(handlers), 1)
            self.assertEqual((handlers[0].maxBytes, handlers[0].backupCount), (1_000_000, 5))
            logging.getLogger("aoc.test").info("hello from the test")
            handlers[0].flush()
            self.assertEqual(path, root / "logs" / "aoc.log")
            self.assertIn("INFO aoc.test: hello from the test", path.read_text())


if __name__ == "__main__":
    unittest.main()
