"""The study's items: which clip or drawing goes to which page variant, and the images and labels each carries."""
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from called_shot import frames
from called_shot.harness import Item

A11_SHOWN_WIDTH = 500       # the A11 page shows a clip this many CSS px wide
LANDSCAPE, PORTRAIT = (1280, 704), (704, 1280)
A13_FRAMES = 121

_FIELDS = {"a11_clip": ("q1", "q2"), "a11_drawing": ("q3",), "a13_burst": ("answer",), "a13_push": ("answer",)}


@dataclass(frozen=True)
class Entry:
    study: str                              # "a11", "a13" or "smoke"
    variant: str                            # a11_clip, a11_drawing, a13_burst, a13_push
    study_code: str                         # the page's own opaque code (S1..S4 for smoke)
    cell: str                               # clip cell id, or the panel id for a drawing-only item
    clip: Path | None
    panel: Path
    src_size: tuple[int, int] | None
    shown: tuple[int, int] | None
    cover: tuple[int, int] | None
    n_frames: int | None


def _json(path: Path):
    return json.loads(path.read_text())


def _find_clip(root: Path, cell: str) -> Path:
    hits = sorted((root / "runs").glob(f"*/{cell}.mp4"))
    if len(hits) != 1:
        raise FileNotFoundError(f"{cell}: expected one clip under runs/, found {len(hits)}")
    return hits[0]


def _a11_clip_entry(root: Path, study: str, code: str, cell: str, variant: str, cover=None, n_frames=None):
    clip = _find_clip(root, cell)
    info = frames.probe(clip, count=False)
    w, h = info["width"], info["height"]
    shown = None if cover else (A11_SHOWN_WIDTH, round(A11_SHOWN_WIDTH * h / w))
    return Entry(study, variant, code, cell, clip, root / "dataset" / "panels" / f"{cell.split('_')[0]}.png",
                 (w, h), shown, cover, n_frames)


def _a13_entry(root: Path, study: str, variant: str, code: str, cell: str, source: str | None = None,
               size: tuple[int, int] | None = None):
    clip = root / source if source else _find_clip(root, cell)
    if size is None:
        info = frames.probe(clip, count=False)
        size = (info["width"], info["height"])
    w, h = size
    return Entry(study, variant, code, cell, clip, root / "dataset" / "panels" / f"{cell.split('_')[0]}.png",
                 (w, h), None, PORTRAIT if h > w else LANDSCAPE, A13_FRAMES)


def _drawing_entry(root: Path, study: str, code: str, panel_id: str):
    from PIL import Image
    panel = root / "dataset" / "panels" / f"{panel_id}.png"
    with Image.open(panel) as im:
        size = im.size
    return Entry(study, "a11_drawing", code, panel_id, None, panel, size, None, None, None)


def study_plan(release_root: Path) -> dict[str, list[Entry]]:
    """The registered items per page variant, from the public release's maps; the attention repeats are skipped."""
    root = Path(release_root)
    a11 = _json(root / "analysis/human_check2/mapping.json")
    repeats = {"c61", "c62"}
    clips = [_a11_clip_entry(root, "a11", code, cell, "a11_clip")
             for code, cell in a11["opaque_to_cell"].items() if code not in repeats]
    base = _json(root / "analysis/human_check2/baseline_mapping.json")["panel_opaque_to_name"]
    drawings = [_drawing_entry(root, "a11", code, name) for code, name in base.items()]

    plan = {"a11_clip": clips, "a11_drawing": drawings}
    a13 = _json(root / "analysis/adherence_a13/mapping.json")["studies"]
    for kind in ("burst", "push"):
        sources = _json(root / f"analysis/adherence_a13/{kind}/media-sources.json")["clips"]
        plan[f"a13_{kind}"] = [
            _a13_entry(root, "a13", f"a13_{kind}", code, cell, sources[cell]["source"],
                       (sources[cell]["source_video"]["width"], sources[cell]["source_video"]["height"]))
            for code, cell in a13[kind]["code_to_cell"].items()]
    return plan


def smoke_plan(release_root: Path) -> list[Entry]:
    """Four items in neither study, one per page variant, for the smoke test."""
    root = Path(release_root)
    return [
        _a11_clip_entry(root, "smoke", "S1", "cip-act-tank-1_idle_wan22", "a11_clip"),
        _a13_entry(root, "smoke", "a13_burst", "S2", "act-black-2_idle_gen45"),
        _a13_entry(root, "smoke", "a13_push", "S3", "cu-tone-3_idle_h3"),
        _drawing_entry(root, "smoke", "S4", "est-line-1"),
    ]


def item_code(entry: Entry) -> str:
    """Opaque, stable, and never sent to a vendor."""
    return hashlib.sha256((entry.variant + entry.cell).encode()).hexdigest()[:12]


def _images(entry: Entry, work_dir: Path) -> tuple[frames.Frame | None, list[frames.Frame]]:
    out = Path(work_dir) / entry.variant / item_code(entry)
    drawing = frames.prepare_drawing(entry.panel, out)
    if entry.clip is None:
        return drawing, []
    return drawing, frames.cut_frames(entry.clip, out, cover=entry.cover, n_frames=entry.n_frames, shown=entry.shown)


def _check_banned(texts: list[str], banned: tuple[str, ...]) -> None:
    for text in texts:
        for term in banned:
            if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text, re.IGNORECASE):
                raise ValueError(f"banned term {term!r} in request text")


def build(entries: list[Entry], work_dir: Path, prompts_by_variant: dict[str, str],
          banned: tuple[str, ...] = ()) -> list[Item]:
    """Cut every entry's images under work_dir and return one Item each: the drawing first, then the 16 frames."""
    built = []
    for e in entries:
        prompt = prompts_by_variant[e.variant]
        drawing, cut = _images(e, work_dir)
        labels = ["Image 1: the original image"] + [f"Image {i}: {f.caption}" for i, f in enumerate(cut, start=2)]
        _check_banned([prompt, *labels], banned)
        built.append(Item(code=item_code(e), text=prompt,
                          image_paths=tuple(str(f.path) for f in [drawing, *cut]),
                          fields=_FIELDS[e.variant], labels=tuple(labels)))
    return built


def manifest(entries: list[Entry], work_dir: Path) -> list[dict]:
    """Every image the study sends: its item code, path, sha256 and size, plus the ffmpeg build that made it."""
    rows = []
    for e in entries:
        drawing, cut = _images(e, work_dir)
        for f in [drawing, *cut]:
            rows.append({"code": item_code(e), "variant": e.variant, "index": f.index, "path": str(f.path),
                         "sha256": f.sha256, "size": list(f.size), "ffmpeg": frames.ffmpeg_version()})
    return rows
