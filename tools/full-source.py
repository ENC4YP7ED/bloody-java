#!/usr/bin/env python3
"""Package the checked project and five self-contained, single-revision OpenJDK mirrors."""
import argparse
from datetime import date
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

from bundle import NAME, metadata
from integrate import PINS
from integrity import digest
from verify import ROOT, require


def mirror(src, dst, v, tag):
    """Include the exact source objects and two upstream tags, with a fresh bare config."""
    def git(*args):
        return subprocess.check_output(["git", "-C", dst, *args], timeout=300)

    commit = PINS[v]
    require((src / "shallow").read_text().splitlines() == [commit], f"Need a one-commit JDK {v} mirror")
    dst.mkdir()
    (dst / "config").write_text("[core]\n\trepositoryformatversion = 0\n\tbare = true\n")
    (dst / "HEAD").write_text("ref: refs/heads/source\n")
    (dst / "shallow").write_text(commit + "\n")
    (dst / "refs/heads").mkdir(parents=True)
    (dst / "refs/heads/source").write_text(commit + "\n")
    (dst / "refs/tags").mkdir()
    tags = sorted((src / "refs/tags").iterdir())
    require(len(tags) == 2 and tag in {p.name for p in tags}, f"Need GA and build tags for {v}")
    for path in tags:
        target = path.read_text().strip()
        require(re.fullmatch(r"jdk[0-9a-z.\-+]+", path.name) and re.fullmatch(r"[a-f0-9]{40}", target),
                f"Invalid tag in {src}")
        (dst / "refs/tags" / path.name).write_text(target + "\n")
    objects = dst / "objects/pack"
    objects.mkdir(parents=True)
    pack, = (src / "objects/pack").glob("pack-*.pack")
    require(re.fullmatch(r"pack-[a-f0-9]{40}\.pack", pack.name) is not None, "Invalid pack filename")
    for path in (pack, pack.with_suffix(".idx")):
        require(path.is_file() and not path.is_symlink() and path.stat().st_size < 500 * 2**20,
                "Invalid mirror data")
        shutil.copyfile(path, objects / path.name)
    git("fsck", "--full", "--no-reflogs", "--no-dangling")
    for path in tags:
        require(git("rev-parse", "refs/tags/" + path.name + "^{}").decode().strip() == commit,
                f"Tag {path.name} does not match versions.lock")
    count = git("rev-list", "--objects", "--all").count(b"\n")
    packed = int(next(line.split()[1] for line in git("count-objects", "-v").splitlines()
                      if line.startswith(b"in-pack:")))
    require(count == packed, f"Unreachable data in JDK {v} mirror")
    return dict(version=v, tag=tag, commit=commit,
                tree=git("rev-parse", "HEAD^{tree}").decode().strip(),
                files=git("ls-tree", "-r", "-z", "--name-only", "HEAD").count(b"\0"),
                reachable_objects=count)


def package(mirrors, core, modified, dest):
    target = dest / (NAME + "-full-source.tar")
    require(not target.exists() and not target.is_symlink(), "Choose a fresh output directory")
    moon = platform.node() == "moon"
    if moon:
        device = Path("/mnt/data-sdb/home-x").stat().st_dev
        require(device != Path("/").stat().st_dev and dest.stat().st_dev == device, "Use the sdb data drive")
    require(shutil.disk_usage(dest).free >= (110 if moon else 4) * 2**30, "Insufficient package space")
    subprocess.run(["git", "diff", "--quiet", "HEAD"], cwd=ROOT, check=True)
    source = subprocess.check_output(["git", "archive", "--prefix=bloody-java/", "HEAD"], cwd=ROOT)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        stage = Path(tmp)
        with tarfile.open(fileobj=io.BytesIO(source)) as archive:
            archive.extractall(stage, filter="data")
        project = stage / "bloody-java"
        upstream = project / "openjdk"
        upstream.mkdir()
        revisions = []
        for line in (project / "versions.lock").read_text().splitlines():
            if line and not line.startswith("#"):
                ver, tag, commit, _ = line.split()
                v = int(ver)
                require(PINS[v] == commit, "Unexpected source revision")
                name = f"jdk{v}u.git"
                info = mirror(mirrors / name, upstream / name, v, tag)
                revisions.append(info)
                print(f"JDK {v}: {info['files']} files, {info['reachable_objects']} objects", flush=True)
        (upstream / "revisions.json").write_text(json.dumps(revisions, indent=2) + "\n")
        subprocess.run([project / "build-local", "--check"], cwd=project, check=True)
        subprocess.run([sys.executable, project / "tools/changed-sources.py", upstream, core,
                        upstream / "changes", "--date", modified.isoformat()],
                       cwd=project, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), check=True)
        output = stage / target.name
        with tarfile.open(output, mode="x") as tar:
            tar.add(project, arcname="bloody-java", filter=metadata)
        require(output.stat().st_size < 2 * 2**30, "Unexpected package size")
        os.link(output, target)
    print(f"{digest(target)}  {target.name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mirrors", type=Path, required=True, help="openjdk/ from the matching full source archive")
    parser.add_argument("--objects", type=Path, required=True, help="Output of tools/native.sh")
    parser.add_argument("--date", type=date.fromisoformat, required=True, help="Modification date YYYY-MM-DD")
    parser.add_argument("--output", type=Path, required=True, help="Existing release assets directory")
    args = parser.parse_args()
    package(args.mirrors.resolve(strict=True), args.objects.resolve(strict=True),
            args.date, args.output.resolve(strict=True))
