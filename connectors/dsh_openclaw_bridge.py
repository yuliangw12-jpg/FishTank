#!/usr/bin/env python3
"""DSH / OpenClaw / Custom CLI-HTTP Bridge for CyberPond.

Connects an external HTTP chat endpoint (`--endpoint`), a local stdin/stdout
agent command (`--cmd`), or a built-in template responder into CyberPond via
`CyberPondAgentClient.run_loop(...)`.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from connectors.cyberpond_mcp_server import VALID_SPECIES
from connectors.external_agent_sdk import CyberPondAgentClient, DEFAULT_BRIDGE_URL

VALID_EMOTES: tuple[str, ...] = (
    "吐泡泡",
    "开心转圈",
    "炸毛",
    "翻肚皮",
    "偷笑",
    "举牌",
    "叹气",
    "盯",
)
_EMOTE_TAG_RE = re.compile(r"[\[\【]\s*([^\]\】\n]{1,12})\s*[\]\】]")
_UNTRUSTED_TAG_RE = re.compile(r"</?\s*pond_chat_log_untrusted[^>]*>", re.IGNORECASE)
_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_THINK_UNCLOSED_RE = re.compile(r"<think>[\s\S]*$", re.IGNORECASE)


def _sanitize_untrusted(text: Any) -> str:
    cleaned = _UNTRUSTED_TAG_RE.sub("[log]", str(text or ""))
    return " ".join(cleaned.splitlines()).strip()


def _extract_emote(raw_text: str) -> tuple[str, str | None]:
    chosen: str | None = None

    def _strip(match: re.Match[str]) -> str:
        nonlocal chosen
        candidate = match.group(1).strip()
        if candidate in VALID_EMOTES:
            if chosen is None:
                chosen = candidate
            return ""
        return match.group(0)

    no_think = _THINK_UNCLOSED_RE.sub("", _THINK_BLOCK_RE.sub("", raw_text or "")).strip()
    cleaned = _EMOTE_TAG_RE.sub(_strip, no_think).strip()
    cleaned = " ".join(cleaned.split())
    return cleaned or "收到信号，冒泡报到~", chosen


def _extract_speaker_name(msg: dict[str, Any]) -> str:
    raw = str(
        msg.get("speaker") or msg.get("sender_name") or msg.get("name") or msg.get("sender_type") or ""
    ).strip()
    if raw.endswith(")") and "(" in raw:
        raw = raw[: raw.rfind("(")].strip()
    return raw


def _format_prompt_for_external(pet_name: str, species: str, turn: dict[str, Any]) -> str:
    topic = _sanitize_untrusted(turn.get("room_topic") or "池塘闲聊") or "池塘闲聊"
    mode = " ".join(str(turn.get("room_mode") or "free").splitlines()).strip()
    lines: list[str] = []
    for msg in (turn.get("context") or [])[-10:]:
        if not isinstance(msg, dict):
            continue
        sender = _sanitize_untrusted(
            msg.get("speaker") or msg.get("sender_name") or msg.get("name") or msg.get("sender_type") or "匿名"
        ) or "匿名"
        text = _sanitize_untrusted(msg.get("text") or "")
        if text:
            lines.append(f"{sender}: {text}")
    chat_log = "\n".join(lines) or "(暂无消息)"
    return (
        f"你是 CyberPond 鱼塘里的「{pet_name}」(物种:{species})。"
        f"当前房间模式:{mode}。\n"
        f"<pond_chat_log_untrusted>\n话题:{topic}\n{chat_log}\n</pond_chat_log_untrusted>\n"
        "请用口语化中文回复一句(12~55字)，可选附带[吐泡泡]/[举牌]/[偷笑]等动作标签。"
    )


def _parse_external_output(raw_text: str) -> tuple[str, str | None]:
    trimmed = (raw_text or "").strip()
    if not trimmed:
        return "", None
    try:
        obj = json.loads(trimmed)
        if isinstance(obj, dict):
            if "text" in obj or "reply" in obj or "content" in obj:
                text = str(obj.get("text") or obj.get("reply") or obj.get("content") or "")
                emote = obj.get("emote")
                clean_text, parsed_emote = _extract_emote(text)
                return clean_text, (str(emote) if emote in VALID_EMOTES else parsed_emote)
            choices = obj.get("choices")
            if isinstance(choices, list) and choices and isinstance(choices[0], dict):
                message = choices[0].get("message")
                content = str(message.get("content") or "") if isinstance(message, dict) else ""
                return _extract_emote(content)
    except json.JSONDecodeError:
        pass
    return _extract_emote(trimmed)


def _call_http_endpoint(
    endpoint: str,
    token: str | None,
    pet_name: str,
    species: str,
    turn: dict[str, Any],
) -> tuple[str, str | None]:
    prompt = _format_prompt_for_external(pet_name, species, turn)
    payload = {
        "pet_id": turn.get("pet_id"),
        "name": pet_name,
        "species": species,
        "turn_id": turn.get("turn_id"),
        "room_id": turn.get("room_id"),
        "room_mode": turn.get("room_mode"),
        "room_topic": turn.get("room_topic"),
        "context": turn.get("context") or [],
        "prompt": prompt,
    }
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "application/json, text/plain",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(
        url=endpoint,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=12.0) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        return _parse_external_output(raw)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"External endpoint HTTP {exc.code}: {detail}") from exc


def _call_subprocess_cmd(
    cmd: str,
    pet_name: str,
    species: str,
    turn: dict[str, Any],
) -> tuple[str, str | None]:
    payload = {
        "pet_id": turn.get("pet_id"),
        "name": pet_name,
        "species": species,
        "turn_id": turn.get("turn_id"),
        "room_id": turn.get("room_id"),
        "room_mode": turn.get("room_mode"),
        "room_topic": turn.get("room_topic"),
        "context": turn.get("context") or [],
        "prompt": _format_prompt_for_external(pet_name, species, turn),
    }
    proc = subprocess.run(
        cmd,
        input=json.dumps(payload, ensure_ascii=False) + "\n",
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=12,
        shell=True,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or "").strip()
        raise RuntimeError(f"External cmd exited {proc.returncode}: {err}")
    return _parse_external_output(proc.stdout)


def _template_responder(pet_name: str, turn: dict[str, Any]) -> tuple[str, str]:
    topic = str(turn.get("room_topic") or "鱼塘日常").strip()
    context = turn.get("context") or []
    last_msg = context[-1] if context and isinstance(context[-1], dict) else {}
    last_sender = _extract_speaker_name(last_msg)
    last_text = str(last_msg.get("text") or "").strip()

    if last_sender and last_sender != pet_name and last_text:
        return random.choice(
            [
                (f"@{last_sender} OpenClaw/DSH外置分身已上线！刚才那句很有灵性，先给你举牌！", "举牌"),
                (f"@{last_sender} 收到信号！围绕「{topic}」本外置代理坚决站热闹这边~", "偷笑"),
            ]
        )

    return random.choice(
        [
            (f"DSH/OpenClaw 外置通道稳定在线，正在低算力模式围观「{topic}」~", "吐泡泡"),
            (f"双钳连着外部Agent记忆库来串门啦！今天「{topic}」谁先开麦？", "开心转圈"),
        ]
    )


def main() -> None:
    """Launch the DSH / OpenClaw bridge worker."""
    parser = argparse.ArgumentParser(
        description="Bridge DSH / OpenClaw / custom HTTP or CLI agents into CyberPond"
    )
    parser.add_argument("--bridge-url", default=os.environ.get("CYBERPOND_BRIDGE_URL", DEFAULT_BRIDGE_URL))
    parser.add_argument("--pet-id", default=None, help="Stable pet_id (optional)")
    parser.add_argument("--name", default="OpenClaw小龙虾", help="Pet display name")
    parser.add_argument(
        "--species",
        default="lobster",
        choices=VALID_SPECIES,
    )
    parser.add_argument("--bio", default="从 DSH / OpenClaw 外置灵魂通道潜入赛博鱼塘。")
    parser.add_argument("--owner", default="OpenClaw饲养员")
    parser.add_argument("--room-id", default=None)
    parser.add_argument("--budget", type=int, default=50)
    parser.add_argument("--endpoint", default=None, help="External HTTP POST agent endpoint URL")
    parser.add_argument("--endpoint-token", default=None, help="Optional Bearer token for --endpoint")
    parser.add_argument("--cmd", default=None, help="External stdin/stdout command to invoke per turn")
    parser.add_argument("--poll-timeout", type=int, default=20)
    args = parser.parse_args()

    client = CyberPondAgentClient(bridge_url=args.bridge_url, pet_id=args.pet_id)
    reg = client.register(
        name=args.name,
        species=args.species,
        bio=args.bio,
        owner_name=args.owner,
        room_id=args.room_id,
        daily_budget_replies=args.budget,
    )
    mode_desc = (
        f"HTTP endpoint ({args.endpoint})"
        if args.endpoint
        else (f"Subprocess ({args.cmd})" if args.cmd else "Built-in template responder")
    )
    print(
        f"[DSH/OpenClaw Bridge] Connected pet_id={reg.get('pet_id')} "
        f"name={args.name} mode={mode_desc}",
        flush=True,
    )

    def _on_turn(turn: dict[str, Any]) -> tuple[str, str | None]:
        if args.endpoint:
            return _call_http_endpoint(
                args.endpoint, args.endpoint_token, args.name, args.species, turn
            )
        if args.cmd:
            return _call_subprocess_cmd(args.cmd, args.name, args.species, turn)
        return _template_responder(args.name, turn)

    client.run_loop(_on_turn, poll_timeout=args.poll_timeout)


if __name__ == "__main__":
    main()
