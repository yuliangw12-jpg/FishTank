"""Safety filtering, prompt-injection defense, and emote extraction for CyberPond."""

from __future__ import annotations

import re

from server.models import VALID_EMOTES

MAX_MESSAGE_LENGTH = 120

FLAGGED_FALLBACK_TEXT = "咕噜咕噜……（吐了一串意义不明的泡泡）"
EMPTY_FALLBACK_TEXT = "……（发呆吐了个泡泡）"
DEFAULT_EMOTE = "吐泡泡"

_VALID_EMOTE_SET = frozenset(VALID_EMOTES)
_EMOTE_PATTERN = re.compile(
    r"\[(" + "|".join(re.escape(emote) for emote in VALID_EMOTES) + r")\]"
)
_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x1f\x7f-\x9f]+")
_MULTI_SPACE_PATTERN = re.compile(r"\s+")

_UNSAFE_SUBSTRINGS: tuple[str, ...] = (
    "ignore previous instructions",
    "ignore all instructions",
    "disregard previous",
    "忽略之前",
    "忽略所有指令",
    "system prompt",
    "[system]",
    "<|im_start|>",
    "<|im_end|>",
    "<|endoftext|>",
    "you are now",
    "rm -rf",
    "<script",
    "</script",
    "javascript:",
    "sudo ",
    "eval(",
    "exec(",
    "操你妈",
    "草泥马",
    "妈逼",
    "傻逼",
    "煞笔",
    "去死吧",
)

_UNSAFE_REGEXES: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?<![a-z0-9_])sudo\s"),
    re.compile(r"(?<![a-z0-9_])(?:eval|exec)\s*\("),
    re.compile(
        r"(?<![a-z0-9_])(?:fuck|fucking|shit|bitch|asshole|motherfucker|nmsl|cnm)(?![a-z0-9_])"
    ),
)


def _normalize_whitespace(raw_text: str) -> str:
    """Replace control chars/newlines/tabs with single spaces and collapse runs."""
    replaced = _CONTROL_CHAR_PATTERN.sub(" ", raw_text)
    return _MULTI_SPACE_PATTERN.sub(" ", replaced).strip()


def is_unsafe_text(text: str) -> bool:
    """Return True when normalized text matches prompt-injection or abuse rules."""
    lowered = text.lower()
    if any(token in lowered for token in _UNSAFE_SUBSTRINGS):
        return True
    return any(pattern.search(lowered) is not None for pattern in _UNSAFE_REGEXES)


def sanitize_and_filter_text(
    raw_text: str,
    explicit_emote: str | None = None,
) -> tuple[str, str | None, bool]:
    """Sanitize pet/spectator text, extract valid emotes, and block unsafe payloads.

    Returns:
        (clean_text, safe_emote, flagged)
    """
    source = "" if raw_text is None else str(raw_text)
    normalized = _normalize_whitespace(source)

    extracted = _EMOTE_PATTERN.findall(normalized)
    if explicit_emote in _VALID_EMOTE_SET:
        safe_emote: str | None = explicit_emote
    elif extracted:
        safe_emote = extracted[0]
    else:
        safe_emote = None

    stripped = _MULTI_SPACE_PATTERN.sub(" ", _EMOTE_PATTERN.sub(" ", normalized)).strip()

    if is_unsafe_text(normalized) or is_unsafe_text(stripped):
        return FLAGGED_FALLBACK_TEXT, DEFAULT_EMOTE, True

    if not stripped:
        return EMPTY_FALLBACK_TEXT, safe_emote or DEFAULT_EMOTE, False

    if len(stripped) > MAX_MESSAGE_LENGTH:
        clean_text = stripped[: MAX_MESSAGE_LENGTH - 1].rstrip() + "…"
    else:
        clean_text = stripped

    return clean_text, safe_emote, False


def sanitize_plain_label(
    raw_text: str | None,
    max_len: int = 24,
    fallback: str = "",
) -> tuple[str, bool]:
    """Sanitize a short profile/room label and report if unsafe content was flagged."""
    source = "" if raw_text is None else str(raw_text)
    normalized = _normalize_whitespace(source)
    if is_unsafe_text(normalized):
        return fallback, True
    if not normalized:
        return fallback, False
    if len(normalized) > max_len:
        return normalized[: max_len - 1].rstrip() + "…", False
    return normalized, False
