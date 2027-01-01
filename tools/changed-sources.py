#!/usr/bin/env python3
"""Regenerate the annotated OpenJDK files in the full-source release."""
import argparse
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from integrate import PINS, ROOT
from verify import require


def sha(data):
    return hashlib.sha256(data).hexdigest()


def generate(v, mirrors, core, staging, modified):
    repo = mirrors / f"jdk{v}u.git"

    def git(*args):
        return subprocess.check_output(["git", "-C", repo, *args], timeout=90)

    require(git("rev-parse", "HEAD").decode().strip() == PINS[v], f"Wrong source for JDK {v}")
    # The adapter reads the original files from git show. Keep the mirror
    # read-only and direct every generated file to an empty work tree.
    with tempfile.TemporaryDirectory(dir=staging) as tmp:
        tree = Path(tmp)
        env = dict(os.environ, GIT_DIR=str(repo), GIT_WORK_TREE=tmp,
                   GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="grep.threads", GIT_CONFIG_VALUE_0="1")
        command = [sys.executable, ROOT / "tools/integrate.py", str(v), tree, core]
        subprocess.run(command, env=env, check=True, timeout=100)
        subprocess.run(command + ["--check"], env=env, check=True, timeout=100)
        hashes = json.loads((tree / "build/bloody/native/adapter.json").read_text())
        paths = sorted(p for p in hashes if not p.startswith("build/"))
        upstream = {}
        for entry in git("ls-tree", "-z", "-r", "HEAD", "--", *paths).decode().split("\0"):
            if entry:
                attrs, name = entry.split("\t")
                upstream[name] = attrs.split()[-1]
        for name in paths:
            src = tree / name
            data = src.read_bytes()
            require(sha(data) == hashes[name], f"Changed after generation: {name}")
            require(src.suffix in {".make", ".gmk", ".hpp", ".cpp", ".h", ".c", ".java", ".inline"},
                    f"Choose a comment style for {name}")
            prefix = "#" if src.suffix in (".gmk", ".make") else "//"
            notice = f"{prefix} Modified or added by Olivia for Bloody Java 0.2.0 on {modified.isoformat()}.\n"
            dst = staging / f"jdk{v}u" / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(notice.encode() + data)
            yield dict(jdk=v, path=name, action="modified" if name in upstream else "added",
                       upstream_blob=upstream.get(name), generated_sha256=sha(data),
                       copy_with_notice_sha256=sha(dst.read_bytes()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mirrors", type=Path, help="Directory holding the five bare jdkNu.git mirrors")
    parser.add_argument("core", type=Path, help="Directory produced by tools/native.sh")
    parser.add_argument("output", type=Path, help="New directory for openjdk/changes")
    parser.add_argument("--date", type=date.fromisoformat, required=True, help="Modification date YYYY-MM-DD")
    args = parser.parse_args()
    require(not args.output.exists() and not args.output.is_symlink(), "Choose a new directory")
    mirrors, core = args.mirrors.resolve(strict=True), args.core.resolve(strict=True)
    with tempfile.TemporaryDirectory(dir=args.output.resolve().parent) as tmp:
        stage = Path(tmp) / "changes"
        stage.mkdir()
        entries = [item for v in PINS for item in generate(v, mirrors, core, stage, args.date)]
        modified = sum(x["action"] == "modified" for x in entries)
        added = len(entries) - modified
        (stage / "files.json").write_text(json.dumps(entries, indent=2) + "\n")
        (stage / "README.md").write_text(f"""# OpenJDK changes for Bloody Java 0.2.0

Olivia modified {modified} upstream files and added {added} files across the five JDKs on {args.date.isoformat()}. All upstream copyright notices remain in effect. See the [terms and build instructions](../../DISTRIBUTION.md).

The bare repositories hold the original OpenJDK sources. Each file in this directory has a notice on its first line followed by the exact bytes produced by [the adapter](../../tools/integrate.py). The build regenerates these changes from the pinned sources. The component object hash forms part of the linker command.

[files.json](files.json) lists the original Git blob ID where applicable and the SHA-256 digests before and after the notice. [native.sh](../../tools/native.sh) builds the two objects from the Blood and host sources in blood/ and native/. Their release hashes appear in [linkage.json](../../verification/blood-0.0.30/linkage.json).
""")
        stage.rename(args.output)
    print(f"Recorded {modified} modified and {added} added files")


if __name__ == "__main__":
    main()
