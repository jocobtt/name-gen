"""Fingerprint of everything that shapes a suggestion, so logged data can be tied to what produced it.

The ranker constant is bumped by hand; the rest are derived (prompt text hashed, model names read
from the environment, data file hashed), so changing a prompt or swapping the LLM changes the
config id without anyone remembering to bump anything.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from functools import lru_cache
from pathlib import Path

from preferences import RANKER_VERSION


def _short_hash(*parts: str) -> str:
    return hashlib.sha1("\x00".join(parts).encode()).hexdigest()[:10]


def _prompt_texts() -> list[str]:
    import agents
    import refine

    texts = [getattr(agents, n) for n in ("_BASIC_SYSTEM_PROMPT", "_RESEARCH_SYSTEM_PROMPT",
                                         "_EXTRACTION_SYSTEM_PROMPT", "_SYNTHESIS_SYSTEM_PROMPT")]
    texts.append(refine._SYSTEM_PROMPT)
    # The heritage agent's prompt is inline; read it back from the agent rather than duplicating it
    texts.extend(str(p) for p in getattr(agents.heritage_agent, "_system_prompts", ()))
    return texts


def _file_hash(path: Path) -> str:
    return _short_hash(path.read_text()) if path.exists() else "absent"


def _app_version() -> str:
    if os.getenv("GIT_SHA"):
        return os.environ["GIT_SHA"][:10]
    try:
        out = subprocess.run(["git", "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True,
                             cwd=Path(__file__).parent, timeout=2)
        return out.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


@lru_cache(maxsize=1)
def current_config() -> tuple[str, dict]:
    """(config_id, details). Computed once per process."""
    from name_dataset import PRE1970_PATH

    details = {
        "ranker": RANKER_VERSION,
        "prompts": _short_hash(*_prompt_texts()),
        "llm_model": os.getenv("LLM_MODEL", "gemma4:latest"),
        "embedding_model": "all-MiniLM-L6-v2",
        "history_data": _file_hash(PRE1970_PATH),
        "app": _app_version(),
    }
    return _short_hash(json.dumps(details, sort_keys=True)), details
