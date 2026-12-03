"""Pulls the human raters' page text, word for word, out of the public StillDrawn release.

Sources are read as text or with `ast`; none of the release's code is imported or run."""
import ast
import hashlib
import json
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path

HARNESS = "analysis/human_check/build_harness.py"
PREPARE = "analysis/adherence/prepare.py"
STUDY_YAML = {"a13_burst": "analysis/adherence_a13/burst/study.yaml",
              "a13_push": "analysis/adherence_a13/push/study.yaml"}
MAPS = ("analysis/human_check2/mapping.json", "analysis/human_check2/baseline_mapping.json",
        "analysis/adherence_a13/mapping.json")
VARIANTS = ("a11_clip", "a11_drawing", "a13_burst", "a13_push")

# Words of the page that only describe a rater's session, not what is being asked. Each is cut only if present
# exactly, so a changed source raises instead of passing quietly.
A11_SESSION_TAIL = (" Please do it in one sitting, without discussing it with anyone first."
                    " You can change an answer with Back before finishing.")
A13_SESSION_TAIL = " You can change an answer with Back before finishing."


class SourceMismatch(Exception):
    """A source no longer holds the text the extraction expects."""


class _Names(ast.NodeTransformer):
    """Replaces a bare name with the literal an earlier assignment gave it, so `{"clause": CLAUSE}` evaluates."""

    def __init__(self, env: dict):
        self.env = env

    def visit_Name(self, node):
        return ast.copy_location(ast.parse(repr(self.env[node.id]), mode="eval").body, node) \
            if node.id in self.env else node


def _literals(path: Path, names: set[str]) -> dict:
    """Module-level literal assignments `NAME = <literal>` in a Python file, read without running it. A literal may
    refer to a name assigned literally above it."""
    env, found = {}, {}
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            try:
                env[name] = ast.literal_eval(_Names(env).visit(ast.parse(ast.unparse(node.value), mode="eval")).body)
            except (ValueError, KeyError, SyntaxError):
                continue
            if name in names:
                found[name] = env[name]
    missing = names - found.keys()
    if missing:
        raise SourceMismatch(f"{path.name}: not found: {sorted(missing)}")
    return found


class _Blocks(HTMLParser):
    """The text of each p, li and h2 in page order, tags stripped and whitespace collapsed."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks: list[tuple[str, str | None, str]] = []
        self._open: tuple[str, str | None, list[str]] | None = None

    def handle_starttag(self, tag, attrs):
        if tag in ("p", "li", "h2"):
            self._open = (tag, dict(attrs).get("class"), [])

    def handle_data(self, data):
        if self._open:
            self._open[2].append(data)

    def handle_endtag(self, tag):
        if self._open and tag == self._open[0]:
            text = " ".join("".join(self._open[2]).split())
            if text:
                self.blocks.append((tag, self._open[1], text))
            self._open = None


def _blocks(html_text: str) -> list[tuple[str, str | None, str]]:
    p = _Blocks()
    p.feed(html_text)
    return p.blocks


def _strip_emphasis(text: str) -> str:
    return " ".join(re.sub(r"<[^>]+>|\*\*", "", text).split())


def _card(template: str, card_id: str, next_id: str, consts: dict) -> str:
    """One card of page_html's template with its {NAME} and label-list expressions filled from the constants."""
    start = template.index(f'<div class="card" id="{card_id}"')
    end = template.index(f'<div class="card" id="{next_id}"')
    html_text = template[start:end]

    def labels(m):
        return "".join(f"<li>{label}</li>" for label in consts[m.group(1)])

    html_text = re.sub(r"\{''\.join\(f'<li>\{l\}</li>' for l in (\w+)\)\}", labels, html_text)
    html_text = re.sub(r"\{([A-Z][A-Z0-9_]*)\}", lambda m: consts[m.group(1)], html_text)
    if "{" in html_text or "}" in html_text:
        raise SourceMismatch(f"unfilled expression in the {card_id} card of page_html")
    return html_text


def _expect(blocks, i: int, tag: str, cls: str | None, text: str | None = None) -> str:
    if i >= len(blocks) or blocks[i][0] != tag or blocks[i][1] != cls or (text is not None and blocks[i][2] != text):
        got = blocks[i] if i < len(blocks) else None
        raise SourceMismatch(f"page_html block {i}: expected <{tag} class={cls!r}> {text!r}, got {got!r}")
    return blocks[i][2]


