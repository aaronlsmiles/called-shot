"""Builds each request's text from the registered instrument files plus the wrapper, and hashes it."""
import hashlib
import json
import re
from pathlib import Path

from called_shot import instrument


def _reject_banned(text: str, banned: tuple[str, ...]) -> None:
    """Whole-word, case-insensitive match; lookarounds rather than \\b so a term may start or end in punctuation."""
    for term in banned:
        if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text, re.IGNORECASE):
            raise ValueError(f"banned term in request text: {term!r}")


def instrument_hashes(files: list[Path]) -> dict[str, str]:
    """File name -> sha256 of that instrument file's bytes."""
    return {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}


def build_prompt(files: list[Path], wrapper: str) -> str:
    """The wrapper, then each instrument file's text unchanged, in the order given, joined by blank lines."""
    return "\n\n".join([wrapper, *(f.read_text() for f in files)])


def prompt_sha256(prompt: str) -> str:
    """sha256 (hex) of the prompt's UTF-8 bytes."""
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def verify_prompt(recorded_sha256: str, files: list[Path], wrapper: str) -> bool:
    """True when rebuilding the prompt from the files gives the recorded hash."""
    return prompt_sha256(build_prompt(files, wrapper)) == recorded_sha256


def residue(prompt: str, files: list[Path]) -> str:
    """What is left of the prompt once every instrument file's text is removed: the wrapper and nothing else."""
    for f in files:
        prompt = prompt.replace(f.read_text(), "", 1)
    return prompt


def request_text(prompt: str, captions: list[str], banned: tuple[str, ...] = ()) -> str:
    """The text a vendor receives: the prompt then the frame captions. Raises ValueError if a banned term
    (clip code, engine name, study name; case-insensitive) appears anywhere in it."""
    _reject_banned(prompt, banned)
    for caption in captions:
        _reject_banned(caption, banned)
    return prompt + "\n\n" + "\n".join(captions)


def request_parts(prompt: str, labels: list[str], image_paths: list[str],
                  banned: tuple[str, ...] = ()) -> list[tuple[str, str]]:
    """[("text", prompt), ("text", label_1), ("image", path_1), ...] in send order. Raises ValueError if a banned
    term (whole word, case-insensitive) appears in any text part, or if labels and images differ in number."""
    if len(labels) != len(image_paths):
        raise ValueError(f"{len(labels)} labels for {len(image_paths)} images")
    for text in (prompt, *labels):
        _reject_banned(text, banned)
    parts = [("text", prompt)]
    for label, path in zip(labels, image_paths):
        parts += [("text", label), ("image", path)]
    return parts


def banned_terms(release_root: Path) -> tuple[str, ...]:
    """Every clip code, cell id, panel id and engine name the rating maps and the build harness record, plus the
    study and tool names: what must never reach a model. Lower-case, sorted, without duplicates."""
    root = Path(release_root)
    terms = {"kling", "seedance", "runway", "midjourney", "stilldrawn", "a11", "a13", "prolific"}
    engines = instrument._literals(root / instrument.HARNESS, {"ENGINE_DIR"})["ENGINE_DIR"]
    terms |= set(engines) | set(engines.values())

    def cell_terms(cells):
        for cell in cells:
            terms.add(cell)
            terms.add(cell.rsplit("_", 2)[0])

    a11 = json.loads((root / "analysis/human_check2/mapping.json").read_text())
    terms |= set(a11["opaque_to_cell"]) | set(a11["attention_clips"])
    cell_terms(a11["opaque_to_cell"].values())
    base = json.loads((root / "analysis/human_check2/baseline_mapping.json").read_text())
    terms |= set(base["panel_opaque_to_name"]) | set(base["clip_to_panel"]) | set(base["clip_to_panel"].values())
    terms |= set(base["panel_opaque_to_name"].values())
    a13 = json.loads((root / "analysis/adherence_a13/mapping.json").read_text())
    for study in a13["studies"].values():
        terms |= set(study["code_to_cell"])
        cell_terms(study["code_to_cell"].values())
        for rep in study["repeats"]:
            terms |= {rep["alias"], rep["of"]}
    return tuple(sorted(t.lower() for t in terms))
