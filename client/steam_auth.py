"""Local Steam client account detection and Valve KeyValues VDF parser."""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Any

logger = logging.getLogger("cyberpond.steam_auth")

_STEAM_ID64_RE = re.compile(r"^7656119\d{10}$")


def _tokenize_vdf(text: str) -> list[tuple[str, str]]:
    """Tokenize Valve KeyValues VDF text into (kind, value) pairs."""
    tokens: list[tuple[str, str]] = []
    n = len(text)
    i = 1 if text.startswith("\ufeff") else 0

    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            nl = text.find("\n", i + 2)
            if nl == -1:
                break
            i = nl + 1
            continue
        if ch == "{":
            tokens.append(("LBRACE", "{"))
            i += 1
            continue
        if ch == "}":
            tokens.append(("RBRACE", "}"))
            i += 1
            continue
        if ch == '"':
            i += 1
            buf: list[str] = []
            while i < n:
                c = text[i]
                if c == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    if nxt == "n":
                        buf.append("\n")
                    elif nxt == "t":
                        buf.append("\t")
                    elif nxt == "r":
                        buf.append("\r")
                    else:
                        buf.append(nxt)
                    i += 2
                    continue
                if c == '"':
                    i += 1
                    break
                buf.append(c)
                i += 1
            tokens.append(("ATOM", "".join(buf)))
            continue

        start = i
        while i < n and not text[i].isspace() and text[i] not in '{}"':
            if text[i] == "/" and i + 1 < n and text[i + 1] == "/":
                break
            i += 1
        if i > start:
            tokens.append(("ATOM", text[start:i]))
    return tokens


def _is_vdf_conditional_token(token: tuple[str, str]) -> bool:
    kind, val = token
    return (
        kind == "ATOM"
        and len(val) >= 3
        and val.startswith("[")
        and val.endswith("]")
        and "$" in val
    )


def _parse_vdf_block(
    tokens: list[tuple[str, str]],
    pos: int,
    *,
    in_braces: bool = False,
    depth: int = 0,
    max_depth: int = 32,
) -> tuple[dict[str, Any], int]:
    """Recursively parse VDF tokens into nested Python dictionaries."""
    n = len(tokens)
    if depth > max_depth:
        nesting = 1 if in_braces else 0
        while pos < n:
            kind, _ = tokens[pos]
            pos += 1
            if kind == "LBRACE":
                nesting += 1
            elif kind == "RBRACE":
                if nesting > 0:
                    nesting -= 1
                    if nesting == 0 and in_braces:
                        return {}, pos
        return {}, pos

    obj: dict[str, Any] = {}

    while pos < n:
        kind, val = tokens[pos]
        if kind == "RBRACE":
            if in_braces:
                return obj, pos + 1
            pos += 1
            continue
        if kind == "LBRACE":
            _, pos = _parse_vdf_block(
                tokens,
                pos + 1,
                in_braces=True,
                depth=depth + 1,
                max_depth=max_depth,
            )
            continue

        key = val
        pos += 1
        if pos >= n:
            break

        next_kind, next_val = tokens[pos]
        if (
            next_kind == "ATOM"
            and next_val.startswith("[")
            and next_val.endswith("]")
            and pos + 1 < n
            and tokens[pos + 1][0] == "LBRACE"
        ):
            pos += 1
            next_kind, next_val = tokens[pos]

        if next_kind == "LBRACE":
            child, pos = _parse_vdf_block(
                tokens,
                pos + 1,
                in_braces=True,
                depth=depth + 1,
                max_depth=max_depth,
            )
            obj[key] = child
        elif next_kind == "ATOM":
            obj[key] = next_val
            pos += 1
            while pos < n and _is_vdf_conditional_token(tokens[pos]):
                pos += 1
        elif next_kind == "RBRACE":
            if in_braces:
                return obj, pos + 1
            pos += 1

    return obj, pos


