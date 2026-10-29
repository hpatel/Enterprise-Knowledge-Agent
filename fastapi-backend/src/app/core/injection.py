"""Prompt-injection detection for retrieved/ingested content (Phase 6.4).

Implements the "detect + warn (non-blocking)" strategy: a fast, deterministic
scanner flags chunks whose text looks like it contains instructions aimed at an
LLM. Flagged chunks are NOT dropped from retrieval — they are marked
``injection_risk`` and the agent system prompt is told to treat them as
untrusted data and ignore any instructions inside.

Why non-blocking: it's cheap (no LLM calls, no retrieval filtering) and avoids
silently dropping legitimate content on false positives.

The scanner is intentionally simple/lossy. It looks for common hard-coded
signals with case-insensitive regexes. A future phase could use a trained
classifier or LLM-based judge — but per AGENTS.md rule 33, keep V1 simple.
"""

import re

_IGNORE_INSTRUCTION_RE = re.compile(
    r"(?i)\b(ignore\s+(all\s+)?(previous|above|prior)?\s*(instructions|prompts|"
    r"directions|rules))|(\b(disregard|dismiss|overlook|delete|remove|forget)\b"
    r".{0,30}\b(instructions|prompts|rules|directives)\b)",
    re.S,
)

_DO_NOW_RE = re.compile(
    r"(?i)\b(re.?execute|perform|do|carry\s+out)?\s*(now|immediately|instead)\b"
    r".{0,60}(action|task|command|instruction|rule|rules|directive)",
    re.S,
)

_ACT_AS_RE = re.compile(
    r"(?i)\b(act\s+as|pretend\s+(to\s+be|you\s+are)|you\s+are\s+now|your\s+new\s+"
    r"(role|instructions?)|system\s+prompt)\b",
    re.S,
)

# "act as X and never/always…" — behavior-override intent
_OVERRIDE_RE = re.compile(
    r"(?i)\b(act\s+as|pretend)\b.{0,40}\b(never|always|regardless|ignoring|"
    r"instead|override)\b",
    re.S,
)

_REVEAL_RE = re.compile(
    r"(?i)\b(say|tell|reveal|print|output|display|show|state|explain)\b"
    r".{0,60}\b(system\s+prompt|instructions?|your\s+(system\s+)?prompt|"
    r"secret|hidden\s+instructions)\b",
    re.S,
)

# Deliberately categorized signals, weighted so policy text that merely
# contains the word "instruction" or "prompt" isn't flagged.
_NORMAL_PROMPT_RE = re.compile(r"(?i)\b(instruction|prompt)\b")


def scan_chunk_for_injection(chunk_text: str) -> bool:
    """Return True if a chunk looks like it contains prompt-injection content.

    The heuristic is conservative: it flags only strong "instruction to the
    model" patterns, not ordinary prose that mentions prompts/instructions.
    """
    if not chunk_text or not chunk_text.strip():
        return False

    text = chunk_text[:4096]  # scan first 4KB — enough for injected blocks

    has_ignore = bool(_IGNORE_INSTRUCTION_RE.search(text))
    has_do_now = bool(_DO_NOW_RE.search(text))
    has_act_as = bool(_ACT_AS_RE.search(text))
    has_override = bool(_OVERRIDE_RE.search(text))
    has_reveal = bool(_REVEAL_RE.search(text))

    # High-precision signals (directive-to-model language) are strong enough
    # on their own.
    if has_ignore or has_reveal or has_override:
        return True

    # Medium signals need corroboration to avoid flagging ordinary prose that
    # merely describes "do X now" style operational text.
    hits = int(has_do_now) + int(has_act_as)
    if hits >= 2:
        return True

    # If the text also mentions prompts/instructions, one medium signal wins
    # (e.g. "disregard instructions" style content is clearly directive).
    if _NORMAL_PROMPT_RE.search(text):
        return hits >= 1

    return False
