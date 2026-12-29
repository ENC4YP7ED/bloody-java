"""Small integration checks for failed or interrupted builds."""
from pathlib import Path
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import publish
import verify


class BuildSafety(unittest.TestCase):
    def test_existing_image_is_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            image = directory / "jdk-25"
            image.mkdir()
            marker = image / "sentinel"
            marker.write_text("unchanged")
            with self.assertRaises(FileExistsError):
                publish.publish(25, directory / "no-image", directory)
            self.assertEqual(marker.read_text(), "unchanged")

    def test_no_external_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            source = directory / "image"
            source.mkdir()
            (source / "host").symlink_to("/")
            with self.assertRaisesRegex(RuntimeError, "External runtime dependency"):
                publish.publish(25, source, directory)
            self.assertFalse((directory / "jdk-25").exists())

    def test_missing_counters_fail(self):
        for fake in ("PASS heap", "BLOODY_JAVA serial=0/0", "BLOODY_COMPONENT libnio.so map=1/10"):
            with self.assertRaises(RuntimeError):
                verify.parse(fake)

    def test_interrupted_guard_terminates_process_group(self):
        # Exercise the actual guard without requiring a hardware sensor.
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            ready = directory / "pid"
            child = "import os,time,pathlib;pathlib.Path('pid').write_text(str(os.getpid()));time.sleep(20)"
            harness = (
                f"import sys;sys.path.insert(0,{str(ROOT / 'tools')!r});"
                "import guard,pathlib;"
                f"guard.supervise([sys.executable,'-c',{child!r}],pathlib.Path.cwd(),0,30,[])"
            )
            p = subprocess.Popen([sys.executable, "-c", harness], cwd=directory)
            try:
                for _ in range(100):
                    if ready.exists() and ready.read_text():
                        break
                    time.sleep(.025)
                self.assertTrue(ready.exists())
                pid = int(ready.read_text())
                self.assertEqual(os.getpgid(pid), pid)
                os.killpg(pid, signal.SIGSTOP)
                p.terminate()
                self.assertEqual(p.wait(timeout=12), 128 + signal.SIGTERM)
                with self.assertRaises(ProcessLookupError):
                    os.killpg(pid, 0)
            finally:
                if p.poll() is None:
                    p.terminate()
                    p.wait(timeout=12)


if __name__ == "__main__":
    unittest.main()
