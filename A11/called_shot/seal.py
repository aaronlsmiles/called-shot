"""Writes SHA256SUMS over a bundle (public files plus held-back files by name and hash) and the seal that is its hash."""
import hashlib
from pathlib import Path

LIST_NAME = "SHA256SUMS"
# SEAL.md carries the seal itself, so listing it would make the seal depend on its own text.
_TOP_UNLISTED = {LIST_NAME, "SEAL.md"}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _files(root: Path, prefix: str = "", top_unlisted=frozenset()) -> dict[str, Path]:
    if not root.is_dir():
        raise FileNotFoundError(root)
    found = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if not p.is_file() or p.name == ".DS_Store" or (len(rel.parts) == 1 and p.name in top_unlisted):
            continue
        found[prefix + rel.as_posix()] = p
    return found


def build_seal(public_dir: Path, held_dir: Path) -> str:
    """Write public_dir/SHA256SUMS ("<hex>  <name>" per line, sorted) listing every public file and every file in
    held_dir as "held/<name>", never itself; return the sha256 (hex) of that list."""
    public_dir, held_dir = Path(public_dir), Path(held_dir)
    public = _files(public_dir, top_unlisted=_TOP_UNLISTED)
    if any(n.startswith("held/") for n in public):
        raise ValueError("a public file under held/ would be listed as a held-back one")
    entries = {**public, **_files(held_dir, "held/")}
    text = "".join(f"{_sha256(entries[n])}  {n}\n" for n in sorted(entries))
    (public_dir / LIST_NAME).write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def verify(public_dir: Path, held_dir: Path | None = None) -> list[str]:
    """Names whose current hash differs from SHA256SUMS (or are missing); held files are checked only if held_dir is given."""
    public_dir = Path(public_dir)
    bad = []
    for line in (public_dir / LIST_NAME).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, name = line.split("  ", 1)
        if name.startswith("held/"):
            if held_dir is None:
                continue
            base, rel = Path(held_dir), name[len("held/"):]
        else:
            base, rel = public_dir, name
        path = base / rel
        if ".." in Path(rel).parts or not path.is_file() or _sha256(path) != digest:
            bad.append(name)
    return sorted(bad)
