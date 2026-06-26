import hashlib
from pathlib import Path


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_dir(path: Path, exclude: set[str] | None = None) -> str:
    exclude = exclude or set()
    h = hashlib.sha256()
    for p in sorted([x for x in path.rglob("*") if x.is_file()]):
        rel = p.relative_to(path).as_posix()
        if rel in exclude:
            continue
        h.update(rel.encode("utf-8"))
        h.update(sha256_file(p).encode("utf-8"))
    return h.hexdigest()
