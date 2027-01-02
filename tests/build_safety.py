"""Small integration checks for failed or interrupted builds."""
from pathlib import Path
import os
import json
import runpy
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import bootstrap
import bundle
import publish
import guard
import verify
import integrity
import report
from integrate import PINS


class BuildSafety(unittest.TestCase):
    def test_release_file_modes_are_independent_of_checkout_permissions(self):
        for kind, original, expected in (
                (tarfile.REGTYPE, 0o600, 0o644), (tarfile.REGTYPE, 0o664, 0o644),
                (tarfile.REGTYPE, 0o700, 0o755), (tarfile.REGTYPE, 0o444, 0o444),
                (tarfile.LNKTYPE, 0o775, 0o755), (tarfile.DIRTYPE, 0o700, 0o755),
                (tarfile.SYMTYPE, 0o777, 0o777)):
            with self.subTest(kind=kind, original=oct(original)):
                entry = tarfile.TarInfo("bloody-java/test")
                entry.type, entry.mode = kind, original
                self.assertEqual(bundle.metadata(entry).mode, expected)

    def test_build_keeps_other_installs(self):
        expose = runpy.run_path(str(ROOT / "build"))["expose_output"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old, new, link = root / "old", root / "new", root / "dist"
            old.mkdir()
            new.mkdir()
            expose(link, old)
            self.assertEqual(link.resolve(), old)
            expose(link, old)
            with mock.patch("builtins.print") as message:
                expose(link, new)
                self.assertIn(f"BLOODY_JAVA_ROOT={new}", message.call_args.args[0])
            self.assertEqual(link.resolve(), old)
            with mock.patch("builtins.print"):
                expose(old, new)
            self.assertFalse(old.is_symlink())

    def test_explicit_compiler_and_verified_fetch(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            local = directory / "blood"
            local.write_text("#!/bin/sh\necho 'blood 0.0.28 (old)'\n")
            local.chmod(0o755)
            verified = directory / "pinned"
            verified.mkdir()
            (verified / "blood").write_text("#!/bin/sh\n")
            (verified / "blood").chmod(0o755)
            with mock.patch.dict(os.environ, {"PATH": tmp}, clear=True), \
                    mock.patch.object(bootstrap, "unpack", return_value=verified) as download:
                self.assertEqual(bootstrap.compiler(directory, False), local)
                self.assertEqual(bootstrap.compiler(directory, True), verified / "blood")
                local.write_text("#!/bin/sh\necho 'blood 0.0.30 (pinned)'\n")
                self.assertEqual(bootstrap.compiler(directory, True), local)
                os.environ["BLOOD"] = str(verified / "blood")
                self.assertEqual(bootstrap.compiler(directory, True), verified / "blood")
                download.assert_called_once_with("blood", directory)

    def test_direct_probe_distinguishes_startup_noise_from_missing_payloads(self):
        def measure(errors, missed_calls=0):
            samples = iter(errors)

            def run(message, *args):
                count, block = args[-2:]
                self.assertEqual(message, f"PASS direct count={count} capacity={count * block}")
                calls, size = 8000 + count, 3_500_000 + count * block
                if count == 264:
                    calls -= missed_calls
                    size += next(samples)
                return {"malloc": (calls, size)}, message

            receipt = {}
            verify.verify_direct(run, receipt)
            return receipt

        measured = measure([-98_228, 0, 115_804])
        self.assertEqual([256, 64 * 1024**2], measured["direct_delta"])
        self.assertEqual(3, len(measured["direct_probe"]["samples"]))
        for errors, missed in [([0, 0, -262_144], 1), ([-200_000] * 3, 1),
                               ([0] * 3, 256), ([262_144] * 3, 0)]:
            with self.subTest(errors=errors, missed=missed):
                with self.assertRaisesRegex(RuntimeError, "Direct allocation mismatch"):
                    measure(errors, missed)

    def test_command_line_helpers_are_executable(self):
        helpers = [ROOT / name for name in ("bloody-java", "build", "check")]
        helpers.extend(p for p in (ROOT / "tools").iterdir()
                       if p.is_file() and p.read_bytes().startswith(b"#!"))
        for path in helpers:
            with self.subTest(path=path.name):
                self.assertTrue(os.access(path, os.X_OK), str(path))

    def test_build_temperature_uses_lowest_package_maximum(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sensors = [root / "temp1_input", root / "temp2_input"]
            self.assertEqual(86, guard.pause_at(sensors))
            (root / "temp1_max").write_text("93000\n")
            self.assertEqual(86, guard.pause_at(sensors))
            (root / "temp2_max").write_text("82000\n")
            self.assertEqual(82, guard.pause_at(sensors))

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

    def test_jlink_cannot_reintroduce_an_old_vm(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            name = "lib/server/libjvm.so"
            (home / name).parent.mkdir(parents=True)
            (home / name).write_bytes(b"\x7fELFcurrent")
            (home / "jmods").mkdir()
            with zipfile.ZipFile(home / "jmods/java.base.jmod", "w") as archive:
                archive.writestr(name, b"\x7fELFprevious")
            with self.assertRaisesRegex(RuntimeError, "differs from installed"):
                verify.verify_module_natives(home, {name})
            (home / name).write_bytes(b"\x7fELFprevious")
            self.assertEqual(verify.verify_module_natives(home, {name}), 1)

    def test_bad_zip_member_with_matching_outer_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "example.jar"
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as jar:
                jar.writestr("payload", b"before")
            path.write_bytes(path.read_bytes().replace(b"before", b"broken"))
            (root / "bloody.sha256").write_text(f"{integrity.digest(path)}  example.jar\n")
            with self.assertRaisesRegex(RuntimeError, "Bad archive entry"):
                integrity.verify_files(root)

    def test_inventory_must_be_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "file"
            path.write_bytes(b"good")
            entry = f"{integrity.digest(path)}  file\n"
            manifest = root / "bloody.sha256"
            manifest.write_text(entry + entry)
            with self.assertRaisesRegex(RuntimeError, "Invalid checksum"):
                integrity.verify_files(root)
            manifest.write_text(entry)
            (root / "extra").write_bytes(b"")
            with self.assertRaisesRegex(RuntimeError, "unexpected files"):
                integrity.verify_files(root)
            (root / "extra").unlink()
            path.unlink()
            with self.assertRaisesRegex(RuntimeError, "Missing"):
                integrity.verify_files(root)

    def test_reject_changed_copy_before_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "image"
            source.mkdir()
            (source / "file").write_bytes(b"good")

            def faulty_copy(src, target, **kwargs):
                target.mkdir()
                (target / "file").write_bytes(b"oops")

            with mock.patch.object(publish.shutil, "copytree", faulty_copy):
                with self.assertRaisesRegex(RuntimeError, "Copy mismatch"):
                    publish.publish(25, source, root)
            self.assertEqual(list(root.iterdir()), [source])

    def example_image(self, root):
        image = root / "jdk-25"
        jvm = image / "lib/server/libjvm.so"
        jvm.parent.mkdir(parents=True)
        jvm.write_bytes(b"vm")
        (image / "bloody.version").write_text("25\n")
        (image / "bloody.sha256").write_text("initial")
        receipt = {"version": 25, "openjdk_commit": PINS[25], "libjvm_sha256": integrity.digest(jvm),
                   "native_binaries": 1, "blood_release": "0.0.30",
                   "verified": {"counters": dict.fromkeys(verify.FIELDS, [1, 1])}}
        (image / "bloody.json").write_text(json.dumps(receipt))
        return image, receipt

    def test_packaging_rejects_stale_or_changed_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            image, receipt = self.example_image(Path(tmp))
            checked = dict(receipt, manifest_sha256=integrity.digest(image / "bloody.sha256"))
            self.assertEqual(report.image_identity(image, 25, checked), receipt)
            for key in ("openjdk_commit", "libjvm_sha256", "manifest_sha256"):
                with self.subTest(key=key), self.assertRaises(RuntimeError):
                    report.image_identity(image, 25, {**checked, key: "invalid"})
            with self.assertRaisesRegex(RuntimeError, "source or release"):
                report.image_identity(image, 21)
            (image / "lib/server/libjvm.so").write_bytes(b"changed")
            with self.assertRaisesRegex(RuntimeError, "VM digest"):
                report.image_identity(image, 25)
            del receipt["verified"]["counters"]["metadata"]
            (image / "bloody.json").write_text(json.dumps(receipt))
            with self.assertRaisesRegex(RuntimeError, "counter ABI"):
                report.image_identity(image, 25)

    def test_report_does_not_replace_previous_result_on_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, receipt = self.example_image(root)
            log = root / "memory.json"
            log.write_text(json.dumps([{**receipt, "libjvm_sha256": "0" * 64}]))
            destination = root / "report.json"
            destination.write_text("unchanged")
            with self.assertRaisesRegex(RuntimeError, "changed during verification"):
                report.seal(log, root, destination, False)
            self.assertEqual(destination.read_text(), "unchanged")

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
