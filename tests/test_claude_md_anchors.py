"""No rule is lost when CLAUDE.md is split by scope (#703).

CLAUDE.md is being split: the schema of each note type moves to `.claude/rules/<type>.md` (loaded by
Claude Code only when a note under its `paths:` is read or edited) and the mechanics of an operation
move to its skill. The move is meant to be verbatim. This net is the cheap half of that promise:
every anchor (`#N`, `D-N`, `INV-N`, `AUD-N`) CLAUDE.md carried at v1.415.107 must still be carried by
some file an agent actually loads.
"""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BASE = RAIZ / "tools" / "claude-md-anclas.txt"
ANCLA = re.compile(r"#\d{2,4}\b|\bD-\d+\b|\bINV-\d+\b|\bAUD-\d+\b")


def _loaded_by_an_agent() -> list:
    """The files an agent gets as instructions: always, by path, or by invoking a skill."""
    return ([RAIZ / "CLAUDE.md"] + sorted((RAIZ / ".claude" / "rules").glob("*.md"))
            + sorted((RAIZ / ".claude" / "skills").glob("*/SKILL.md")))


def test_no_anchor_of_claude_md_is_lost():
    base = set(BASE.read_text(encoding="utf-8").split())
    vivas = set()
    for f in _loaded_by_an_agent():
        vivas |= set(ANCLA.findall(f.read_text(encoding="utf-8")))
    perdidas = sorted(base - vivas)
    assert not perdidas, (
        "anclas que CLAUDE.md llevaba en v1.415.107 y ya no lleva ningún archivo que el agente "
        f"cargue (CLAUDE.md, .claude/rules/, skills): {perdidas}. Al mudar un párrafo, su ancla "
        "viaja con él (#703).")


def test_every_path_rule_declares_its_paths():
    """A rule without `paths:` loads at launch, like CLAUDE.md: it would save nothing and escape
    the size ratchet."""
    for f in sorted((RAIZ / ".claude" / "rules").glob("*.md")):
        head = f.read_text(encoding="utf-8").split("---")
        assert len(head) >= 3 and re.search(r"^paths:\s*\n\s+- \"vault/", head[1], re.M), (
            f"{f.name}: sin frontmatter `paths:` sobre `vault/` — se cargaría en toda sesión.")
