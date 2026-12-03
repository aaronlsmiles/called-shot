"""Cuts 16 evenly spaced, captioned, resized frames from a clip and records each one's sha256."""
import functools
import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

# Lanczos with exact rounding, so a re-cut on the same ffmpeg build gives the same bytes.
_SWS = "lanczos+accurate_rnd+full_chroma_int"
_BITEXACT = ["-map_metadata", "-1", "-fflags", "+bitexact", "-flags:v", "+bitexact"]


@dataclass(frozen=True)
class Frame:
    index: int          # frame number in the source clip, from 0
    caption: str        # "Frame k of 16, t = x.xx s"
    path: Path
    sha256: str
    size: tuple[int, int]


@functools.cache
def ffmpeg_version() -> str:
    """First line of `ffmpeg -version`: frame hashes hold only on the same build, so the manifest records it."""
    out = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, check=True).stdout
    return out.splitlines()[0]


def frame_indices(n_frames: int, k: int = 16) -> list[int]:
    """k source-frame indices evenly spaced from the first frame (0) to the last (n_frames - 1)."""
    if k < 2 or n_frames < k:
        raise ValueError(f"need at least {k} frames, got {n_frames}")
    span = n_frames - 1
    # Integer round-half-up: no float drift between machines.
    return [(2 * i * span + (k - 1)) // (2 * (k - 1)) for i in range(k)]


def caption(position: int, index: int, fps: float, k: int = 16) -> str:
    """"Frame 5 of 16, t = 1.33 s" for the 1-based position, the source index and the frame rate."""
    return f"Frame {position} of {k}, t = {index / fps:.2f} s"


def target_size(src: tuple[int, int], shown: tuple[int, int] | None = None, base: int = 768) -> tuple[int, int]:
    """(w, h) keeping the source aspect: long edge is base px, or the page's displayed long edge if larger."""
    w, h = src
    long_edge = max(base, max(shown)) if shown else base
    scale = long_edge / max(w, h)
    return (long_edge, round(h * scale)) if w >= h else (round(w * scale), long_edge)


def probe(clip: Path, count: bool = True) -> dict:
    """Width, height and frame count of the first video stream. count=True decodes to count (what a cut needs,
    since a container's header count can be wrong); False reads the header only."""
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
           "stream=width,height,nb_frames,nb_read_frames", "-of", "json", str(clip)]
    if count:
        cmd.insert(1, "-count_frames")
    s = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)["streams"][0]
    return {"width": int(s["width"]), "height": int(s["height"]),
            "nb_frames": int(s["nb_read_frames"] if count else s["nb_frames"])}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args], check=True)


def cut_frames(clip: Path, out_dir: Path, fps: float = 24.0, k: int = 16, long_edge: int = 768,
               cover: tuple[int, int] | None = None, n_frames: int | None = None,
               shown: tuple[int, int] | None = None) -> list[Frame]:
    """Write k frames of the clip to out_dir as PNG; the same clip and tool always give the same hashes.
    cover: first scale to cover this (w, h) and centre-crop to it, as the A13 rating copies were made.
    n_frames: use only the first n_frames source frames (A13's copies keep 121). shown: the page's displayed size,
    passed to target_size."""
    info = probe(clip)
    src = (info["width"], info["height"])
    total = min(n_frames, info["nb_frames"]) if n_frames else info["nb_frames"]
    indices = frame_indices(total, k)
    size = target_size(cover or src, shown, long_edge)

    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("frame_*.png"):
        old.unlink()

    chain = []
    if cover:
        # A13's copies were retimed to constant 24 fps before anything else; reproduce that step.
        chain.append(f"fps={fps:g}")
    chain.append("select='" + "+".join(f"eq(n\\,{i})" for i in indices) + "'")
    if cover:
        cw, ch = cover
        chain += [f"scale={cw}:{ch}:force_original_aspect_ratio=increase:flags=lanczos", f"crop={cw}:{ch}", "setsar=1"]
    chain += [f"scale={size[0]}:{size[1]}:flags={_SWS}", "format=rgb24"]

    _ffmpeg(["-i", str(clip), "-map", "0:v:0", "-an", "-vf", ",".join(chain), "-fps_mode", "passthrough",
             "-frames:v", str(k), "-sws_flags", _SWS, *_BITEXACT, "-start_number", "1",
             str(out_dir / "frame_%02d.png")])

    out = []
    for pos, idx in enumerate(indices, start=1):
        path = out_dir / f"frame_{pos:02d}.png"
        if not path.exists():
            raise RuntimeError(f"ffmpeg produced fewer than {k} frames for {clip.name}")
        with Image.open(path) as im:
            got = im.size
        out.append(Frame(idx, caption(pos, idx, fps, k), path, _sha256(path), got))
    return out


def prepare_drawing(panel: Path, out_dir: Path, long_edge: int = 768) -> Frame:
    """The original drawing as one PNG at target_size(panel size), index -1, caption "the original image"."""
    with Image.open(panel) as im:
        size = target_size(im.size, None, long_edge)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{panel.stem}.png"
    _ffmpeg(["-i", str(panel), "-vf", f"scale={size[0]}:{size[1]}:flags={_SWS},format=rgb24",
             "-frames:v", "1", "-sws_flags", _SWS, *_BITEXACT, str(path)])
    return Frame(-1, "the original image", path, _sha256(path), size)
