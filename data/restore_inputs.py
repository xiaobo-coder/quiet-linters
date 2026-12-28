"""Restore the larger archived study inputs before running the offline analysis."""
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import tarfile
from tempfile import NamedTemporaryFile

DATA = Path(__file__).resolve().parent
ROOT = DATA.parent


def checksum(value):
    return hashlib.sha256(value).hexdigest()


def restore():
    with (DATA / "inputs.json").open(encoding="utf-8") as file:
        entries = json.load(file)

    pending = {}
    for row in entries:
        relative = PurePosixPath(row["path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"Unexpected input path: {relative}")
        target = (ROOT / relative).resolve()
        if not target.is_relative_to(ROOT):
            raise ValueError(f"Path outside the repository: {relative}")
        if target.exists():
            if checksum(target.read_bytes()) != row["sha256"]:
                raise ValueError(f"Existing input differs from the release: {relative}")
            continue
        member = relative.with_suffix("") if row["gzip_header"] else relative
        pending[str(member)] = (target, row)

    if not pending:
        return
    with tarfile.open(DATA / "inputs.tar.xz", "r|xz") as archive:
        for member in archive:
            if member.name not in pending:
                continue
            target, row = pending.pop(member.name)
            if not member.isfile() or member.size != row["size"]:
                raise ValueError(f"Invalid data member: {member.name}")
            payload = archive.extractfile(member).read()
            if row["gzip_header"]:
                # Recreate the release's original gzip header and level-9 stream.
                compressed = gzip.compress(payload, compresslevel=9, mtime=0)
                payload = bytes.fromhex(row["gzip_header"]) + compressed[10:]
            if checksum(payload) != row["sha256"]:
                raise ValueError(f"Restored input differs from the release: {member.name}")
            target.parent.mkdir(exist_ok=True, parents=True)
            with NamedTemporaryFile(dir=target.parent, delete=False) as temp:
                path = Path(temp.name)
                try:
                    temp.write(payload)
                    temp.close()
                    os.replace(path, target)
                finally:
                    path.unlink(missing_ok=True)
    if pending:
        raise ValueError(f"Missing archive members: {', '.join(sorted(pending))}")


if __name__ == "__main__":
    restore()
