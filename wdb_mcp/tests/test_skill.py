"""The skills Claude answers with: uploadable, carrying WDB's rules as answering reads them, naming
exactly the connector's tools, and saying word for word what they share. Edit wdb_answer/GUIDELINES.md,
or one skill's shared section, and this fails until every skill says the same."""

import re
from pathlib import Path

import anyio
import pytest
from mcp import Client

from wdb_answer.cite import HONESTY, STYLE
from wdb_answer.fixtures import memory_backends, memory_kb
from wdb_mcp.server import SKILLS, build

each = pytest.mark.parametrize("skill", [f / "SKILL.md" for f in SKILLS.values()], ids=list(SKILLS))


@each
def test_the_skill_can_be_uploaded(skill):
    text = skill.read_text()
    front = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", text)
    # Claude's limits: the folder named as the skill, a short lowercase name, a description of at most 1,024 characters.
    assert front and front[1] == skill.parent.name and re.fullmatch(r"[a-z0-9-]{1,64}", front[1])
    assert 0 < len(front[2]) <= 1024 and "<" not in front[2]
    assert len(text.splitlines()) < 500


@each
def test_it_carries_wdbs_rules_word_for_word(skill):
    text = skill.read_text()
    assert STYLE in text and HONESTY in text


@each
def test_it_names_exactly_the_connectors_tools(skill):
    async def tools():
        async with Client(build(memory_backends(memory_kb()), caller=lambda: "ana")) as c:
            return {t.name for t in (await c.list_tools()).tools}

    assert set(re.findall(r"\bwdb_[a-z_]+", skill.read_text())) == anyio.run(tools)


def sections(skill: Path) -> dict[str, str]:
    parts = re.split(r"^## (.+)\n", skill.read_text(), flags=re.MULTILINE)
    return {heading: body.strip() for heading, body in zip(parts[1::2], parts[2::2])}


def test_what_the_skills_share_they_say_word_for_word():
    brain, proposal = (sections(SKILLS[name] / "SKILL.md") for name in ("wdb-brain", "wdb-proposal"))
    shared = brain.keys() & proposal.keys()
    assert shared >= {"The tools", "Answering a question", "Honesty: never break these", "Figures",
                      "Four kinds of source, kept apart", "Style"}
    assert {h: proposal[h] for h in shared} == {h: brain[h] for h in shared}
    assert '"Proposals say (not checked)"' in brain["Four kinds of source, kept apart"]