def _cut(text: str, tail: str) -> str:
    if tail not in text:
        raise SourceMismatch(f"expected session wording not found: {tail!r}")
    return text.replace(tail, "")


def _numbered(labels: list[str]) -> str:
    return "\n".join(f"{k}. {label}" for k, label in enumerate(labels, 1))


def _a11(root: Path) -> dict[str, list[tuple[str, str]]]:
    path = root / HARNESS
    names = {"Q1", "Q1_LABELS", "Q1_MECH", "Q1_TONE", "Q2", "Q2_LABELS", "Q2_NOTE", "Q2_CONT",
             "Q3", "Q3_LABELS", "WATCH_NOTE"}
    consts = _literals(path, names)
    tree = ast.parse(path.read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "page_html")
    template = ast.get_source_segment(path.read_text(), fn)
    intro = _blocks(_card(template, "intro", "rate", consts))
    rate = _blocks(_card(template, "rate", "done", consts))
    clean = {k: (_strip_emphasis(v) if isinstance(v, str) else [_strip_emphasis(x) for x in v])
             for k, v in consts.items()}

    # The intro card is the full instruction page; the rate card is the screen a rater answers on, and it alone
    # carries question 2's direction line as the rater sees it.
    _expect(intro, 0, "h2", None)
    welcome = _expect(intro, 1, "p", None)
    q1 = _expect(intro, 2, "p", "q", f"1. “{clean['Q1']}”")
    dir1 = _expect(intro, 3, "p", "dir")
    for k, label in enumerate(clean["Q1_LABELS"]):
        _expect(intro, 4 + k, "li", None, label)
    _expect(intro, 9, "p", "note", clean["Q1_MECH"])
    _expect(intro, 10, "p", "note2", clean["Q1_TONE"])
    q2 = _expect(intro, 11, "p", "q", f"2. “{clean['Q2']}”")
    _expect(intro, 12, "p", "dir")
    for k, label in enumerate(clean["Q2_LABELS"]):
        _expect(intro, 13 + k, "li", None, label)
    _expect(intro, 18, "p", "note", clean["Q2_NOTE"])
    _expect(intro, 19, "p", "note", clean["Q2_CONT"])
    watch = _expect(intro, 20, "p", "note", clean["WATCH_NOTE"])
    differ = _expect(intro, 21, "p", None)
    eye = _cut(_expect(intro, 22, "p", None), A11_SESSION_TAIL)
    if not differ.startswith("The two are different questions") or not eye.startswith("Go with your eye"):
        raise SourceMismatch("the closing paragraphs of page_html changed")

    _expect(rate, 0, "p", "watch", clean["WATCH_NOTE"])
    _expect(rate, 1, "p", "q", q1)
    if _expect(rate, 2, "p", "dir") != dir1:
        raise SourceMismatch("question 1's direction line differs between the two cards")
    _expect(rate, 3, "p", "note2", clean["Q1_MECH"])
    _expect(rate, 4, "p", "q", q2)
    dir2 = _expect(rate, 5, "p", "dir")
    _expect(rate, 6, "p", "note2", clean["Q2_NOTE"])
    _expect(rate, 7, "p", "note2", clean["Q2_CONT"])

    # Question 3's page is not in page_html; its direction line is question 1's, which the public A6 page
    # test checks against the served wording.
    q3 = f"“{clean['Q3']}”"
    return {
        "a11_clip": [
            ("01_intro.txt", welcome),
            ("02_question_1.txt", f"{q1}\n{dir1}\n\n{_numbered(clean['Q1_LABELS'])}\n\n"
                                  f"{clean['Q1_MECH']}\n\n{clean['Q1_TONE']}"),
            ("03_question_2.txt", f"{q2}\n{dir2}\n\n{_numbered(clean['Q2_LABELS'])}\n\n"
                                  f"{clean['Q2_NOTE']}\n\n{clean['Q2_CONT']}"),
            ("04_watch.txt", watch),
            ("05_closing.txt", f"{differ}\n\n{eye}"),
        ],
        "a11_drawing": [
            ("01_question.txt", f"{q3}\n{dir1}\n\n{_numbered(clean['Q3_LABELS'])}\n\n{clean['Q1_MECH']}"),
        ],
    }


