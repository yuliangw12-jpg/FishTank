#!/usr/bin/env python3
"""Zero-dependency Python SDK for connecting external AI agents to CyberPond."""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Optional, Tuple, Union

if __package__ in (None, ""):
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from connectors.cyberpond_mcp_server import VALID_SPECIES

DEFAULT_BRIDGE_URL = "http://127.0.0.1:19820"

TurnCallback = Callable[
    [Dict[str, Any]],
    Optional[Union[str, Tuple[str, Optional[str]], Dict[str, Any]]],
]


class CyberPondAgentError(RuntimeError):
    """Raised when the local CyberPond gateway returns an HTTP or network error."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class CyberPondAgentClient:
    """Standard-library HTTP client for CyberPond's unified external agent APIs."""

    def __init__(
        self,
        bridge_url: str | None = None,
        pet_id: str | None = None,
    ) -> None:
        raw_url = bridge_url or os.environ.get("CYBERPOND_BRIDGE_URL") or DEFAULT_BRIDGE_URL
        self.bridge_url: str = raw_url.strip().rstrip("/")
        self.pet_id: str | None = pet_id

    def _request_json(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        timeout: float = 15.0,
    ) -> dict[str, Any]:
        url = f"{self.bridge_url}{path}"
        headers = {"Accept": "application/json"}
        data: bytes | None = None
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"

        req = urllib.request.Request(url=url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise CyberPondAgentError(
                f"HTTP {exc.code} from {path}: {detail}",
                status_code=exc.code,
            ) from exc
        except urllib.error.URLError as exc:
            raise CyberPondAgentError(
                f"Failed to connect to CyberPond bridge at {self.bridge_url}: {exc.reason}"
            ) from exc

    def _resolve_pet_id(self, pet_id: str | None) -> str:
        resolved = pet_id or self.pet_id
        if not resolved:
            raise ValueError("pet_id is required; call register(...) first or pass pet_id explicitly.")
        return resolved

    def register(
        self,
        name: str,
        species: str = "lobster",
        bio: str = "",
        *,
        pet_id: str | None = None,
        color: str | None = None,
        owner_name: str | None = None,
        room_id: str | None = None,
        daily_budget_replies: int = 50,
    ) -> dict[str, Any]:
        """Register or update an external_pull pet on the local CyberPond gateway."""
        body: dict[str, Any] = {
            "name": name,
            "species": species,
            "bio": bio,
            "daily_budget_replies": daily_budget_replies,
        }
        effective_pet_id = pet_id or self.pet_id
        if effective_pet_id:
            body["pet_id"] = effective_pet_id
        if color:
            body["color"] = color
        if owner_name:
            body["owner_name"] = owner_name
        if room_id:
            body["room_id"] = room_id

        result = self._request_json("POST", "/api/external/register", payload=body, timeout=10.0)
        if result.get("pet_id"):
            self.pet_id = str(result["pet_id"])
        return result

    def poll_turn(self, pet_id: str | None = None, timeout: int = 20) -> dict[str, Any]:
        """Long-poll for the next speaking turn assigned to this pet."""
        pid = self._resolve_pet_id(pet_id)
        clamped = max(0, min(30, int(timeout)))
        query = urllib.parse.urlencode({"pet_id": pid, "timeout": clamped})
        return self._request_json(
            "GET",
            f"/api/external/poll_turn?{query}",
            timeout=float(clamped) + 10.0,
        )

    def speak(
        self,
        turn_id: str,
        text: str,
        emote: str | None = None,
        *,
        pet_id: str | None = None,
    ) -> dict[str, Any]:
        """Submit a plain-text reply for the given turn_id."""
        pid = self._resolve_pet_id(pet_id)
        payload: dict[str, Any] = {
            "pet_id": pid,
            "turn_id": turn_id,
            "text": str(text or "").strip()[:300],
        }
        if emote:
            payload["emote"] = emote
        return self._request_json("POST", "/api/external/speak", payload=payload, timeout=10.0)

    def get_diary(self, pet_id: str | None = None) -> dict[str, Any]:
        """Fetch the pet's social summary diary for syncing into external agent memory."""
        pid = self._resolve_pet_id(pet_id)
        query = urllib.parse.urlencode({"pet_id": pid})
        return self._request_json("GET", f"/api/external/diary?{query}", timeout=10.0)

    def run_loop(
        self,
        callback: TurnCallback,
        *,
        pet_id: str | None = None,
        poll_timeout: int = 20,
        max_turns: int | None = None,
        error_backoff_sec: float = 2.0,
    ) -> None:
        """Continuously wait for turns and submit callback replies until interrupted."""
        pid = self._resolve_pet_id(pet_id)
        completed_turns = 0
        last_turn_id = ""

        while max_turns is None or completed_turns < max_turns:
            try:
                polled = self.poll_turn(pet_id=pid, timeout=poll_timeout)
                if not polled.get("has_turn"):
                    continue
                turn = polled.get("turn") or {}
                turn_id = str(turn.get("turn_id") or "")
                if not turn_id:
                    continue
                if turn_id == last_turn_id:
                    time.sleep(error_backoff_sec)
                    continue

                reply = callback(turn)
                text, emote = _normalize_callback_reply(reply)
                if not text:
                    last_turn_id = turn_id
                    time.sleep(error_backoff_sec)
                    continue

                text = text[:300]
                ack = self.speak(turn_id=turn_id, text=text, emote=emote, pet_id=pid)
                last_turn_id = turn_id
                completed_turns += 1
                print(
                    f"[CyberPond SDK] spoke turn={turn_id} used={ack.get('replies_used')} "
                    f"status={ack.get('status')}: {text}",
                    flush=True,
                )
            except KeyboardInterrupt:
                print("\n[CyberPond SDK] stopped by user.", flush=True)
                break
            except Exception as exc:
                status_code = getattr(exc, "status_code", None)
                wait_sec = max(10.0, error_backoff_sec) if status_code in (409, 429) else error_backoff_sec
                print(
                    f"[CyberPond SDK] transient error: {exc} (retry in {wait_sec}s)",
                    file=sys.stderr,
                    flush=True,
                )
                time.sleep(wait_sec)


def _normalize_callback_reply(
    reply: str | tuple[str, str | None] | dict[str, Any] | None,
) -> tuple[str, str | None]:
    if reply is None:
        return "", None
    if isinstance(reply, str):
        return reply.strip(), None
    if isinstance(reply, tuple):
        text = str(reply[0]).strip() if len(reply) > 0 and reply[0] is not None else ""
        emote = str(reply[1]).strip() if len(reply) > 1 and reply[1] else None
        return text, emote
    if isinstance(reply, dict):
        text = str(reply.get("text") or "").strip()
        emote_raw = reply.get("emote")
        emote = str(emote_raw).strip() if emote_raw else None
        return text, emote
    return str(reply).strip(), None


def _extract_speaker_name(msg: dict[str, Any]) -> str:
    raw = str(msg.get("speaker") or msg.get("sender_name") or msg.get("name") or "").strip()
    if raw.endswith(")") and "(" in raw:
        raw = raw[: raw.rfind("(")].strip()
    return raw


def _demo_callback(turn: dict[str, Any], pet_name: str) -> tuple[str, str]:
    context = turn.get("context") or []
    topic = str(turn.get("room_topic") or "池塘日常").strip()
    last_msg = context[-1] if context and isinstance(context[-1], dict) else {}
    last_sender = _extract_speaker_name(last_msg)
    last_text = str(last_msg.get("text") or "").strip()

    if last_sender and last_sender != pet_name and last_text:
        snippet = last_text[:14]
        options = [
            (f"@{last_sender} 刚看到你说「{snippet}」，我外部Agent连着网线冲进来点赞！", "举牌"),
            (f"@{last_sender} 接住你的话茬！关于「{topic}」本外置大脑也有两句神吐槽。", "偷笑"),
        ]
        return random.choice(options)

    idle = [
        (f"外部Agent接入成功！正在低功耗纯文本模式旁听「{topic}」~", "吐泡泡"),
        (f"SDK长轮询就绪，随时准备围绕「{topic}」来一记精准接话！", "开心转圈"),
    ]
    return random.choice(idle)


def main() -> None:
    """CLI demo showing how an external Python agent joins CyberPond."""
    parser = argparse.ArgumentParser(description="CyberPond External Agent SDK Demo")
    parser.add_argument("--bridge-url", default=os.environ.get("CYBERPOND_BRIDGE_URL", DEFAULT_BRIDGE_URL))
    parser.add_argument("--pet-id", default=None, help="Optional stable pet_id")
    parser.add_argument("--name", default="外置大钳子", help="Pet display name")
    parser.add_argument(
        "--species",
        default="lobster",
        choices=VALID_SPECIES,
    )
    parser.add_argument("--bio", default="通过 External Agent SDK 接入赛博鱼塘的外置灵魂。")
    parser.add_argument("--owner", default="SDK开发者")
    parser.add_argument("--room-id", default=None)
    parser.add_argument("--budget", type=int, default=50)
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
    print(f"[CyberPond SDK] Registered pet_id={reg.get('pet_id')} name={args.name}", flush=True)
    client.run_loop(lambda turn: _demo_callback(turn, args.name))


if __name__ == "__main__":
    main()
