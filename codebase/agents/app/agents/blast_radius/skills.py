"""Skills on demand (ADR 005): `skills/<name>/SKILL.md` folders and the `load_skill` tool.

SKILL.md files are parsed and validated with ADK's own loader (`google.adk.skills.load_skill_from_dir`: frontmatter
`name` in kebab-case matching the folder, a `description`). ADK 2.16.1 also ships a `SkillToolset`; it is not used
because its contract differs from the one decided in factory/architecture.md: its tool takes `skill_name`, keeps state
under `_adk_activated_skill_<agent>`, returns no list of skills on an unknown name, and adds `list_skills`,
`load_skill_resource` and `run_skill_script` tools this agent doesn't need.

No `from __future__ import annotations` here on purpose: ADK builds the function declaration from the real annotations.
"""

import time
from functools import lru_cache
from pathlib import Path
from typing import Any

from google.adk.skills import Skill, load_skill_from_dir
from google.adk.tools import ToolContext

from app.core.logging import log_event

SKILLS_DIR = Path(__file__).parent / "skills"
SKILLS_LOADED_KEY = "skills_loaded"  # session state: names of the skills loaded in this session


@lru_cache
def available_skills() -> dict[str, Skill]:
    """Every skill folder under `skills/`, by name. Read once per process."""
    skills = [load_skill_from_dir(d) for d in sorted(SKILLS_DIR.iterdir()) if (d / "SKILL.md").is_file()]
    return {s.name: s for s in skills}


def skill_catalog() -> str:
    """One line per skill for the agent's instruction: `- name: description` (no curly braces, ADK templating)."""
    lines = [f"- {s.name}: {s.description}" for s in available_skills().values()]
    return "\n".join(lines).replace("{", "(").replace("}", ")")


async def load_skill(name: str, tool_context: ToolContext | None = None) -> dict[str, Any]:
    """Loads a skill's instructions: how to use a tool and explain its result.

    Call it before using a tool for the first time in a conversation, with a skill name from the list in your
    instructions. Follow the instructions it returns.

    Args:
        name: The skill's name, e.g. "trace-exposure".

    Returns:
        {"name", "instructions"}, or an error listing the available skills.
    """
    started = time.perf_counter()
    key = (name or "").strip()
    skill = available_skills().get(key)
    if skill is None:
        names = sorted(available_skills())
        log_event("tool_call", tool="load_skill", ok=False, code="unknown_skill", latency_ms=_ms(started))
        return {
            "error": {
                "code": "unknown_skill",
                "message": f"There is no skill named {key!r}.",
                "retryable": False,
                "available": names,
            },
            "hint": f"Call load_skill with one of: {', '.join(names)}.",
        }
    if tool_context is not None:
        loaded = list(tool_context.state.get(SKILLS_LOADED_KEY) or [])
        if key in loaded:  # its instructions are already in this conversation: don't send them again
            log_event("tool_call", tool="load_skill", ok=True, skill=key, cached=True, latency_ms=_ms(started))
            return {
                "name": skill.name,
                "already_loaded": True,
                "instructions": "Already loaded earlier in this conversation: follow those instructions.",
            }
        tool_context.state[SKILLS_LOADED_KEY] = [*loaded, key]  # assigned, so the state delta is recorded
    log_event("tool_call", tool="load_skill", ok=True, skill=key, latency_ms=_ms(started))
    return {"name": skill.name, "instructions": skill.instructions}


def _ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