def _yaml_value(text: str, key: str, after: str | None = None) -> str:
    """The JSON-quoted string after `key:` in a study.yaml, optionally the first one after a line `after`."""
    lines = text.splitlines()
    start = lines.index(after) if after else 0
    for line in lines[start:]:
        m = re.match(rf'\s*(?:- )?{key}: ("(?:[^"\\]|\\.)*")\s*$', line)
        if m:
            return json.loads(m.group(1))
    raise SourceMismatch(f"study.yaml has no {key!r}")


def _yaml_list(text: str, header: str) -> list[str]:
    """The `- "..."` items under the first line equal to `header` (indentation ignored)."""
    lines = [l for l in text.splitlines()]
    start = next(i for i, l in enumerate(lines) if l.strip() == header)
    indent = len(lines[start]) - len(lines[start].lstrip())
    out = []
    for line in lines[start + 1:]:
        m = re.match(r'(\s*)- ("(?:[^"\\]|\\.)*")\s*$', line)
        if not m or len(m.group(1)) <= indent:
            break
        out.append(json.loads(m.group(2)))
    if not out:
        raise SourceMismatch(f"study.yaml has no list under {header!r}")
    return out


def _a13(root: Path) -> dict[str, list[tuple[str, str]]]:
    consts = _literals(root / PREPARE, {"INTRO", "WATCH_NOTE", "BURST_CLAUSE", "PUSH_CLAUSE", "BURST", "PUSH"})
    out = {}
    for variant, spec_name, clause_name in (("a13_burst", "BURST", "BURST_CLAUSE"), ("a13_push", "PUSH", "PUSH_CLAUSE")):
        spec = consts[spec_name]
        yaml_text = (root / STUDY_YAML[variant]).read_text()
        question = _yaml_value(yaml_text, "text")
        direction = _yaml_value(yaml_text, "direction")
        note = _yaml_list(yaml_text, "notes:")
        # study.yaml is generated from prepare.py; the two must still agree before either is sent to a model.
        checks = [
            (_yaml_list(yaml_text, "intro:") == consts["INTRO"], "intro"),
            (_yaml_value(yaml_text, "watch_note") == consts["WATCH_NOTE"], "watch note"),
            (_yaml_list(yaml_text, "labels:") == spec["labels"], "labels"),
            (direction == spec["question"]["direction"], "direction line"),
            (note == [spec["question"]["note"]], "note"),
            (f'**"{consts[clause_name]}"**' in question and question.startswith("The clip was asked for this motion:"),
             "question text"),
        ]
        bad = [name for ok, name in checks if not ok]
        if bad:
            raise SourceMismatch(f"{variant}: study.yaml and prepare.py disagree on: {bad}")
        intro = [_strip_emphasis(p) for p in consts["INTRO"]]
        intro[2] = _cut(intro[2], A13_SESSION_TAIL)
        out[variant] = [
            ("01_intro.txt", "\n\n".join(intro)),
            ("02_question.txt", f"{_strip_emphasis(question)}\n{direction}\n\n{_numbered(spec['labels'])}\n\n{note[0]}"),
            ("03_watch.txt", consts["WATCH_NOTE"]),
        ]
    return out


def _release_commit(root: Path) -> str:
    return subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], check=True,
                          capture_output=True, text=True).stdout.strip()


def extract(release_root: Path, out_dir: Path) -> dict[str, list[Path]]:
    """Write each page variant's instrument files under out_dir/<variant>/ and out_dir/SOURCES.sha256.
    Returns variant -> files in page order."""
    root, out_dir = Path(release_root), Path(out_dir)
    texts = {**_a11(root), **_a13(root)}
    written: dict[str, list[Path]] = {}
    for variant in VARIANTS:
        folder = out_dir / variant
        folder.mkdir(parents=True, exist_ok=True)
        written[variant] = []
        for name, text in texts[variant]:
            path = folder / name
            path.write_text(text + "\n", encoding="utf-8")
            written[variant].append(path)
    sources = sorted({HARNESS, PREPARE, *STUDY_YAML.values(), *MAPS})
    lines = [f"{hashlib.sha256((root / s).read_bytes()).hexdigest()}  {s}" for s in sources]
    lines.append(f"release-commit {_release_commit(root)}")
    (out_dir / "SOURCES.sha256").write_text("\n".join(lines) + "\n")
    return written
