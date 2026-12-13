"""The text each arm sends, and the items it sends it with. V, R and R2 use the frozen clip text unchanged; P and
P2 add one persona sentence to it; C is a bare prompt with no wrapper and no page."""
from pathlib import Path

from called_shot import items as study_items
from called_shot import prompts

REPO = Path(__file__).resolve().parents[1]
PROTOCOL = REPO / "protocol"
WRAPPERS = Path(__file__).resolve().parent / "wrappers"
VARIANT = "a11_clip"
FIRST_SENTENCE = "You are one rater in a study of short animated clips made from still ink drawings."

PERSONAS = ("illustrator", "animator", "editor", "comics_reader", "casual_viewer", "art_teacher")
FROZEN_ARMS = ("V", "R", "R2")
PERSONA_ARMS = ("P", "P2")
ARMS = FROZEN_ARMS + PERSONA_ARMS + ("C",)

TEXTS = ("V", *(f"P:{p}" for p in PERSONAS), "C")


def _check(arm: str, persona: str | None) -> None:
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r}")
    if arm in PERSONA_ARMS:
        if persona not in PERSONAS:
            raise ValueError(f"arm {arm} needs a persona from {PERSONAS}, got {persona!r}")
    elif persona is not None:
        raise ValueError(f"arm {arm} takes no persona, got {persona!r}")


def wrapper(arm: str, persona: str | None = None) -> str:
    _check(arm, persona)
    if arm == "C":
        return (WRAPPERS / "cold.txt").read_text()
    base = (PROTOCOL / "wrappers" / f"{VARIANT}.txt").read_text()
    if arm in FROZEN_ARMS:
        return base
    if base.count(FIRST_SENTENCE) != 1:
        raise ValueError("the clip wrapper does not carry its first sentence exactly once")
    sentence = (WRAPPERS / f"persona_{persona}.txt").read_text().strip()
    return base.replace(FIRST_SENTENCE, FIRST_SENTENCE + " " + sentence, 1)


def prompt(arm: str, persona: str | None = None) -> str:
    text = wrapper(arm, persona)
    if arm == "C":
        return text.rstrip("\n")
    return prompts.build_prompt(sorted((PROTOCOL / "instrument" / VARIANT).glob("*.txt")), text)


def text_for(text_id: str) -> tuple[str, str | None]:
    """Map one of TEXTS back to (arm, persona)."""
    if text_id not in TEXTS:
        raise ValueError(f"unknown text id {text_id!r}")
    arm, _, persona = text_id.partition(":")
    return arm, persona or None


def items(arm: str, entries, work_dir: Path, persona: str | None = None, banned: tuple[str, ...] = ()):
    wrong = [e.cell for e in entries if e.variant != VARIANT]
    if wrong:
        raise ValueError(f"entries must all be {VARIANT}; got others: {wrong}")
    return study_items.build(entries, work_dir, {VARIANT: prompt(arm, persona)}, banned)
