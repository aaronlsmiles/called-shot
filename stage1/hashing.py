"""The Stage 1 freeze: which files the hash covers, the manifest that lists them, and the one write of FROZEN.sha256.

    python3 -m stage1.hashing write|freeze|print

The manifest uses the same line format as the protocol's (`<sha256>  <relative path>`, sorted); the hash is the
sha256 of that text. Spend files, replies, decisions and tests are outside it, so the run's own bookkeeping never
moves the hash.
"""
import hashlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MANIFEST = "stage1/MANIFEST.sha256"
FROZEN = "stage1/FROZEN.sha256"
SKIP = {".DS_Store"}
# Globs are relative to the repo root; a file that does not exist yet is simply not listed.
INCLUDE = (
    "stage1/*.py",
    "stage1/wrappers/*",
    "stage1/protocol-stage1.md",
    "stage1/settings-stage1.json",
    "stage1/images.json",
    "stage1/a13-twelve.json",
    "stage1/edsl-pin.txt",
    "stage1/edsl-requirements.txt",
    "stage1/edsl/prompts.json",
)


def _paths(root: Path) -> list[str]:
    root = Path(root)
    found = {p.relative_to(root).as_posix() for pattern in INCLUDE for p in root.glob(pattern)
             if p.is_file() and p.name not in SKIP and "__pycache__" not in p.parts}
    return sorted(found - {MANIFEST, FROZEN})


def manifest_text(root: Path = REPO) -> str:
    root = Path(root)
    return "".join(f"{hashlib.sha256((root / r).read_bytes()).hexdigest()}  {r}\n" for r in _paths(root))


def stage1_hash(root: Path = REPO) -> str:
    return hashlib.sha256(manifest_text(root).encode("utf-8")).hexdigest()


def write_manifest(root: Path = REPO) -> str:
    text = manifest_text(root)
    (Path(root) / MANIFEST).write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def freeze(root: Path = REPO) -> str:
    root = Path(root)
    target = root / FROZEN
    if target.exists():
        raise FileExistsError(f"{FROZEN} already exists; a frozen stage is not frozen twice")
    digest = write_manifest(root)
    with open(target, "x", encoding="utf-8") as fh:
        fh.write(digest + "\n")
    return digest


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1 or argv[0] not in ("write", "freeze", "print"):
        print("usage: python3 -m stage1.hashing write|freeze|print", file=sys.stderr)
        return 2
    try:
        digest = {"write": write_manifest, "freeze": freeze, "print": stage1_hash}[argv[0]]()
    except FileExistsError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    print(digest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
