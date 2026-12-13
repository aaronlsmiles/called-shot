"""The ground set: the first human rating study's people's ratings, its 20 clips, their overlap with the two
sealed studies, and the terms no request may contain. Everything is read from the public release."""
import glob
import html
import importlib.util
import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from called_shot import items, prompts

REPO = Path(__file__).resolve().parents[1]
PAGE_FILES = sorted((REPO / "protocol/instrument/a11_clip").glob("*.txt"))
RATERS = ("AARON", "R2", "R3", "R4", "R5", "R6")


@dataclass(frozen=True)
class Ground:
    raters: tuple[str, ...]
    clips: tuple[str, ...]          # the study's opaque codes, c01..c20
    cells: tuple[str, ...]          # cells[i] is clip i's cell id
    q1: np.ndarray                  # register, raters x clips
    q2: np.ndarray                  # sameness, raters x clips


def _json(path: Path):
    return json.loads(Path(path).read_text())


def load(release: Path) -> Ground:
    root = Path(release) / "analysis/human_check"
    mapping = _json(root / "mapping.json")["opaque_to_cell"]
    clips = tuple(sorted(mapping))
    files = {_json(f)["rater"]: _json(f) for f in sorted(glob.glob(str(root / "ratings/ratings-*.json")))}
    raters = tuple(sorted(files, key=lambda r: (r != "AARON", r)))
    if raters != RATERS:
        raise ValueError(f"expected raters {RATERS}, found {raters}")
    q1 = np.full((len(raters), len(clips)), np.nan)
    q2 = np.full_like(q1, np.nan)
    for i, rater in enumerate(raters):
        for row in files[rater]["ratings"]:
            j = clips.index(row["clip"])
            q1[i, j], q2[i, j] = row["register"], row["sameness"]
    return Ground(raters, clips, tuple(mapping[c] for c in clips), q1, q2)


def _collect(release: Path):
    path = Path(release) / "analysis/human_check/collect.py"
    spec = importlib.util.spec_from_file_location("a6_public_collect", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def alpha_ordinal(matrix, release: Path | None = None) -> float:
    """Krippendorff's ordinal alpha, computed by the release's own function so the figure is the published one."""
    return _collect(release if release is not None else _default_release()).krippendorff_alpha_ordinal(matrix)


def _default_release() -> Path:
    # The ground set has no release of its own; the hub links the public release at a fixed place.
    return REPO.parents[1] / "repos" / "stilldrawn"


def entries(release: Path) -> list[items.Entry]:
    root = Path(release)
    g = load(root)
    return [items._a11_clip_entry(root, "a6", code, cell, "a11_clip") for code, cell in zip(g.clips, g.cells)]


def _a13_cells(release: Path) -> set[str]:
    studies = _json(Path(release) / "analysis/adherence_a13/mapping.json")["studies"]
    return {c for s in studies.values() for c in s["code_to_cell"].values()}


def overlap(release: Path) -> dict:
    g = load(release)
    a11 = set(_json(Path(release) / "analysis/human_check2/mapping.json")["opaque_to_cell"].values())
    return {"a11_clips": sorted(set(g.cells) & a11), "a13_clips": sorted(set(g.cells) & _a13_cells(release))}


def a13_twelve(release: Path) -> list[str]:
    return overlap(release)["a13_clips"]


def banned_terms(release: Path) -> tuple[str, ...]:
    root = Path(release)
    g = load(root)
    base = _json(root / "analysis/human_check/baseline_mapping.json")
    terms = set(prompts.banned_terms(root)) | set(g.clips) | set(g.cells)
    terms |= {cell.rsplit("_", 2)[0] for cell in g.cells}
    terms |= set(base["panel_opaque_to_name"]) | set(base["panel_opaque_to_name"].values())
    return tuple(sorted({t.lower() for t in terms}))


_BLOCK = re.compile(r"</?(?:p|li|ol|ul|div|br|h\d|textarea|button|style|script)\b[^>]*>", re.IGNORECASE)
_STYLE_SCRIPT = re.compile(r"<(style|script)\b.*?</\1>", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<[^>]*>")
_LIST_LINE = re.compile(r"^(\d)\. (.+)$")


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _page_text(page: str) -> str:
    page = _STYLE_SCRIPT.sub(" ", page)
    return _squash(html.unescape(_TAG.sub("", _BLOCK.sub(" ", page))))


def _ordered_items(page: str) -> list[list[str]]:
    """The text of each <li>, grouped by <ol>: the page draws a list's numbers itself, so they are not in its text."""
    lists = []
    for ol in re.findall(r"<ol\b[^>]*>(.*?)</ol>", _STYLE_SCRIPT.sub(" ", page), re.IGNORECASE | re.DOTALL):
        lists.append([_squash(html.unescape(_TAG.sub("", li)))
                      for li in re.findall(r"<li\b[^>]*>(.*?)</li>", ol, re.IGNORECASE | re.DOTALL)])
    return lists


def page_lines_missing_from(html_path: Path) -> list[str]:
    """Every non-empty line of the frozen page files that the rating page does not show. Text is compared as it is
    (typographic quotes and dashes included). A numbered line counts as shown when it appears with its number, or
    when its words are the n-th item of an ordered list on the page, which is how the page prints those numbers."""
    page = Path(html_path).read_text()
    text = _page_text(page)
    lists = _ordered_items(page)
    missing = []
    for f in PAGE_FILES:
        for raw in f.read_text().splitlines():
            line = _squash(raw)
            if not line or line in text:
                continue
            m = _LIST_LINE.match(line)
            if m and any(len(items_) >= int(m.group(1)) and items_[int(m.group(1)) - 1] == m.group(2)
                         for items_ in lists):
                continue
            missing.append(line)
    return missing
