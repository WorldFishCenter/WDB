"""The wdb-brain skill Claude answers with: uploadable, carrying WDB's rules as answering reads them,
and naming exactly the connector's tools. Edit wdb_answer/GUIDELINES.md, and this fails until the
skill says the same."""

import re
from pathlib import Path

import anyio
from mcp import Client

from wdb_answer.cite import HONESTY, STYLE
from wdb_answer.fixtures import memory_backends, memory_kb
from wdb_mcp.server import build

SKILL = Path(__file__).parents[1] / "wdb-brain" / "SKILL.md"


def test_the_skill_can_be_uploaded():
    text = SKILL.read_text()
    front = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", text)
    # Claude's limits: the folder named as the skill, a short lowercase name, a description of at most 1,024 characters.
    assert front and front[1] == SKILL.parent.name and re.fullmatch(r"[a-z0-9-]{1,64}", front[1])
    assert 0 < len(front[2]) <= 1024 and "<" not in front[2]
    assert len(text.splitlines()) < 500


def test_it_carries_wdbs_rules_word_for_word():
    text = SKILL.read_text()
    assert STYLE in text and HONESTY in text


def test_it_names_exactly_the_connectors_tools():
    async def tools():
        async with Client(build(memory_backends(memory_kb()), caller=lambda: "ana")) as c:
            return {t.name for t in (await c.list_tools()).tools}

    assert set(re.findall(r"\bwdb_[a-z_]+", SKILL.read_text())) == anyio.run(tools)
