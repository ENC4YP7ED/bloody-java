#!/usr/bin/env python3
"""Bind a completed check run to the published source and image identities."""
from argparse import ArgumentParser
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile

import integrity
from integrate import PINS
from verify import FIELDS, require


def image_identity(home, v, checked=None):
    receipt = json.loads((home / "bloody.json").read_text())
    vm = home / ("jre/lib/amd64/server" if v == 8 else "lib/server") / "libjvm.so"
    require(receipt["openjdk_commit"] == PINS[v] and receipt["version"] == v and
            (home / "bloody.version").read_text().strip() == str(v),
            f"Wrong source or release identity for JDK {v}")
    require(receipt["blood_release"] == "0.0.28" and
            list(receipt["verified"]["counters"]) == FIELDS,
            f"Wrong Blood release or counter ABI for JDK {v}")
    require(receipt["libjvm_sha256"] == integrity.digest(vm), f"VM digest mismatch for JDK {v}")
    if checked is not None:
        for key in ("version", "openjdk_commit", "blood_release", "libjvm_sha256", "native_binaries"):
            require(checked[key] == receipt[key], f"JDK {v} differs from its test report at {key}")
        require(checked["manifest_sha256"] == integrity.digest(home / "bloody.sha256"),
                f"JDK {v} changed after its check run")
    return receipt


def seal(memory, images, destination, direct):
    reports = json.loads(memory.read_text())
    require(reports, "Empty test run")
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for record in reports:
        v = record["version"]
        home = images / f"jdk-{v}"
        receipt = image_identity(home, v)
        require(receipt["libjvm_sha256"] == record["libjvm_sha256"],
                f"JDK {v} changed during verification")
        record.update(checked_at=created, openjdk_commit=PINS[v], blood_release=receipt["blood_release"],
                      manifest_sha256=integrity.digest(home / "bloody.sha256"),
                      direct_disk_check=direct, jar_checksum=66649344, class_data_sharing=["on", "off"],
                      reduced_runtime="jre" if v == 8 else "jlink",
                      jni_arrays=65536, jni_critical_regions=1024, minimum_unloaded_classes=96,
                      embedded_vm_threads=3, embedded_vm_arrays=12288)
    # A failed check must leave any previous report intact.
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".report-") as work:
        path = Path(work) / "checked.json"
        path.write_text(json.dumps(reports, indent=2) + "\n")
        os.replace(path, destination)
    print(f"Recorded {len(reports)} verified images in {destination}")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("memory", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--direct", action="store_true")
    args = parser.parse_args()
    seal(args.memory, Path(os.environ["BLOODY_JAVA_ROOT"]), args.destination, args.direct)