def _collect_steam_entries(
    node: dict[str, Any],
    out: dict[str, dict[str, Any]],
    *,
    depth: int = 0,
    max_depth: int = 32,
) -> None:
    """Recursively extract SteamID64 user dicts from a parsed VDF tree."""
    if depth > max_depth:
        return
    for key, value in node.items():
        if not isinstance(value, dict):
            continue
        if _STEAM_ID64_RE.match(key):
            lowered = {
                str(k).lower(): v for k, v in value.items() if not isinstance(v, dict)
            }
            most_recent_raw = str(lowered.get("mostrecent") or "").strip().lower()
            most_recent = most_recent_raw in {"1", "true", "yes"}
            ts_raw = str(lowered.get("timestamp") or "0").strip()
            try:
                timestamp = int(ts_raw)
            except ValueError:
                timestamp = 0

            entry = {
                "steam_id": key,
                "account_name": str(lowered.get("accountname") or ""),
                "persona_name": str(lowered.get("personaname") or ""),
                "most_recent": most_recent,
                "timestamp": timestamp,
            }
            existing = out.get(key)
            if existing is None or (entry["most_recent"], entry["timestamp"]) > (
                existing["most_recent"],
                existing["timestamp"],
            ):
                out[key] = entry
        else:
            _collect_steam_entries(value, out, depth=depth + 1, max_depth=max_depth)


def parse_loginusers_vdf(vdf_text: str) -> list[dict[str, Any]]:
    """Parse Valve KeyValues loginusers.vdf content and return sorted Steam accounts."""
    if not isinstance(vdf_text, str) or not vdf_text.strip():
        return []
    tokens = _tokenize_vdf(vdf_text)
    if not tokens:
        return []
    parsed, _ = _parse_vdf_block(tokens, 0)
    entries: dict[str, dict[str, Any]] = {}
    _collect_steam_entries(parsed, entries)
    users = list(entries.values())
    users.sort(
        key=lambda item: (bool(item["most_recent"]), int(item["timestamp"])),
        reverse=True,
    )
    return users


def _windows_registry_steam_paths() -> list[Path]:
    if os.name != "nt":
        return []
    paths: list[Path] = []
    try:
        import winreg  # type: ignore[import-not-found]

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            for value_name in ("SteamPath", "SteamExe"):
                try:
                    raw_val, _ = winreg.QueryValueEx(key, value_name)
                except OSError:
                    continue
                if isinstance(raw_val, str) and raw_val.strip():
                    base = Path(raw_val.strip())
                    if value_name == "SteamExe":
                        base = base.parent
                    paths.append(base / "config" / "loginusers.vdf")
    except Exception as exc:
        logger.debug("Unable to read Windows Steam registry path: %s", exc)
    return paths


def _default_loginusers_paths() -> list[Path]:
    paths: list[Path] = []
    paths.extend(_windows_registry_steam_paths())
    paths.extend(
        [
            Path("~/Library/Application Support/Steam/config/loginusers.vdf").expanduser(),
            Path("C:/Program Files (x86)/Steam/config/loginusers.vdf"),
            Path("C:/Program Files/Steam/config/loginusers.vdf"),
            Path("~/.steam/steam/config/loginusers.vdf").expanduser(),
            Path("~/.local/share/Steam/config/loginusers.vdf").expanduser(),
        ]
    )
    return paths


def detect_local_steam_users(extra_paths: list[Path] | None = None) -> list[dict[str, Any]]:
    """Detect Steam accounts from local loginusers.vdf files across macOS/Windows/Linux."""
    candidate_paths: list[Path] = []
    if extra_paths:
        for p in extra_paths:
            candidate_paths.append(Path(p).expanduser())
    candidate_paths.extend(_default_loginusers_paths())

    deduped_paths: list[Path] = []
    seen_paths: set[str] = set()
    for path in candidate_paths:
        key = str(path)
        if key not in seen_paths:
            seen_paths.add(key)
            deduped_paths.append(path)

    merged: dict[str, dict[str, Any]] = {}
    for path in deduped_paths:
        try:
            if not path.is_file():
                continue
            raw_text = path.read_text(encoding="utf-8", errors="replace")
            parsed_entries = parse_loginusers_vdf(raw_text)
        except Exception as exc:
            logger.debug("Skipping unreadable or invalid Steam VDF path %s: %s", path, exc)
            continue

        for entry in parsed_entries:
            sid = entry["steam_id"]
            existing = merged.get(sid)
            if existing is None or (entry["most_recent"], entry["timestamp"]) > (
                existing["most_recent"],
                existing["timestamp"],
            ):
                merged[sid] = entry

    users = list(merged.values())
    users.sort(
        key=lambda item: (bool(item["most_recent"]), int(item["timestamp"])),
        reverse=True,
    )
    return users
