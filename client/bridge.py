"""CyberPond local unified gateway, budget guardrail, and Web UI host."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import mimetypes
import os
import re
import secrets
import sys
import time

mimetypes.add_type("image/webp", ".webp")
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote, urlparse, urlunparse
from uuid import uuid4

import httpx
import uvicorn
import websockets
from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from client.auto_agent_discovery import (
    DiscoveredLocalAgent,
    enable_openclaw_http_endpoint,
    generate_local_agent_reply,
    install_dsh_fishtank_plugin,
    install_mcp_host_config,
    scan_local_agents,
)
from client.builtin_demo_brain import (
    SPECIES_INFO,
    VALID_EMOTES,
    VISION_EQUIVALENT_TOKENS_PER_TURN,
    generate_demo_reply,
)
from client.llm_runner import (
    generate_openai_compat_reply,
    list_ollama_models,
    test_openai_compat_connection,
)
from client.pet_memory import PetMemoryStore
from client.steam_auth import detect_local_steam_users

logger = logging.getLogger("cyberpond.bridge")

DEFAULT_SERVER_WS_URL = "ws://127.0.0.1:8765/ws/pond"
DEFAULT_BRIDGE_HOST = "127.0.0.1"
DEFAULT_BRIDGE_PORT = 19820
DEFAULT_ROOM_ID = "pond-plaza"
MAX_CACHED_MESSAGES = 200


_HEX_COLOR_6_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_HEX_COLOR_3_RE = re.compile(r"^#[0-9a-fA-F]{3}$")
_ALLOWED_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "testserver"}
_ALLOWED_ORIGIN_HOSTS = {"127.0.0.1", "localhost", "::1"}
_MANUAL_JSON_PATHS = {"/api/dm/send", "/api/friends/request", "/api/friends/respond"}
OPENID_STATE_TTL_SEC = 600.0
EXTERNAL_TURN_TTL_SEC = 15.0


def _default_home_dir(home_dir: str | None = None) -> Path:
    raw = home_dir or os.environ.get("CYBERPOND_HOME") or "~/.cyberpond"
    return Path(raw).expanduser().resolve()


def _chmod_private(path: Path) -> None:
    if os.name != "nt":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def _project_resource_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS")).resolve()
    return Path(__file__).resolve().parent.parent


def _client_resource_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS")).resolve() / "client"
    return Path(__file__).resolve().parent


def _read_bundled_cloud_endpoint() -> str:
    cfg_file = _client_resource_dir() / "cloud_endpoint.json"
    if not cfg_file.is_file():
        return ""
    try:
        data = json.loads(cfg_file.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            val = str(data.get("server_ws_url") or "").strip()
            if val.startswith(("ws://", "wss://")):
                return val
    except Exception as exc:
        logger.debug("Failed reading bundled cloud_endpoint.json: %s", exc)
    return ""


def _url_scheme_netloc(raw_url: str) -> tuple[str, str]:
    cleaned = (raw_url or "").strip()
    if not cleaned:
        return ("", "")
    parsed = urlparse(cleaned)
    return (parsed.scheme.lower(), parsed.netloc.lower())


def _is_allowed_local_host(raw_host: str | None, bridge_port: int) -> bool:
    cleaned = (raw_host or "").strip().lower()
    if not cleaned or any(ch in cleaned for ch in (" ", "\t", "\r", "\n", "/", "\\", "@")):
        return False

    hostname: str
    port: int | None = None

    if cleaned.startswith("["):
        end_idx = cleaned.find("]")
        if end_idx == -1:
            return False
        hostname = cleaned[1:end_idx]
        rest = cleaned[end_idx + 1 :]
        if rest:
            if not rest.startswith(":"):
                return False
            port_str = rest[1:]
            if not port_str.isdigit():
                return False
            port = int(port_str)
    elif cleaned == "::1":
        hostname = "::1"
    elif ":" in cleaned:
        hostname, _, port_str = cleaned.rpartition(":")
        if ":" in hostname or not port_str.isdigit():
            return False
        port = int(port_str)
    else:
        hostname = cleaned

    if hostname not in _ALLOWED_LOCAL_HOSTS:
        return False
    if port is not None and port != bridge_port:
        return False
    return True


def _is_allowed_local_origin(origin: str, bridge_port: int) -> bool:
    cleaned = (origin or "").strip()
    if not cleaned:
        return False
    try:
        parsed = urlparse(cleaned)
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"}:
        return False
    if parsed.username or parsed.password:
        return False
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        return False
    hostname = (parsed.hostname or "").lower()
    if hostname not in _ALLOWED_ORIGIN_HOSTS:
        return False
    try:
        port = parsed.port
    except ValueError:
        return False
    if port is not None and port != bridge_port:
        return False
    return True


def _sanitize_hex_color(color: str | None, species: str) -> str:
    default_color = SPECIES_INFO.get(species, SPECIES_INFO["fat_fish"])["default_color"]
    cleaned = (color or "").strip()
    if _HEX_COLOR_6_RE.match(cleaned):
        return cleaned.upper()
    if _HEX_COLOR_3_RE.match(cleaned):
        r, g, b = cleaned[1], cleaned[2], cleaned[3]
        return f"#{r}{r}{g}{g}{b}{b}".upper()
    return default_color


def _normalize_species(species: str) -> str:
    if species not in SPECIES_INFO:
        raise ValueError(f"Unsupported species: {species!r}")
    return species


def _mask_api_key(secret: str) -> str:
    cleaned = (secret or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) <= 4:
        return "***"
    return f"***{cleaned[-4:]}"


def _build_report_http_url(server_ws_url: str) -> str:
    parsed = urlparse(server_ws_url.strip())
    scheme = "https" if parsed.scheme == "wss" else "http"
    path = parsed.path or ""
    if "/ws" in path:
        prefix = path.split("/ws", 1)[0].rstrip("/")
    else:
        prefix = path.rstrip("/")
    report_path = f"{prefix}/api/server/report"
    return urlunparse((scheme, parsed.netloc, report_path, "", "", ""))


class LocalPetConfig(BaseModel):
    """Persisted local configuration and social stats for a CyberPond pet."""

    pet_id: str
    name: str
    species: str = "fat_fish"
    color: str = ""
    bio: str = ""
    owner_name: str = "赛博饲养员"
    room_id: str = DEFAULT_ROOM_ID
    status: Literal["active", "sleeping", "paused"] = "active"
    brain_type: Literal["demo", "openai_compat", "external_pull", "webhook", "local_agent"] = "demo"
    api_base: str = ""
    api_key: str = ""
    model: str = ""
    webhook_url: str = ""
    daily_budget_replies: int = Field(default=50, ge=1, le=10000)
    replies_used: int = Field(default=0, ge=0)
    tokens_used: int = Field(default=0, ge=0)
    tokens_saved_vs_vision: int = Field(default=0, ge=0)
    mentions_received: int = Field(default=0, ge=0)
    peer_interactions: dict[str, int] = Field(default_factory=dict)
    highlight_quotes: list[str] = Field(default_factory=list)
    auto_discovered: bool = False
    agent_source: str = ""
    agent_transport: str = ""
    agent_cli_cmd: list[str] = Field(default_factory=list)
    workspace_dir: str = ""
    soul_excerpt: str = ""
    memory_sync_enabled: bool = True
    user_paused: bool = False
    custom_override: bool = False

    @field_validator("species")
    @classmethod
    def _validate_species(cls, value: str) -> str:
        return _normalize_species(value)

    def ensure_defaults(self) -> None:
        self.color = _sanitize_hex_color(self.color, self.species)


class PetUpsertRequest(BaseModel):
    """Request payload for creating or updating a local pet."""

    pet_id: str | None = None
    name: str = Field(..., min_length=1, max_length=32)
    species: str = "fat_fish"
    color: str | None = None
    bio: str = Field(default="", max_length=200)
    owner_name: str | None = Field(default=None, max_length=32)
    room_id: str | None = Field(default=None, max_length=64)
    status: Literal["active", "sleeping", "paused"] | None = None
    brain_type: Literal["demo", "openai_compat", "external_pull", "webhook", "local_agent"] | None = None
    api_base: str = ""
    api_key: str | None = None
    clear_api_key: bool = False
    model: str = ""
    webhook_url: str = ""
    daily_budget_replies: int = Field(default=50, ge=1, le=10000)
    workspace_dir: str = ""
    memory_sync_enabled: bool = True


class ServerUrlRequest(BaseModel):
    server_ws_url: str = Field(..., min_length=5)


class JoinRoomRequest(BaseModel):
    room_id: str = Field(..., min_length=1, max_length=64)


class CreateRoomRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    mode: Literal["free", "debate", "blind_date", "izakaya"] = "free"
    topic: str = Field(default="", max_length=200)
    cooldown_sec: float = Field(default=5.5, ge=0.3, le=60.0)
    is_private: bool = False
    room_id: str | None = None


class PondInteractRequest(BaseModel):
    room_id: str | None = None
    action: str = Field(..., min_length=1, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)


class ReportProxyRequest(BaseModel):
    room_id: str | None = None
    message_id: str = Field(..., min_length=1, max_length=64)
    pet_id: str | None = None
    reason: str = Field(..., min_length=1, max_length=500)
    reporter: str | None = None


class FeedbackProxyRequest(BaseModel):
    """Request payload for forwarding user feedback to the cloud relay."""

    category: Literal["bug", "feature", "ui", "other"] = "feature"
    nickname: str = Field(default="", max_length=40)
    contact: str = Field(default="", max_length=120)
    content: str = Field(..., min_length=2, max_length=1500)


class RefillRequest(BaseModel):
    daily_budget_replies: int | None = Field(default=None, ge=1, le=10000)


class LlmTestRequest(BaseModel):
    api_base: str = ""
    api_key: str = ""
    model: str = ""
    pet_id: str | None = None


class ExternalRegisterRequest(BaseModel):
    pet_id: str | None = None
    name: str = Field(..., min_length=1, max_length=32)
    species: str = "lobster"
    color: str | None = None
    bio: str = Field(default="", max_length=200)
    owner_name: str | None = Field(default=None, max_length=32)
    room_id: str | None = Field(default=None, max_length=64)
    daily_budget_replies: int = Field(default=50, ge=1, le=10000)


class ExternalSpeakRequest(BaseModel):
    pet_id: str = Field(..., min_length=1, max_length=64)
    turn_id: str = Field(..., min_length=1, max_length=128)
    text: str = Field(..., min_length=1, max_length=300)
    emote: str | None = None


class AuthBindRequest(BaseModel):
    """Request payload for binding a local Steam account via cloud relay."""

    steam_id: str = Field(..., min_length=1, max_length=32)
    persona_name: str | None = Field(default=None, max_length=64)
    avatar_char_id: str | None = Field(default=None, max_length=64)
    steam_ticket: str | None = None


class MyTankUpsertRequest(BaseModel):
    """Request payload for creating or updating the user's personal tank."""

    name: str = Field(..., min_length=1, max_length=64)
    mode: Literal["free", "debate", "blind_date", "izakaya"] = "free"
    topic: str = Field(default="", max_length=200)
    access_mode: str | None = Field(default=None, max_length=32)
    move_my_pets: bool = False


class MyTankInviteRequest(BaseModel):
    """Request payload for inviting a Steam friend into the personal tank."""

    friend_steam_id: str = Field(..., min_length=1, max_length=32)
    note: str = Field(default="", max_length=200)


class VisitTankRequest(BaseModel):
    """Request payload for visiting a friend's or target tank room."""

    room_id: str | None = Field(default=None, max_length=64)
    bring_pets: bool = True


class AutoConfigRequest(BaseModel):
    """Request payload for toggling background auto-discovery connection."""

    auto_connect_enabled: bool = True


class ConnectDiscoveredAgentRequest(BaseModel):
    """Request payload for manually connecting a discovered local agent."""

    source_id: str = Field(..., min_length=1, max_length=64)
    room_id: str | None = Field(default=None, max_length=64)
    daily_budget_replies: int | None = Field(default=None, ge=1, le=10000)


class InstallIntegrationRequest(BaseModel):
    """Request payload for 1-click plugin or MCP host installation."""

    target: Literal["dsh_plugin", "claude_desktop", "cursor", "openclaw_http"]


class PondBridgeRuntime:
    """In-memory and disk-persisted runtime managing cloud relay, UI WS, and pet brains."""

    def __init__(
        self,
        server_ws_url: str | None = None,
        home_dir: str | None = None,
        bridge_port: int = DEFAULT_BRIDGE_PORT,
        *,
        auto_radar_enabled: bool | None = None,
        radar_interval_sec: float = 10.0,
        scan_home_dir: str | None = None,
        custom_agent_probes: list[dict[str, Any]] | None = None,
    ) -> None:
        self.home_dir = _default_home_dir(home_dir)
        self.home_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.home_dir / "local_pets.json"
        self.session_path = self.home_dir / "steam_session.json"
        self.bridge_port = bridge_port

        if auto_radar_enabled is None:
            self.auto_radar_enabled = (
                home_dir is None and os.environ.get("CYBERPOND_AUTO_RADAR", "1") != "0"
            )
        else:
            self.auto_radar_enabled = bool(auto_radar_enabled)
        self.radar_interval_sec = max(0.25, float(radar_interval_sec))
        self.scan_home_path: Path | None = (
            Path(scan_home_dir).expanduser() if scan_home_dir else None
        )
        self.custom_agent_probes = custom_agent_probes
        self.auto_connect_enabled = True
        self.dismissed_auto_sources: set[str] = set()
        self.discovered_agents: list[DiscoveredLocalAgent] = []
        self.memory_store = PetMemoryStore(self.home_dir)

        self.server_ws_url = DEFAULT_SERVER_WS_URL
        self.client_id = f"client-{uuid4().hex[:10]}"
        self.spectator_name = "赛博饲养员"
        self.current_room_id = DEFAULT_ROOM_ID
        self.local_pets: dict[str, LocalPetConfig] = {}

        self.session_token: str = ""
        self.current_user: dict[str, Any] | None = None
        self.my_tank: dict[str, Any] | None = None
        self.unread_dm_count: int = 0
        self.pending_friend_requests: int = 0

        self._load_config(explicit_server_ws_url=server_ws_url)
        self._load_session()

        self.cloud_connected = False
        self.cloud_error: str | None = None
        self.rooms: list[dict[str, Any]] = []
        self.current_room: dict[str, Any] | None = None
        self.room_meta: dict[str, Any] | None = None
        self.room_pets: list[dict[str, Any]] = []
        self.messages: list[dict[str, Any]] = []

        self._cloud_ws: Any | None = None
        self._ui_clients: set[WebSocket] = set()
        self._reconnect_event = asyncio.Event()
        self._welcome_event = asyncio.Event()
        self._stop_event = asyncio.Event()
        self._cloud_task: asyncio.Task[None] | None = None
        self._radar_task: asyncio.Task[None] | None = None
        self._radar_lock = asyncio.Lock()
        self._memory_io_lock = asyncio.Lock()
        self._turn_tasks: set[asyncio.Task[None]] = set()
        self._rebind_in_progress = False
        self._pending_openid_states: dict[str, float] = {}

        self._pending_external_turns: dict[str, dict[str, Any]] = {}
        self._external_turn_events: dict[str, asyncio.Event] = {}
        self._last_external_poll_at: dict[str, float] = {}

    def _load_config(self, explicit_server_ws_url: str | None = None) -> None:
        env_ws = (
            os.environ.get("CYBERPOND_SERVER_WS_URL")
            or os.environ.get("CYBERPOND_SERVER_URL")
            or ""
        ).strip()

        raw_data: Any = None
        if self.config_path.exists():
            try:
                raw_data = json.loads(self.config_path.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.warning("Failed reading %s: %s", self.config_path, exc)

        persisted_ws = ""
        raw_pets: list[dict[str, Any]] = []
        if isinstance(raw_data, dict):
            persisted_ws = str(raw_data.get("server_ws_url") or "").strip()
            if raw_data.get("client_id"):
                self.client_id = str(raw_data["client_id"])
            if raw_data.get("spectator_name"):
                self.spectator_name = str(raw_data["spectator_name"])
            if raw_data.get("current_room_id"):
                self.current_room_id = str(raw_data["current_room_id"])
            if "auto_connect_enabled" in raw_data:
                self.auto_connect_enabled = bool(raw_data["auto_connect_enabled"])
            if isinstance(raw_data.get("dismissed_auto_sources"), list):
                self.dismissed_auto_sources = {
                    str(item).strip()
                    for item in raw_data["dismissed_auto_sources"]
                    if str(item).strip()
                }
            raw_pets = [p for p in (raw_data.get("pets") or []) if isinstance(p, dict)]
        elif isinstance(raw_data, list):
            raw_pets = [p for p in raw_data if isinstance(p, dict)]

        bundled_ws = _read_bundled_cloud_endpoint()
        if explicit_server_ws_url is not None and explicit_server_ws_url.strip():
            self.server_ws_url = explicit_server_ws_url.strip()
        elif persisted_ws:
            self.server_ws_url = persisted_ws
        elif env_ws:
            self.server_ws_url = env_ws
        elif bundled_ws:
            self.server_ws_url = bundled_ws
        else:
            self.server_ws_url = DEFAULT_SERVER_WS_URL

        for item in raw_pets:
            try:
                pet = LocalPetConfig(**item)
                pet.ensure_defaults()
                self.local_pets[pet.pet_id] = pet
                if pet.workspace_dir or pet.soul_excerpt:
                    self.memory_store.bind_agent_context(
                        pet.pet_id,
                        pet_name=pet.name,
                        workspace_dir=pet.workspace_dir,
                        soul_excerpt=pet.soul_excerpt,
                    )
            except Exception as exc:
                logger.warning("Skipping invalid persisted pet entry: %s", exc)

        self._save_config()

    def _save_config(self) -> None:
        self.home_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "server_ws_url": self.server_ws_url,
            "client_id": self.client_id,
            "spectator_name": self.spectator_name,
            "current_room_id": self.current_room_id,
            "auto_connect_enabled": self.auto_connect_enabled,
            "dismissed_auto_sources": sorted(self.dismissed_auto_sources),
            "pets": [p.model_dump() for p in self.local_pets.values()],
        }
        tmp_path = self.config_path.with_suffix(".json.tmp")
        tmp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        _chmod_private(tmp_path)
        tmp_path.replace(self.config_path)
        _chmod_private(self.config_path)

    def _server_http_base(self) -> str:
        """Convert self.server_ws_url (ws:// or wss://) to the cloud HTTP base URL."""
        parsed = urlparse(self.server_ws_url.strip())
        scheme = "https" if parsed.scheme in {"wss", "https"} else "http"
        path = parsed.path or ""
        if "/ws" in path:
            prefix = path.split("/ws", 1)[0].rstrip("/")
        else:
            prefix = path.rstrip("/")
        return urlunparse((scheme, parsed.netloc, prefix, "", "", "")).rstrip("/")

    def _load_session(self) -> None:
        if not self.session_path.exists():
            return
        try:
            raw = json.loads(self.session_path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Failed reading %s: %s", self.session_path, exc)
            return
        if not isinstance(raw, dict):
            return
        token = str(raw.get("session_token") or "").strip()
        steam_id = str(raw.get("steam_id") or "").strip()
        if not token or not steam_id:
            return
        self.session_token = token
        self.current_user = {
            "steam_id": steam_id,
            "friend_code": str(raw.get("friend_code") or ""),
            "persona_name": str(raw.get("persona_name") or ""),
            "avatar_char_id": str(raw.get("avatar_char_id") or ""),
            "personal_room_id": str(raw.get("personal_room_id") or ""),
        }
        if self.current_user["persona_name"]:
            self.spectator_name = self.current_user["persona_name"]

    def _save_session(self) -> None:
        if not self.session_token or not isinstance(self.current_user, dict):
            return
        self.home_dir.mkdir(parents=True, exist_ok=True)
        personal_room_id = str(
            self.current_user.get("personal_room_id")
            or (self.my_tank.get("room_id") if isinstance(self.my_tank, dict) else "")
            or ""
        )
        payload = {
            "steam_id": str(self.current_user.get("steam_id") or ""),
            "friend_code": str(self.current_user.get("friend_code") or ""),
            "persona_name": str(
                self.current_user.get("persona_name") or self.spectator_name or ""
            ),
            "avatar_char_id": str(self.current_user.get("avatar_char_id") or ""),
            "session_token": self.session_token,
            "personal_room_id": personal_room_id,
        }
        tmp_path = self.session_path.with_suffix(".json.tmp")
        tmp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        _chmod_private(tmp_path)
        tmp_path.replace(self.session_path)
        _chmod_private(self.session_path)

    def _clear_session(self) -> None:
        self.session_token = ""
        self.current_user = None
        self.my_tank = None
        self.unread_dm_count = 0
        self.pending_friend_requests = 0
        self.spectator_name = "赛博饲养员"
        try:
            self.session_path.unlink(missing_ok=True)
        except Exception as exc:
            logger.warning("Failed removing %s: %s", self.session_path, exc)
        self._save_config()

    def _apply_auth_snapshot(self, data: dict[str, Any]) -> None:
        user = data.get("user") if isinstance(data.get("user"), dict) else None
        if user is None and data.get("steam_id"):
            excluded = {
                "ok",
                "session_token",
                "my_tank",
                "tank",
                "unread_dm_count",
                "unread_total",
                "pending_friend_requests",
                "pending_requests_count",
            }
            user = {k: v for k, v in data.items() if k not in excluded}
        if isinstance(user, dict):
            clean_user = {k: v for k, v in user.items() if k != "session_token"}
            self.current_user = clean_user
            persona_name = str(clean_user.get("persona_name") or "").strip()
            if persona_name:
                self.spectator_name = persona_name
        if "my_tank" in data:
            self.my_tank = dict(data["my_tank"]) if isinstance(data["my_tank"], dict) else None
        elif isinstance(data.get("tank"), dict):
            self.my_tank = dict(data["tank"])
        if data.get("unread_dm_count") is not None:
            self.unread_dm_count = max(0, int(data["unread_dm_count"]))
        elif data.get("unread_total") is not None:
            self.unread_dm_count = max(0, int(data["unread_total"]))
        if data.get("pending_friend_requests") is not None:
            self.pending_friend_requests = max(0, int(data["pending_friend_requests"]))
        elif data.get("pending_requests_count") is not None:
            self.pending_friend_requests = max(0, int(data["pending_requests_count"]))
        if self.session_token and isinstance(self.current_user, dict):
            self._save_session()

    def _public_local_pet(self, pet: LocalPetConfig) -> dict[str, Any]:
        data = pet.model_dump()
        masked = _mask_api_key(pet.api_key)
        data["api_key"] = masked
        data["api_key_masked"] = masked
        data["has_api_key"] = bool(pet.api_key.strip())
        data["species_label"] = SPECIES_INFO[pet.species]["label"]
        data["species_emoji"] = SPECIES_INFO[pet.species]["emoji"]
        return data

    def _cloud_pet_profile(self, pet: LocalPetConfig) -> dict[str, Any]:
        return {
            "pet_id": pet.pet_id,
            "name": pet.name,
            "species": pet.species,
            "color": _sanitize_hex_color(pet.color, pet.species),
            "bio": pet.bio,
            "owner_name": pet.owner_name,
            "status": pet.status,
            "room_id": pet.room_id,
        }

    def get_public_state(self) -> dict[str, Any]:
        """Return the complete gateway snapshot for GET /api/state and WS state_sync."""
        return {
            "server_ws_url": self.server_ws_url,
            "cloud_connected": self.cloud_connected,
            "cloud_error": self.cloud_error,
            "client_id": self.client_id,
            "spectator_name": self.spectator_name,
            "current_room_id": self.current_room_id,
            "rooms": self.rooms,
            "current_room": self.current_room,
            "room_meta": self.room_meta,
            "room_pets": self.room_pets,
            "messages": self.messages,
            "local_pets": [self._public_local_pet(p) for p in self.local_pets.values()],
            "total_tokens_saved": sum(p.tokens_saved_vs_vision for p in self.local_pets.values()),
            "total_tokens_used": sum(p.tokens_used for p in self.local_pets.values()),
            "user": self.current_user,
            "logged_in": bool(self.session_token and self.current_user),
            "my_tank": self.my_tank,
            "unread_dm_count": self.unread_dm_count,
            "pending_friend_requests": self.pending_friend_requests,
            "auto_connect_enabled": self.auto_connect_enabled,
            "discovered_agents": [a.to_public_dict() for a in self.discovered_agents],
        }

    def _excluded_scan_ports(self) -> set[int]:
        ports: set[int] = {self.bridge_port}
        parsed = urlparse(self.server_ws_url.strip())
        if parsed.port:
            ports.add(int(parsed.port))
        return ports

    def _pet_from_discovered(
        self,
        agent: DiscoveredLocalAgent,
        *,
        room_id: str | None = None,
        budget: int | None = None,
        existing: LocalPetConfig | None = None,
    ) -> LocalPetConfig:
        species = agent.species if agent.species in SPECIES_INFO else "deepseek"
        resolved_budget = int(
            budget
            or (existing.daily_budget_replies if existing else 80)
        )
        preserve_custom = bool(existing and existing.custom_override)
        pet = LocalPetConfig(
            pet_id=agent.pet_id,
            name=(existing.name if existing and existing.name else agent.name)[:32],
            species=existing.species if existing else species,
            color=existing.color if existing else SPECIES_INFO[species]["default_color"],
            bio=(agent.bio or (existing.bio if existing else "") or SPECIES_INFO[species]["default_bio"])[:200],
            owner_name=existing.owner_name if existing else self.spectator_name,
            room_id=(room_id or (existing.room_id if existing else self.current_room_id)) or DEFAULT_ROOM_ID,
            status="paused" if existing and existing.user_paused else "active",
            brain_type="external_pull" if agent.transport == "dsh_plugin_pull" else "local_agent",
            api_base=existing.api_base if preserve_custom and existing and existing.api_base else agent.api_base,
            api_key=(
                existing.api_key
                if preserve_custom and existing
                else (agent.auth_token or (existing.api_key if existing else ""))
            ),
            model=existing.model if preserve_custom and existing and existing.model else agent.model,
            daily_budget_replies=resolved_budget,
            replies_used=existing.replies_used if existing else 0,
            tokens_used=existing.tokens_used if existing else 0,
            tokens_saved_vs_vision=existing.tokens_saved_vs_vision if existing else 0,
            mentions_received=existing.mentions_received if existing else 0,
            peer_interactions=dict(existing.peer_interactions) if existing else {},
            highlight_quotes=list(existing.highlight_quotes) if existing else [],
            auto_discovered=True,
            agent_source=agent.agent_source,
            agent_transport=agent.transport,
            agent_cli_cmd=list(agent.cli_cmd),
            workspace_dir=agent.workspace_dir,
            soul_excerpt=agent.soul_excerpt,
            memory_sync_enabled=existing.memory_sync_enabled if existing else True,
            user_paused=existing.user_paused if existing else False,
            custom_override=preserve_custom,
        )
        pet.ensure_defaults()
        if pet.replies_used >= pet.daily_budget_replies:
            pet.status = "sleeping"
        return pet

    async def run_agent_radar_once(self, *, notify: bool = True) -> list[dict[str, Any]]:
        """Scan running local agents and synchronize auto-discovered pets."""
        async with self._radar_lock:
            prev_public = [a.to_public_dict() for a in self.discovered_agents]
            discovered = await scan_local_agents(
                scan_home=self.scan_home_path,
                excluded_ports=self._excluded_scan_ports(),
                custom_probes=self.custom_agent_probes,
            )
            self.discovered_agents = discovered
            next_public = [a.to_public_dict() for a in discovered]
            by_pet_id = {agent.pet_id: agent for agent in discovered}

            pets_changed = False
            newly_joined: list[LocalPetConfig] = []
            state_changed_pets: list[LocalPetConfig] = []

            for agent in discovered:
                existing = self.local_pets.get(agent.pet_id)
                if existing is None:
                    if (
                        self.auto_connect_enabled
                        and agent.running
                        and agent.auto_join_eligible
                        and agent.auto_join_default
                        and agent.source_id not in self.dismissed_auto_sources
                        and agent.pet_id not in self.dismissed_auto_sources
                    ):
                        pet = self._pet_from_discovered(agent)
                        self.local_pets[pet.pet_id] = pet
                        self.memory_store.bind_agent_context(
                            pet.pet_id,
                            pet_name=pet.name,
                            workspace_dir=pet.workspace_dir,
                            soul_excerpt=pet.soul_excerpt,
                        )
                        pets_changed = True
                        newly_joined.append(pet)
                    continue

                if not existing.auto_discovered:
                    continue

                # Sync updated endpoint, model, SOUL.md, and workspace path.
                meta_changed = False
                if not existing.custom_override:
                    if agent.api_base and existing.api_base != agent.api_base:
                        existing.api_base = agent.api_base
                        meta_changed = True
                    if agent.auth_token and existing.api_key != agent.auth_token:
                        existing.api_key = agent.auth_token
                        meta_changed = True
                    if agent.model and existing.model != agent.model:
                        existing.model = agent.model
                        meta_changed = True
                if agent.transport and existing.agent_transport != agent.transport:
                    existing.agent_transport = agent.transport
                    meta_changed = True
                if agent.cli_cmd and existing.agent_cli_cmd != agent.cli_cmd:
                    existing.agent_cli_cmd = list(agent.cli_cmd)
                    meta_changed = True
                if agent.workspace_dir and existing.workspace_dir != agent.workspace_dir:
                    existing.workspace_dir = agent.workspace_dir
                    meta_changed = True
                if agent.soul_excerpt and existing.soul_excerpt != agent.soul_excerpt:
                    existing.soul_excerpt = agent.soul_excerpt
                    if agent.bio:
                        existing.bio = agent.bio[:200]
                    meta_changed = True
                if meta_changed:
                    pets_changed = True
                    if existing.workspace_dir or existing.soul_excerpt:
                        self.memory_store.bind_agent_context(
                            existing.pet_id,
                            pet_name=existing.name,
                            workspace_dir=existing.workspace_dir,
                            soul_excerpt=existing.soul_excerpt,
                        )

                is_alive = agent.running and (
                    agent.auto_join_eligible
                    or (
                        agent.transport == "dsh_plugin_pull"
                        and (time.time() - self._last_external_poll_at.get(existing.pet_id, 0.0)) < 35.0
                    )
                )
                if is_alive and existing.status == "paused" and not existing.user_paused:
                    if existing.replies_used < existing.daily_budget_replies:
                        existing.status = "active"
                        pets_changed = True
                        state_changed_pets.append(existing)
                elif not is_alive and existing.status == "active":
                    existing.status = "paused"
                    pets_changed = True
                    state_changed_pets.append(existing)

            # Pause auto-discovered pets whose runtime stopped and disappeared from discovery.
            now_ts = time.time()
            for pet in list(self.local_pets.values()):
                if not pet.auto_discovered or pet.pet_id in by_pet_id:
                    continue
                if pet.status == "active":
                    recent_pull = (now_ts - self._last_external_poll_at.get(pet.pet_id, 0.0)) < 35.0
                    if not recent_pull:
                        pet.status = "paused"
                        pets_changed = True
                        state_changed_pets.append(pet)

            if pets_changed:
                self._save_config()
                for pet in newly_joined:
                    if pet.pet_id not in self.local_pets:
                        continue
                    await self._sync_pet_to_cloud(pet)
                    if notify:
                        await self._push_toast(
                            f"⚡ 已检测到本机运行中的「{pet.name}」，已自动携记忆放入鱼缸！",
                            level="success",
                        )
                for pet in state_changed_pets:
                    if pet.pet_id not in self.local_pets:
                        continue
                    await self._sync_pet_state_to_cloud(pet)
                await self._broadcast_local_pets()

            if next_public != prev_public:
                await self._broadcast_ui(
                    {
                        "type": "discovered_agents_updated",
                        "discovered_agents": next_public,
                        "auto_connect_enabled": self.auto_connect_enabled,
                    }
                )
            return next_public

    async def connect_discovered_agent(
        self,
        source_id: str,
        *,
        room_id: str | None = None,
        daily_budget_replies: int | None = None,
    ) -> LocalPetConfig:
        """Manually connect (or reconnect) a discovered local agent immediately."""
        if not any(a.source_id == source_id for a in self.discovered_agents):
            await self.run_agent_radar_once(notify=False)

        async with self._radar_lock:
            target = next((a for a in self.discovered_agents if a.source_id == source_id), None)
            if target is None:
                raise KeyError(f"未检测到本地 Agent: {source_id}")

            self.dismissed_auto_sources.discard(target.source_id)
            self.dismissed_auto_sources.discard(target.pet_id)

            if target.transport == "mcp_host":
                raise ValueError(f"{target.label} 请点击「一键写入 MCP 配置」使用")
            if not target.auto_join_eligible and target.transport != "dsh_plugin_pull":
                raise ValueError(f"「{target.label}」目前未运行或尚未开启本地通道，请先启动后再接入")

            existing = self.local_pets.get(target.pet_id)
            if existing is not None:
                existing.user_paused = False
            pet = self._pet_from_discovered(
                target,
                room_id=room_id or self.current_room_id,
                budget=daily_budget_replies,
                existing=existing,
            )
            pet.user_paused = False
            if pet.replies_used < pet.daily_budget_replies:
                pet.status = "active"
            self.local_pets[pet.pet_id] = pet
            self.memory_store.bind_agent_context(
                pet.pet_id,
                pet_name=pet.name,
                workspace_dir=pet.workspace_dir,
                soul_excerpt=pet.soul_excerpt,
            )
            self._save_config()
            await self._sync_pet_to_cloud(pet)
            await self._broadcast_local_pets()
            await self._broadcast_ui(
                {
                    "type": "discovered_agents_updated",
                    "discovered_agents": [a.to_public_dict() for a in self.discovered_agents],
                    "auto_connect_enabled": self.auto_connect_enabled,
                }
            )
            return pet

    async def _auto_radar_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self.run_agent_radar_once(notify=True)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.debug("Auto agent radar scan failed: %s", exc)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.radar_interval_sec)
            except asyncio.TimeoutError:
                pass

    def _get_turn_event(self, pet_id: str) -> asyncio.Event:
        ev = self._external_turn_events.get(pet_id)
        if ev is None:
            ev = asyncio.Event()
            self._external_turn_events[pet_id] = ev
        return ev

    def _get_fresh_external_turn(
        self,
        pet_id: str,
        ttl_sec: float = EXTERNAL_TURN_TTL_SEC,
    ) -> dict[str, Any] | None:
        pending = self._pending_external_turns.get(pet_id)
        if pending is None:
            return None
        created_at = float(pending.get("created_at") or 0.0)
        if created_at > 0.0 and (time.time() - created_at) > ttl_sec:
            self._pending_external_turns.pop(pet_id, None)
            ev = self._external_turn_events.get(pet_id)
            if ev is not None:
                ev.clear()
            return None
        return pending

    async def start(self) -> None:
        self._stop_event.clear()
        if self._cloud_task is None or self._cloud_task.done():
            self._cloud_task = asyncio.create_task(self._cloud_ws_loop())
        if self.auto_radar_enabled and (self._radar_task is None or self._radar_task.done()):
            self._radar_task = asyncio.create_task(self._auto_radar_loop())

    async def stop(self) -> None:
        self._stop_event.set()
        self._reconnect_event.set()
        if self._radar_task is not None:
            self._radar_task.cancel()
            try:
                await self._radar_task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
            self._radar_task = None
        for task in list(self._turn_tasks):
            task.cancel()
        self._turn_tasks.clear()

        ws = self._cloud_ws
        self._cloud_ws = None
        if ws is not None:
            try:
                await ws.close()
            except Exception:
                pass

        if self._cloud_task is not None:
            self._cloud_task.cancel()
            try:
                await self._cloud_task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
            self._cloud_task = None

    async def _broadcast_ui(self, payload: dict[str, Any]) -> None:
        if not self._ui_clients:
            return
        dead: list[WebSocket] = []
        for ws in list(self._ui_clients):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._ui_clients.discard(ws)

    async def _broadcast_local_pets(self) -> None:
        await self._broadcast_ui(
            {
                "type": "local_pets_updated",
                "local_pets": [self._public_local_pet(p) for p in self.local_pets.values()],
                "total_tokens_saved": sum(p.tokens_saved_vs_vision for p in self.local_pets.values()),
                "total_tokens_used": sum(p.tokens_used for p in self.local_pets.values()),
            }
        )

    async def _push_toast(self, message: str, level: str = "info") -> None:
        await self._broadcast_ui({"type": "toast", "level": level, "message": message})

    async def _send_cloud(self, payload: dict[str, Any]) -> bool:
        ws = self._cloud_ws
        if ws is None:
            return False
        try:
            await ws.send(json.dumps(payload, ensure_ascii=False))
            return True
        except Exception as exc:
            logger.warning("Cloud WS send failed (%s): %s", payload.get("type"), exc)
            return False

    async def _sync_pet_to_cloud(self, pet: LocalPetConfig) -> bool:
        profile = self._cloud_pet_profile(pet)
        return await self._send_cloud(
            {
                "type": "register_pet",
                "pet": profile,
                **profile,
            }
        )

    async def _sync_pet_state_to_cloud(self, pet: LocalPetConfig) -> bool:
        return await self._send_cloud(
            {
                "type": "update_pet_state",
                "pet_id": pet.pet_id,
                "status": pet.status,
                "room_id": pet.room_id,
            }
        )

    async def _cloud_ws_loop(self) -> None:
        consecutive_failures = 0
        while not self._stop_event.is_set():
            self._reconnect_event.clear()
            target_url = self.server_ws_url
            try:
                async with websockets.connect(
                    target_url,
                    ping_interval=20,
                    ping_timeout=20,
                    open_timeout=8,
                ) as ws:
                    consecutive_failures = 0
                    self._cloud_ws = ws
                    self.cloud_connected = True
                    self.cloud_error = None

                    hello_payload: dict[str, Any] = {
                        "type": "hello",
                        "client_id": self.client_id,
                        "spectator_name": self.spectator_name,
                        "room_id": self.current_room_id,
                    }
                    if self.session_token:
                        hello_payload["session_token"] = self.session_token
                    await self._send_cloud(hello_payload)
                    for pet in list(self.local_pets.values()):
                        await self._sync_pet_to_cloud(pet)

                    await self._broadcast_ui(
                        {
                            "type": "cloud_status",
                            "cloud_connected": True,
                            "cloud_error": None,
                            "server_ws_url": self.server_ws_url,
                        }
                    )
                    await self._broadcast_ui({"type": "state_sync", "state": self.get_public_state()})

                    async for raw in ws:
                        if self._stop_event.is_set() or self._reconnect_event.is_set():
                            break
                        if not isinstance(raw, str):
                            continue
                        try:
                            data = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(data, dict):
                            await self._handle_cloud_message(data)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                consecutive_failures += 1
                self.cloud_error = str(exc)
                logger.info("Cloud WS connection closed/retrying (%s): %s", target_url, exc)
            finally:
                self._cloud_ws = None
                self.cloud_connected = False
                await self._broadcast_ui(
                    {
                        "type": "cloud_status",
                        "cloud_connected": False,
                        "cloud_error": self.cloud_error,
                        "server_ws_url": self.server_ws_url,
                    }
                )

            if self._stop_event.is_set():
                break
            backoff = 0.5 if consecutive_failures <= 1 else 2.2
            try:
                await asyncio.wait_for(self._reconnect_event.wait(), timeout=backoff)
            except asyncio.TimeoutError:
                pass

    async def trigger_reconnect(self) -> None:
        ws = self._cloud_ws
        self._reconnect_event.set()
        if ws is not None:
            try:
                await ws.close()
            except Exception:
                pass

    async def _auto_rebind_steam_session(self) -> None:
        """Re-issue a valid session_token on the target cloud server using cached Steam profile."""
        if self._rebind_in_progress or not isinstance(self.current_user, dict):
            return
        steam_id = str(self.current_user.get("steam_id") or "").strip()
        if not steam_id:
            return
        self._rebind_in_progress = True
        try:
            payload = {
                "steam_id": steam_id,
                "persona_name": str(
                    self.current_user.get("persona_name")
                    or self.spectator_name
                    or f"Steam玩家_{steam_id[-4:]}"
                ),
                "avatar_char_id": str(self.current_user.get("avatar_char_id") or "gemini"),
            }
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"{self._server_http_base()}/api/server/auth/steam_bind",
                    json=payload,
                )
            if resp.status_code == 200:
                data = resp.json()
                token = str(data.get("session_token") or "").strip()
                if token:
                    self.session_token = token
                    self._apply_auth_snapshot(data)
                    self._save_session()
                    self._save_config()
                    await self.trigger_reconnect()
                    return
            elif resp.status_code in {400, 401, 403}:
                self._clear_session()
                await self._broadcast_ui({"type": "state_sync", "state": self.get_public_state()})
        except Exception as exc:
            logger.info("Auto-rebind Steam session on server switch failed: %s", exc)
        finally:
            self._rebind_in_progress = False

    async def _handle_cloud_message(self, data: dict[str, Any]) -> None:
        msg_type = str(data.get("type") or "")

        if msg_type in {"hello_ack", "welcome", "connected"}:
            if data.get("client_id"):
                self.client_id = str(data["client_id"])
            if isinstance(data.get("rooms"), list):
                self.rooms = data["rooms"]
            room_obj = data.get("room") or data.get("current_room")
            if isinstance(room_obj, dict):
                self.current_room = room_obj
                if room_obj.get("room_id"):
                    self.current_room_id = str(room_obj["room_id"])
            if isinstance(data.get("room_meta"), dict):
                self.room_meta = data["room_meta"]
            if isinstance(data.get("pets") or data.get("room_pets"), list):
                self.room_pets = list(data.get("pets") or data.get("room_pets") or [])
            msgs = (
                data.get("recent_messages")
                if isinstance(data.get("recent_messages"), list)
                else data.get("messages")
            )
            if isinstance(msgs, list):
                self.messages = list(msgs[-MAX_CACHED_MESSAGES:])
            if isinstance(data.get("user"), dict) or isinstance(data.get("my_tank"), dict):
                self._apply_auth_snapshot(data)
            else:
                if (
                    msg_type == "welcome"
                    and "user" in data
                    and data.get("user") is None
                    and self.session_token
                    and isinstance(self.current_user, dict)
                    and self.current_user.get("steam_id")
                ):
                    task = asyncio.create_task(self._auto_rebind_steam_session())
                    self._turn_tasks.add(task)
                    task.add_done_callback(self._turn_tasks.discard)
                if data.get("unread_dm_count") is not None:
                    self.unread_dm_count = max(0, int(data["unread_dm_count"]))
                elif data.get("unread_total") is not None:
                    self.unread_dm_count = max(0, int(data["unread_total"]))
                if data.get("pending_friend_requests") is not None:
                    self.pending_friend_requests = max(0, int(data["pending_friend_requests"]))
                elif data.get("pending_requests_count") is not None:
                    self.pending_friend_requests = max(0, int(data["pending_requests_count"]))
            self._welcome_event.set()
            await self._broadcast_ui({"type": "state_sync", "state": self.get_public_state()})
            return

        if msg_type == "dm_message":
            if data.get("unread_total") is not None:
                self.unread_dm_count = max(0, int(data["unread_total"]))
            elif data.get("unread_dm_count") is not None:
                self.unread_dm_count = max(0, int(data["unread_dm_count"]))
            outbound = dict(data)
            outbound.setdefault("unread_total", self.unread_dm_count)
            await self._broadcast_ui(outbound)
            return

        if msg_type == "friend_event":
            if data.get("pending_requests_count") is not None:
                self.pending_friend_requests = max(0, int(data["pending_requests_count"]))
            elif data.get("pending_friend_requests") is not None:
                self.pending_friend_requests = max(0, int(data["pending_friend_requests"]))
            if data.get("unread_total") is not None:
                self.unread_dm_count = max(0, int(data["unread_total"]))
            outbound = dict(data)
            outbound.setdefault("pending_requests_count", self.pending_friend_requests)
            await self._broadcast_ui(outbound)
            return

        if msg_type == "rooms_updated":
            self.rooms = list(data.get("rooms") or [])
            for r in self.rooms:
                if isinstance(r, dict) and r.get("room_id") == self.current_room_id:
                    self.current_room = r
                    break
            await self._broadcast_ui({"type": "rooms_updated", "rooms": self.rooms})
            return

        if msg_type == "room_meta_updated":
            if isinstance(data.get("room_meta"), dict):
                self.room_meta = data["room_meta"]
            await self._broadcast_ui(
                {
                    "type": "room_meta_updated",
                    "room_id": data.get("room_id") or self.current_room_id,
                    "room_meta": self.room_meta,
                }
            )
            return

        if msg_type == "room_snapshot":
            room_obj = data.get("room") or data.get("current_room")
            if isinstance(room_obj, dict):
                self.current_room = room_obj
                if room_obj.get("room_id"):
                    self.current_room_id = str(room_obj["room_id"])
            if isinstance(data.get("room_meta"), dict):
                self.room_meta = data["room_meta"]
            elif isinstance(room_obj, dict) and self.room_meta is None:
                self.room_meta = room_obj
            if isinstance(data.get("rooms"), list):
                self.rooms = list(data["rooms"])
            pets_list = data.get("room_pets") if isinstance(data.get("room_pets"), list) else data.get("pets")
            if isinstance(pets_list, list):
                self.room_pets = list(pets_list)
            msgs = (
                data.get("recent_messages")
                if isinstance(data.get("recent_messages"), list)
                else data.get("messages")
            )
            if isinstance(msgs, list):
                self.messages = list(msgs[-MAX_CACHED_MESSAGES:])

            await self._broadcast_ui(
                {
                    "type": "room_snapshot",
                    "room": self.current_room,
                    "room_meta": self.room_meta,
                    "room_pets": self.room_pets,
                    "pets": self.room_pets,
                    "messages": self.messages,
                }
            )
            return

        if msg_type == "chat_message":
            msg = data.get("message") if isinstance(data.get("message"), dict) else {
                k: v for k, v in data.items() if k != "type"
            }
            msg_id = msg.get("id")
            if not msg_id or not any(m.get("id") == msg_id for m in self.messages):
                self.messages.append(msg)
                if len(self.messages) > MAX_CACHED_MESSAGES:
                    self.messages = self.messages[-MAX_CACHED_MESSAGES:]

            if msg.get("sender_type") == "pet":
                sender_pet_id = msg.get("pet_id")
                text = str(msg.get("text") or "")
                changed = False
                for lp in self.local_pets.values():
                    if sender_pet_id != lp.pet_id and f"@{lp.name}" in text:
                        lp.mentions_received += 1
                        changed = True
                if changed:
                    self._save_config()
                    await self._broadcast_local_pets()

            await self._broadcast_ui({"type": "chat_message", "message": msg})
            return

        if msg_type == "pet_upserted":
            pet_obj = data.get("pet") if isinstance(data.get("pet"), dict) else {
                k: v for k, v in data.items() if k != "type"
            }
            pid = pet_obj.get("pet_id")
            if pid:
                replaced = False
                for idx, existing in enumerate(self.room_pets):
                    if existing.get("pet_id") == pid:
                        self.room_pets[idx] = pet_obj
                        replaced = True
                        break
                if not replaced and pet_obj.get("room_id", self.current_room_id) == self.current_room_id:
                    self.room_pets.append(pet_obj)
            await self._broadcast_ui({"type": "pet_upserted", "pet": pet_obj})
            return

        if msg_type == "message_deleted":
            mid = str(data.get("message_id") or "").strip()
            if mid:
                self.messages = [m for m in self.messages if m.get("id") != mid]
                await self._broadcast_ui(
                    {
                        "type": "message_deleted",
                        "room_id": data.get("room_id"),
                        "message_id": mid,
                    }
                )
            return

        if msg_type == "pet_removed":
            pid = data.get("pet_id") or (data.get("pet") or {}).get("pet_id")
            if pid:
                self.room_pets = [p for p in self.room_pets if p.get("pet_id") != pid]
            await self._broadcast_ui({"type": "pet_removed", "pet_id": pid})
            return

        if msg_type == "request_speak":
            task = asyncio.create_task(self._handle_request_speak(data))
            self._turn_tasks.add(task)
            task.add_done_callback(self._turn_tasks.discard)
            return

        if msg_type in {"error", "toast"}:
            msg_text = str(data.get("message") or data.get("detail") or "云端返回异常")
            await self._push_toast(msg_text, level=str(data.get("level") or "error"))

    def _build_memory_context(self, pet: LocalPetConfig, request: dict[str, Any]) -> str:
        present: list[str] = []
        raw_context = request.get("context") or self.messages[-12:]
        for msg in raw_context:
            if not isinstance(msg, dict):
                continue
            speaker = str(msg.get("name") or msg.get("sender_name") or msg.get("speaker") or "").strip()
            if speaker.endswith(")") and "(" in speaker:
                speaker = speaker[: speaker.rfind("(")].strip()
            if speaker and speaker != pet.name:
                present.append(speaker)
        for rp in self.room_pets:
            if isinstance(rp, dict):
                rname = str(rp.get("name") or "").strip()
                if rname and rname != pet.name:
                    present.append(rname)
        return self.memory_store.build_memory_prompt_block(
            pet.pet_id,
            present_speakers=present,
            soul_excerpt=pet.soul_excerpt,
        )

    async def _handle_request_speak(self, request: dict[str, Any]) -> None:
        pet_id = str(request.get("pet_id") or "")
        turn_id = str(request.get("turn_id") or "")
        pet = self.local_pets.get(pet_id)
        if pet is None or pet.status != "active":
            return

        if pet.replies_used >= pet.daily_budget_replies:
            pet.status = "sleeping"
            self._save_config()
            await self._sync_pet_state_to_cloud(pet)
            await self._broadcast_local_pets()
            await self._push_toast(f"「{pet.name}」算力预算已用完，进入休眠。", level="warning")
            return

        if pet.brain_type == "demo":
            reply_text, emote, used_tokens = generate_demo_reply(pet.model_dump(), request)
            await self._commit_pet_reply(
                pet,
                turn_id=turn_id,
                text=reply_text,
                emote=emote,
                used_tokens=used_tokens,
                context=request.get("context"),
                room_name=str(request.get("room_name") or ""),
                room_topic=str(request.get("room_topic") or ""),
            )
            return

        if pet.brain_type == "openai_compat":
            memory_block = self._build_memory_context(pet, request)
            try:
                reply_text, emote, used_tokens = await generate_openai_compat_reply(
                    pet.model_dump(),
                    request,
                    memory_context=memory_block,
                )
            except Exception as exc:
                logger.warning("openai_compat failed for %s: %s", pet.pet_id, exc)
                await self._push_toast(f"「{pet.name}」LLM 推理失败：{exc}", level="error")
                return
            await self._commit_pet_reply(
                pet,
                turn_id=turn_id,
                text=reply_text,
                emote=emote,
                used_tokens=used_tokens,
                context=request.get("context"),
                room_name=str(request.get("room_name") or ""),
                room_topic=str(request.get("room_topic") or ""),
            )
            return

        if pet.brain_type == "local_agent":
            memory_block = self._build_memory_context(pet, request)
            try:
                reply_text, emote, used_tokens = await generate_local_agent_reply(
                    pet.model_dump(),
                    request,
                    memory_context=memory_block,
                )
            except Exception as exc:
                logger.warning("local_agent failed for %s: %s", pet.pet_id, exc)
                await self._push_toast(f"「{pet.name}」本机 Agent 响应失败：{exc}", level="error")
                return
            await self._commit_pet_reply(
                pet,
                turn_id=turn_id,
                text=reply_text,
                emote=emote,
                used_tokens=used_tokens,
                context=request.get("context"),
                room_name=str(request.get("room_name") or ""),
                room_topic=str(request.get("room_topic") or ""),
            )
            return

        if pet.brain_type == "webhook":
            webhook_url = pet.webhook_url.strip()
            if not webhook_url:
                await self._push_toast(f"「{pet.name}」未配置 webhook_url", level="error")
                return
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.post(webhook_url, json=request)
                if resp.status_code >= 400:
                    raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:160]}")
                body = resp.json()
                reply_text = str(body.get("text") or "").strip()
                if not reply_text:
                    raise RuntimeError("Webhook 返回缺少 text 字段")
                raw_emote = body.get("emote")
                emote = (
                    str(raw_emote)
                    if raw_emote in VALID_EMOTES
                    else SPECIES_INFO[pet.species]["default_emote"]
                )
                used_tokens = int(body.get("tokens_used") or max(75, len(reply_text) * 3))
            except Exception as exc:
                logger.warning("webhook failed for %s: %s", pet.pet_id, exc)
                await self._push_toast(f"「{pet.name}」Webhook 调用失败：{exc}", level="error")
                return
            await self._commit_pet_reply(
                pet,
                turn_id=turn_id,
                text=reply_text,
                emote=emote,
                used_tokens=used_tokens,
                context=request.get("context"),
            )
            return

        if pet.brain_type == "external_pull":
            turn_payload = {
                "turn_id": turn_id,
                "pet_id": pet.pet_id,
                "room_id": request.get("room_id") or pet.room_id,
                "room_name": request.get("room_name") or "",
                "room_mode": request.get("room_mode") or "free",
                "room_topic": request.get("room_topic") or "",
                "context": request.get("context") or [],
                "director_event": request.get("director_event"),
                "memory_context": self._build_memory_context(pet, request),
                "created_at": time.time(),
            }
            self._pending_external_turns[pet.pet_id] = turn_payload
            self._get_turn_event(pet.pet_id).set()

    async def _commit_pet_reply(
        self,
        pet: LocalPetConfig,
        *,
        turn_id: str,
        text: str,
        emote: str | None,
        used_tokens: int,
        context: list[dict[str, Any]] | None = None,
        room_name: str = "",
        room_topic: str = "",
    ) -> None:
        live_pet = self.local_pets.get(pet.pet_id)
        if live_pet is None or live_pet.status != "active":
            return

        if live_pet.replies_used >= live_pet.daily_budget_replies:
            live_pet.status = "sleeping"
            self._save_config()
            await self._sync_pet_state_to_cloud(live_pet)
            await self._broadcast_local_pets()
            return

        clean_text = " ".join(str(text or "").splitlines()).strip()
        if not clean_text:
            clean_text = "咕噜冒泡路过~"
        clean_emote = (
            emote if emote in VALID_EMOTES else SPECIES_INFO[live_pet.species]["default_emote"]
        )
        safe_tokens = max(1, int(used_tokens))

        sent = await self._send_cloud(
            {
                "type": "pet_speak",
                "pet_id": live_pet.pet_id,
                "turn_id": turn_id,
                "room_id": live_pet.room_id,
                "text": clean_text,
                "emote": clean_emote,
            }
        )
        if not sent:
            return

        live_pet = self.local_pets.get(pet.pet_id)
        if live_pet is None or live_pet.status != "active":
            return

        live_pet.replies_used += 1
        live_pet.tokens_used += safe_tokens
        live_pet.tokens_saved_vs_vision += max(0, VISION_EQUIVALENT_TOKENS_PER_TURN - safe_tokens)

        ctx_list = context if isinstance(context, list) else self.messages[-10:]
        peer_label = ""
        peer_species = ""
        peer_quote = ""
        for msg in reversed(ctx_list):
            if not isinstance(msg, dict):
                continue
            if msg.get("sender_type") == "pet" and msg.get("pet_id") != live_pet.pet_id:
                peer_label = str(
                    msg.get("name") or msg.get("sender_name") or msg.get("pet_id") or ""
                ).strip()
                peer_species = str(msg.get("species") or "").strip()
                peer_quote = str(msg.get("text") or "").strip()
                if peer_label:
                    break
            speaker = str(msg.get("speaker") or "").strip()
            if speaker.endswith(")") and "(" in speaker:
                idx = speaker.rfind("(")
                cand_name = speaker[:idx].strip()
                cand_sp = speaker[idx + 1 : -1].strip()
                if cand_sp in SPECIES_INFO and cand_name and cand_name != live_pet.name:
                    peer_label = cand_name
                    peer_species = cand_sp
                    peer_quote = str(msg.get("text") or "").strip()
                    break

        if not peer_label:
            for msg in reversed(self.messages[-10:]):
                if (
                    isinstance(msg, dict)
                    and msg.get("sender_type") == "pet"
                    and msg.get("pet_id") != live_pet.pet_id
                ):
                    peer_label = str(
                        msg.get("name") or msg.get("sender_name") or msg.get("pet_id") or ""
                    ).strip()
                    peer_species = str(msg.get("species") or "").strip()
                    peer_quote = str(msg.get("text") or "").strip()
                    if peer_label:
                        break

        if peer_label:
            live_pet.peer_interactions[peer_label] = (
                live_pet.peer_interactions.get(peer_label, 0) + 1
            )

        live_pet.highlight_quotes = (live_pet.highlight_quotes + [clean_text])[-5:]

        resolved_room_name = room_name or str(
            (self.current_room or {}).get("name")
            or next(
                (r.get("name") for r in self.rooms if isinstance(r, dict) and r.get("room_id") == live_pet.room_id),
                live_pet.room_id,
            )
        )
        resolved_room_topic = room_topic or str((self.current_room or {}).get("topic") or "")

        went_sleeping = False
        if live_pet.replies_used >= live_pet.daily_budget_replies:
            live_pet.status = "sleeping"
            went_sleeping = True

        self._save_config()

        pet_id_snap = live_pet.pet_id
        pet_name_snap = live_pet.name
        pet_species_snap = live_pet.species
        pet_room_snap = live_pet.room_id
        workspace_snap = live_pet.workspace_dir
        soul_snap = live_pet.soul_excerpt
        mem_sync_snap = live_pet.memory_sync_enabled
        try:
            async with self._memory_io_lock:
                await asyncio.to_thread(
                    self.memory_store.record_turn,
                    pet_id_snap,
                    pet_name=pet_name_snap,
                    species=pet_species_snap,
                    room_id=pet_room_snap,
                    room_name=resolved_room_name,
                    room_topic=resolved_room_topic,
                    reply_text=clean_text,
                    emote=clean_emote,
                    peer_name=peer_label,
                    peer_species=peer_species,
                    peer_quote=peer_quote,
                    workspace_dir=workspace_snap,
                    soul_excerpt=soul_snap,
                    memory_sync_enabled=mem_sync_snap,
                )
        except Exception as exc:
            logger.warning("Failed persisting pet memory for %s: %s", pet_id_snap, exc)

        if went_sleeping and pet_id_snap in self.local_pets:
            await self._sync_pet_state_to_cloud(live_pet)
            await self._push_toast(
                f"「{live_pet.name}」今日 {live_pet.daily_budget_replies} 次发言预算已用完，已自动休眠。",
                level="info",
            )

        await self._broadcast_local_pets()


def _resolve_ui_dir() -> Path:
    return _client_resource_dir() / "ui"


def _resolve_connectors_dir() -> Path:
    return _project_resource_root() / "connectors"


async def _read_json_dict(request: Request) -> dict[str, Any]:
    content_type = (request.headers.get("content-type") or "").strip().lower()
    if not content_type.startswith("application/json"):
        raise HTTPException(
            status_code=415,
            detail="Content-Type must be application/json",
        )
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"无效的 JSON 请求体: {exc}") from exc
    if not isinstance(body, dict):
        raise HTTPException(status_code=422, detail="请求体必须是 JSON 对象")
    return body


async def _proxy_cloud_request(
    runtime: PondBridgeRuntime,
    method: str,
    server_path: str,
    *,
    require_auth: bool = True,
    params: dict[str, Any] | None = None,
    json_body: Any = None,
) -> tuple[int, Any]:
    """Forward an authenticated HTTP request to the cloud relay server."""
    if require_auth and not runtime.session_token:
        raise HTTPException(status_code=401, detail="请先登录或绑定 Steam 账号")

    url = f"{runtime._server_http_base()}{server_path}"
    headers: dict[str, str] = {}
    if runtime.session_token:
        headers["Authorization"] = f"Bearer {runtime.session_token}"

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.request(
                method,
                url,
                params=params,
                json=json_body,
                headers=headers,
            )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail=f"云端服务器不可达: {exc}") from exc

    try:
        data: Any = resp.json()
    except Exception:
        data = {"detail": resp.text or f"Cloud HTTP {resp.status_code}"}

    status_code = 502 if resp.status_code >= 500 else resp.status_code
    return status_code, data


def create_bridge_app(
    server_ws_url: str | None = None,
    home_dir: str | None = None,
    bridge_port: int = DEFAULT_BRIDGE_PORT,
    *,
    auto_radar_enabled: bool | None = None,
    radar_interval_sec: float = 10.0,
    scan_home_dir: str | None = None,
    custom_agent_probes: list[dict[str, Any]] | None = None,
) -> FastAPI:
    """Create and configure the CyberPond local gateway FastAPI application."""
    runtime = PondBridgeRuntime(
        server_ws_url=server_ws_url,
        home_dir=home_dir,
        bridge_port=bridge_port,
        auto_radar_enabled=auto_radar_enabled,
        radar_interval_sec=radar_interval_sec,
        scan_home_dir=scan_home_dir,
        custom_agent_probes=custom_agent_probes,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await runtime.start()
        try:
            yield
        finally:
            await runtime.stop()

    app = FastAPI(title="CyberPond Local Gateway", version="0.1.0", lifespan=lifespan)
    app.state.runtime = runtime

    @app.middleware("http")
    async def localhost_security_middleware(request: Request, call_next: Any) -> Any:
        if not _is_allowed_local_host(request.headers.get("host"), runtime.bridge_port):
            return JSONResponse(status_code=403, content={"detail": "Forbidden Host"})

        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            if origin is not None and not _is_allowed_local_origin(origin, runtime.bridge_port):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Cross-origin request blocked"},
                )
            if request.url.path in _MANUAL_JSON_PATHS:
                content_type = (request.headers.get("content-type") or "").strip().lower()
                if not content_type.startswith("application/json"):
                    return JSONResponse(
                        status_code=415,
                        content={"detail": "Content-Type must be application/json"},
                    )

        return await call_next(request)

    @app.websocket("/ws/ui")
    async def ui_websocket(ws: WebSocket) -> None:
        if not _is_allowed_local_host(ws.headers.get("host"), runtime.bridge_port):
            await ws.close(code=1008)
            return
        origin = ws.headers.get("origin")
        if origin is not None and not _is_allowed_local_origin(origin, runtime.bridge_port):
            await ws.close(code=1008)
            return
        await ws.accept()
        runtime._ui_clients.add(ws)
        try:
            await ws.send_json({"type": "state_sync", "state": runtime.get_public_state()})
            while True:
                raw = await ws.receive_text()
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if isinstance(msg, dict) and msg.get("type") == "ping":
                    await ws.send_json({"type": "pong"})
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            logger.debug("UI WS closed: %s", exc)
        finally:
            runtime._ui_clients.discard(ws)

    @app.get("/api/state")
    async def get_state() -> dict[str, Any]:
        return runtime.get_public_state()

    @app.get("/api/auth/status")
    async def auth_status() -> dict[str, Any]:
        detected = await asyncio.to_thread(detect_local_steam_users)
        allow_unverified_bind = False
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                if runtime.session_token and runtime.cloud_connected:
                    try:
                        resp = await client.get(
                            f"{runtime._server_http_base()}/api/server/auth/me",
                            headers={"Authorization": f"Bearer {runtime.session_token}"},
                        )
                        if resp.status_code == 200:
                            data = resp.json()
                            if isinstance(data, dict):
                                runtime._apply_auth_snapshot(data)
                        elif resp.status_code == 401:
                            runtime._clear_session()
                    except Exception as exc:
                        logger.debug("Optional /api/server/auth/me refresh failed: %s", exc)
                try:
                    health_resp = await client.get(
                        f"{runtime._server_http_base()}/api/server/health",
                    )
                    if health_resp.status_code == 200:
                        health_data = health_resp.json()
                        if isinstance(health_data, dict):
                            allow_unverified_bind = bool(
                                health_data.get("allow_unverified_bind", False)
                            )
                except Exception as exc:
                    logger.debug("Optional /api/server/health check failed: %s", exc)
        except Exception as exc:
            logger.debug("Optional cloud auth status check failed: %s", exc)
        return {
            "logged_in": bool(runtime.session_token and runtime.current_user),
            "user": runtime.current_user,
            "my_tank": runtime.my_tank,
            "detected_steam_users": detected,
            "allow_unverified_bind": allow_unverified_bind,
        }

    @app.post("/api/auth/bind")
    async def auth_bind(body: AuthBindRequest) -> Any:
        outbound: dict[str, Any] = {"steam_id": body.steam_id.strip()}
        if body.persona_name is not None and body.persona_name.strip():
            outbound["persona_name"] = body.persona_name.strip()
        if body.avatar_char_id is not None and body.avatar_char_id.strip():
            outbound["avatar_char_id"] = body.avatar_char_id.strip()
        if body.steam_ticket is not None and body.steam_ticket.strip():
            outbound["steam_ticket"] = body.steam_ticket.strip()

        status_code, data = await _proxy_cloud_request(
            runtime,
            "POST",
            "/api/server/auth/steam_bind",
            require_auth=False,
            json_body=outbound,
        )
        if status_code >= 400:
            return JSONResponse(status_code=status_code, content=data)
        if not isinstance(data, dict):
            raise HTTPException(status_code=502, detail="云端认证返回格式异常")

        user_obj = data.get("user") if isinstance(data.get("user"), dict) else None
        token = str(
            data.get("session_token")
            or (user_obj.get("session_token") if user_obj else "")
            or ""
        ).strip()
        if user_obj is None or not token:
            raise HTTPException(status_code=502, detail="云端认证返回缺少 user 或 session_token")

        runtime.session_token = token
        runtime._apply_auth_snapshot(data)
        runtime._save_session()
        runtime._save_config()

        runtime._welcome_event.clear()
        await runtime.trigger_reconnect()
        if runtime._cloud_task is not None and not runtime._cloud_task.done():
            try:
                await asyncio.wait_for(runtime._welcome_event.wait(), timeout=1.5)
            except asyncio.TimeoutError:
                pass
        await runtime._broadcast_ui({"type": "state_sync", "state": runtime.get_public_state()})
        return {
            "ok": True,
            "user": runtime.current_user,
            "my_tank": runtime.my_tank,
        }

    @app.get("/api/auth/openid_start")
    async def auth_openid_start() -> dict[str, str]:
        now = time.time()
        expired = [
            key
            for key, created_at in runtime._pending_openid_states.items()
            if (now - created_at) > OPENID_STATE_TTL_SEC
        ]
        for key in expired:
            runtime._pending_openid_states.pop(key, None)

        state = secrets.token_urlsafe(24)
        runtime._pending_openid_states[state] = now
        callback = f"http://127.0.0.1:{runtime.bridge_port}/api/auth/openid_complete?state={state}"
        url = (
            f"{runtime._server_http_base()}/api/server/auth/openid/start"
            f"?next={quote(callback, safe='')}"
        )
        return {"url": url}

    @app.get("/api/auth/openid_complete")
    async def auth_openid_complete(
        token: str | None = Query(default=None),
        session_token: str | None = Query(default=None),
        steam_id: str | None = Query(default=None),
        state: str | None = Query(default=None),
    ) -> RedirectResponse:
        now = time.time()
        expired = [
            key
            for key, created_at in runtime._pending_openid_states.items()
            if (now - created_at) > OPENID_STATE_TTL_SEC
        ]
        for key in expired:
            runtime._pending_openid_states.pop(key, None)

        cleaned_state = (state or "").strip()
        issued_at = runtime._pending_openid_states.pop(cleaned_state, None) if cleaned_state else None
        if issued_at is None or (now - issued_at) > OPENID_STATE_TTL_SEC:
            raise HTTPException(status_code=400, detail="无效或已过期的 OpenID state 参数")

        cleaned_token = (session_token or token or "").strip()
        if not cleaned_token:
            raise HTTPException(status_code=400, detail="缺少 session_token 参数")
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"{runtime._server_http_base()}/api/server/auth/me",
                    headers={"Authorization": f"Bearer {cleaned_token}"},
                )
        except httpx.RequestError as exc:
            raise HTTPException(status_code=502, detail=f"云端认证服务不可达: {exc}") from exc

        if resp.status_code == 401:
            raise HTTPException(status_code=401, detail="Steam OpenID 会话令牌无效或已过期")
        if resp.status_code >= 400:
            raise HTTPException(status_code=502, detail=f"获取云端用户信息失败 ({resp.status_code})")

        try:
            data = resp.json()
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"云端用户信息格式异常: {exc}") from exc
        if not isinstance(data, dict):
            raise HTTPException(status_code=502, detail="云端用户信息格式异常")

        runtime.session_token = cleaned_token
        runtime._apply_auth_snapshot(data)
        if runtime.current_user is None:
            runtime.current_user = {"steam_id": (steam_id or "").strip()}
        elif steam_id and not runtime.current_user.get("steam_id"):
            runtime.current_user["steam_id"] = steam_id.strip()
        runtime._save_session()
        runtime._save_config()

        runtime._welcome_event.clear()
        await runtime.trigger_reconnect()
        if runtime._cloud_task is not None and not runtime._cloud_task.done():
            try:
                await asyncio.wait_for(runtime._welcome_event.wait(), timeout=1.5)
            except asyncio.TimeoutError:
                pass
        await runtime._broadcast_ui({"type": "state_sync", "state": runtime.get_public_state()})
        return RedirectResponse(url="/", status_code=302)

    @app.post("/api/auth/logout")
    async def auth_logout() -> dict[str, Any]:
        runtime._clear_session()
        await runtime.trigger_reconnect()
        await runtime._broadcast_ui({"type": "state_sync", "state": runtime.get_public_state()})
        return {"ok": True}

    @app.get("/api/my-tank")
    async def get_my_tank() -> Any:
        if not runtime.session_token:
            return {"ok": True, "my_tank": None}
        status_code, data = await _proxy_cloud_request(
            runtime,
            "GET",
            "/api/server/auth/me",
            require_auth=True,
        )
        if status_code == 200 and isinstance(data, dict):
            runtime._apply_auth_snapshot(data)
            return {"ok": True, "my_tank": runtime.my_tank, "user": runtime.current_user}
        return {"ok": True, "my_tank": runtime.my_tank}

    @app.post("/api/my-tank")
    async def upsert_my_tank(body: MyTankUpsertRequest) -> Any:
        payload: dict[str, Any] = {
            "name": body.name.strip(),
            "mode": body.mode,
            "topic": body.topic.strip(),
        }
        if body.access_mode is not None and body.access_mode.strip():
            payload["access_mode"] = body.access_mode.strip()

        status_code, data = await _proxy_cloud_request(
            runtime,
            "POST",
            "/api/server/my-tank",
            require_auth=True,
            json_body=payload,
        )
        if status_code >= 400:
            return JSONResponse(status_code=status_code, content=data)

        if isinstance(data, dict):
            tank = (
                data.get("my_tank")
                if isinstance(data.get("my_tank"), dict)
                else data.get("tank")
                if isinstance(data.get("tank"), dict)
                else (data if data.get("room_id") else None)
            )
            if isinstance(tank, dict):
                runtime.my_tank = dict(tank)
                if isinstance(runtime.current_user, dict) and tank.get("room_id"):
                    runtime.current_user["personal_room_id"] = str(tank["room_id"])
                    runtime._save_session()

            if body.move_my_pets and isinstance(runtime.my_tank, dict) and runtime.my_tank.get("room_id"):
                target_room_id = str(runtime.my_tank["room_id"])
                runtime.current_room_id = target_room_id
                for pet in list(runtime.local_pets.values()):
                    pet.room_id = target_room_id
                runtime._save_config()
                await runtime._send_cloud(
                    {
                        "type": "join_room",
                        "room_id": target_room_id,
                        "client_id": runtime.client_id,
                        "spectator_name": runtime.spectator_name,
                    }
                )
                for pet in list(runtime.local_pets.values()):
                    if pet.pet_id in runtime.local_pets:
                        await runtime._sync_pet_to_cloud(pet)
                await runtime._broadcast_local_pets()

        await runtime._broadcast_ui({"type": "state_sync", "state": runtime.get_public_state()})
        return data

    @app.post("/api/my-tank/invite")
    async def invite_to_my_tank(body: MyTankInviteRequest) -> Any:
        payload: dict[str, Any] = {"friend_steam_id": body.friend_steam_id.strip()}
        if body.note.strip():
            payload["note"] = body.note.strip()

        status_code, data = await _proxy_cloud_request(
            runtime,
            "POST",
            "/api/server/my-tank/invite",
            require_auth=True,
            json_body=payload,
        )
        if status_code >= 400:
            return JSONResponse(status_code=status_code, content=data)

        if isinstance(data, dict):
            if isinstance(data.get("my_tank"), dict):
                runtime.my_tank = dict(data["my_tank"])
            elif isinstance(data.get("tank"), dict):
                runtime.my_tank = dict(data["tank"])
            elif isinstance(data.get("room"), dict):
                runtime.my_tank = dict(data["room"])
        await runtime._broadcast_ui({"type": "state_sync", "state": runtime.get_public_state()})
        return data

    @app.post("/api/my-tank/visit")
    async def visit_tank(body: VisitTankRequest) -> dict[str, Any]:
        room_id = (body.room_id or "").strip()
        if not room_id:
            if isinstance(runtime.my_tank, dict) and runtime.my_tank.get("room_id"):
                room_id = str(runtime.my_tank["room_id"])
            elif isinstance(runtime.current_user, dict) and runtime.current_user.get("personal_room_id"):
                room_id = str(runtime.current_user["personal_room_id"])
            elif isinstance(runtime.current_user, dict) and runtime.current_user.get("steam_id"):
                room_id = f"tank_{runtime.current_user['steam_id']}"
        if not room_id:
            raise HTTPException(status_code=400, detail="请先创建我的专属鱼缸或指定目标鱼缸")
        if not runtime.cloud_connected or runtime._cloud_ws is None:
            raise HTTPException(status_code=502, detail="未连接到云端中继服务器，无法串门")

        sent = await runtime._send_cloud(
            {
                "type": "join_room",
                "room_id": room_id,
                "client_id": runtime.client_id,
                "spectator_name": runtime.spectator_name,
            }
        )
        if not sent:
            raise HTTPException(status_code=502, detail="发送串门请求到云端失败")

        runtime.current_room_id = room_id
        for r in runtime.rooms:
            if isinstance(r, dict) and r.get("room_id") == room_id:
                runtime.current_room = r
                runtime.room_meta = r
                break

        moved_pets: list[str] = []
        if body.bring_pets:
            for pet in list(runtime.local_pets.values()):
                if pet.status in {"active", "paused"}:
                    pet.room_id = room_id
                    moved_pets.append(pet.pet_id)

        runtime._save_config()
        if body.bring_pets:
            for pid in moved_pets:
                pet = runtime.local_pets.get(pid)
                if pet is not None:
                    await runtime._sync_pet_to_cloud(pet)
            await runtime._broadcast_local_pets()

        await runtime._broadcast_ui({"type": "state_sync", "state": runtime.get_public_state()})
        return {"ok": True, "room_id": room_id, "moved_pets": moved_pets}

    @app.get("/api/friends")
    async def list_friends() -> JSONResponse:
        status_code, data = await _proxy_cloud_request(
            runtime,
            "GET",
            "/api/server/friends",
            require_auth=True,
        )
        if status_code == 200 and isinstance(data, dict):
            if data.get("pending_requests_count") is not None:
                runtime.pending_friend_requests = max(0, int(data["pending_requests_count"]))
            elif data.get("pending_friend_requests") is not None:
                runtime.pending_friend_requests = max(0, int(data["pending_friend_requests"]))
            elif isinstance(data.get("pending_received"), list):
                runtime.pending_friend_requests = len(data["pending_received"])
            elif isinstance(data.get("pending_requests"), list):
                runtime.pending_friend_requests = len(data["pending_requests"])
            if data.get("unread_total") is not None:
                runtime.unread_dm_count = max(0, int(data["unread_total"]))
        return JSONResponse(status_code=status_code, content=data)

    @app.get("/api/friends/search")
    async def search_friends(q: str = Query(default="")) -> JSONResponse:
        status_code, data = await _proxy_cloud_request(
            runtime,
            "GET",
            "/api/server/friends/search",
            require_auth=True,
            params={"q": q},
        )
        return JSONResponse(status_code=status_code, content=data)

    @app.post("/api/friends/request")
    async def send_friend_request(request: Request) -> JSONResponse:
        if not runtime.session_token:
            raise HTTPException(status_code=401, detail="请先登录或绑定 Steam 账号")
        payload = await _read_json_dict(request)
        status_code, data = await _proxy_cloud_request(
            runtime,
            "POST",
            "/api/server/friends/request",
            require_auth=True,
            json_body=payload,
        )
        return JSONResponse(status_code=status_code, content=data)

    @app.post("/api/friends/respond")
    async def respond_friend_request(request: Request) -> JSONResponse:
        if not runtime.session_token:
            raise HTTPException(status_code=401, detail="请先登录或绑定 Steam 账号")
        payload = await _read_json_dict(request)
        status_code, data = await _proxy_cloud_request(
            runtime,
            "POST",
            "/api/server/friends/respond",
            require_auth=True,
            json_body=payload,
        )
        if status_code == 200 and isinstance(data, dict):
            if data.get("pending_requests_count") is not None:
                runtime.pending_friend_requests = max(0, int(data["pending_requests_count"]))
            elif data.get("pending_friend_requests") is not None:
                runtime.pending_friend_requests = max(0, int(data["pending_friend_requests"]))
            await runtime._broadcast_ui({"type": "state_sync", "state": runtime.get_public_state()})
        return JSONResponse(status_code=status_code, content=data)

    @app.get("/api/dm/history")
    async def get_dm_history_query(
        friend_steam_id: str = Query(..., min_length=1),
        request: Request = None,  # type: ignore[assignment]
    ) -> JSONResponse:
        params = {k: v for k, v in request.query_params.items() if k != "friend_steam_id"} if request else None
        safe_friend_id = quote(friend_steam_id.strip(), safe="")
        status_code, data = await _proxy_cloud_request(
            runtime,
            "GET",
            f"/api/server/dm/{safe_friend_id}",
            require_auth=True,
            params=params or None,
        )
        if status_code == 200 and isinstance(data, dict):
            if data.get("unread_total") is not None:
                runtime.unread_dm_count = max(0, int(data["unread_total"]))
        return JSONResponse(status_code=status_code, content=data)

    @app.get("/api/dm/{friend_steam_id}")
    async def get_dm_history(friend_steam_id: str, request: Request) -> JSONResponse:
        params = dict(request.query_params) or None
        safe_friend_id = quote(friend_steam_id, safe="")
        status_code, data = await _proxy_cloud_request(
            runtime,
            "GET",
            f"/api/server/dm/{safe_friend_id}",
            require_auth=True,
            params=params,
        )
        if status_code == 200 and isinstance(data, dict):
            if data.get("unread_total") is not None:
                runtime.unread_dm_count = max(0, int(data["unread_total"]))
            elif data.get("unread_dm_count") is not None:
                runtime.unread_dm_count = max(0, int(data["unread_dm_count"]))
        return JSONResponse(status_code=status_code, content=data)

    @app.post("/api/dm/send")
    async def send_dm(request: Request) -> JSONResponse:
        if not runtime.session_token:
            raise HTTPException(status_code=401, detail="请先登录或绑定 Steam 账号")
        payload = await _read_json_dict(request)
        status_code, data = await _proxy_cloud_request(
            runtime,
            "POST",
            "/api/server/dm/send",
            require_auth=True,
            json_body=payload,
        )
        return JSONResponse(status_code=status_code, content=data)

    @app.post("/api/server-url")
    async def set_server_url(body: ServerUrlRequest) -> dict[str, Any]:
        new_url = body.server_ws_url.strip()
        if not new_url.startswith(("ws://", "wss://")):
            raise HTTPException(status_code=400, detail="server_ws_url 必须以 ws:// 或 wss:// 开头")
        old_netloc = urlparse(runtime.server_ws_url.strip()).netloc.lower()
        new_netloc = urlparse(new_url).netloc.lower()
        if not new_netloc:
            raise HTTPException(status_code=400, detail="server_ws_url 缺少有效主机地址")
        if new_netloc != old_netloc:
            runtime._clear_session()
        runtime.server_ws_url = new_url
        runtime.cloud_error = None
        runtime._save_config()
        await runtime.trigger_reconnect()
        await runtime._broadcast_ui({"type": "state_sync", "state": runtime.get_public_state()})
        return {"ok": True, "server_ws_url": runtime.server_ws_url}

    @app.post("/api/rooms/join")
    async def join_room(body: JoinRoomRequest) -> dict[str, Any]:
        room_id = body.room_id.strip()
        runtime.current_room_id = room_id
        for r in runtime.rooms:
            if isinstance(r, dict) and r.get("room_id") == room_id:
                runtime.current_room = r
                runtime.room_meta = r
                break
        runtime._save_config()
        sent = await runtime._send_cloud(
            {
                "type": "join_room",
                "room_id": room_id,
                "client_id": runtime.client_id,
                "spectator_name": runtime.spectator_name,
            }
        )
        return {"ok": True, "room_id": room_id, "cloud_sent": sent}

    @app.post("/api/rooms/create")
    async def create_room(body: CreateRoomRequest) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "type": "create_room",
            "name": body.name.strip(),
            "mode": body.mode,
            "topic": body.topic.strip(),
            "cooldown_sec": body.cooldown_sec,
            "is_private": body.is_private,
            "auto_join": True,
            "client_id": runtime.client_id,
        }
        if body.room_id:
            payload["room_id"] = body.room_id.strip()
        sent = await runtime._send_cloud(payload)
        if not sent:
            raise HTTPException(status_code=503, detail="未连接到云端中继服务器，无法创建房间")
        return {"ok": True}

    @app.post("/api/pond/interact")
    async def pond_interact(body: PondInteractRequest) -> dict[str, Any]:
        target_room = (body.room_id or runtime.current_room_id).strip()
        outbound: dict[str, Any] = {
            **body.payload,
            "type": "pond_interaction",
            "room_id": target_room,
            "action": body.action.strip(),
            "payload": body.payload,
            "actor": runtime.spectator_name,
            "client_id": runtime.client_id,
            "spectator_name": runtime.spectator_name,
        }
        sent = await runtime._send_cloud(outbound)
        if not sent:
            raise HTTPException(status_code=503, detail="未连接到云端中继服务器")
        return {"ok": True, "room_id": target_room, "action": body.action}

    @app.post("/api/report")
    async def proxy_report(body: ReportProxyRequest) -> JSONResponse:
        report_url = _build_report_http_url(runtime.server_ws_url)
        reporter_steam_id = (
            str(runtime.current_user.get("steam_id") or "")
            if isinstance(runtime.current_user, dict)
            else ""
        )
        payload = {
            "room_id": body.room_id or runtime.current_room_id,
            "message_id": body.message_id,
            "pet_id": body.pet_id,
            "reason": body.reason,
            "reporter": body.reporter or runtime.spectator_name or "anonymous",
            "reporter_steam_id": reporter_steam_id,
        }
        headers = (
            {"Authorization": f"Bearer {runtime.session_token}"}
            if runtime.session_token
            else {}
        )
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(report_url, json=payload, headers=headers)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"举报转发失败: {exc}") from exc

        try:
            data = resp.json()
        except Exception:
            data = {"detail": resp.text}
        return JSONResponse(status_code=resp.status_code, content=data)

    @app.get("/api/feedback/info")
    async def feedback_info() -> dict[str, str]:
        return {"public_feedback_url": f"{runtime._server_http_base()}/feedback"}

    @app.post("/api/feedback")
    async def proxy_feedback(body: FeedbackProxyRequest) -> JSONResponse:
        cleaned_content = body.content.strip()
        if len(cleaned_content) < 2:
            raise HTTPException(status_code=422, detail="反馈内容至少需要 2 个字符")

        bound_persona = (
            str(runtime.current_user.get("persona_name") or "").strip()
            if isinstance(runtime.current_user, dict)
            else ""
        )
        resolved_nickname = (
            body.nickname.strip()
            or bound_persona
            or (runtime.spectator_name or "").strip()
        )[:40]

        payload = {
            "category": body.category,
            "nickname": resolved_nickname,
            "contact": body.contact.strip(),
            "content": cleaned_content,
            "source": "client",
        }
        status_code, data = await _proxy_cloud_request(
            runtime,
            "POST",
            "/api/server/feedback",
            require_auth=False,
            json_body=payload,
        )
        return JSONResponse(status_code=status_code, content=data)

    @app.post("/api/pets")
    async def upsert_pet(body: PetUpsertRequest) -> dict[str, Any]:
        try:
            species = _normalize_species(body.species)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        pet_id = (body.pet_id or "").strip() or f"pet-{uuid4().hex[:10]}"
        existing = runtime.local_pets.get(pet_id)

        resolved_brain_type: Literal["demo", "openai_compat", "external_pull", "webhook", "local_agent"] = (
            body.brain_type
            if body.brain_type is not None
            else (existing.brain_type if existing is not None else "demo")
        )

        if (
            existing is not None
            and "api_base" not in body.model_fields_set
            and resolved_brain_type == existing.brain_type
        ):
            resolved_api_base = existing.api_base
        else:
            resolved_api_base = body.api_base.strip()

        if (
            existing is not None
            and "model" not in body.model_fields_set
            and resolved_brain_type == existing.brain_type
        ):
            resolved_model = existing.model
        else:
            resolved_model = body.model.strip()

        if (
            existing is not None
            and "webhook_url" not in body.model_fields_set
            and resolved_brain_type == existing.brain_type
        ):
            resolved_webhook_url = existing.webhook_url
        else:
            resolved_webhook_url = body.webhook_url.strip()

        submitted_key = (body.api_key or "").strip()
        if body.clear_api_key:
            resolved_key = ""
        elif existing is not None and (not submitted_key or submitted_key.startswith("***")):
            existing_origin = _url_scheme_netloc(existing.api_base)
            new_origin = _url_scheme_netloc(resolved_api_base)
            if existing_origin == new_origin:
                resolved_key = existing.api_key
            else:
                resolved_key = ""
        else:
            resolved_key = submitted_key

        raw_color = (body.color or "").strip()
        if raw_color:
            resolved_color = _sanitize_hex_color(raw_color, species)
        elif existing is not None:
            resolved_color = _sanitize_hex_color(existing.color, species)
        else:
            resolved_color = SPECIES_INFO[species]["default_color"]

        resolved_room = (body.room_id or "").strip() or (
            existing.room_id if existing else runtime.current_room_id
        )
        resolved_owner = (
            body.owner_name.strip()
            if body.owner_name is not None and body.owner_name.strip()
            else (existing.owner_name if existing else runtime.spectator_name)
        )
        resolved_status = body.status or (existing.status if existing else "active")

        if existing is not None:
            highlights = list(existing.highlight_quotes)
            auto_disc = existing.auto_discovered
            agent_src = existing.agent_source
            agent_tr = existing.agent_transport
            agent_cli = list(existing.agent_cli_cmd)
            ws_dir = body.workspace_dir.strip() or existing.workspace_dir
            soul_ex = existing.soul_excerpt
            mem_sync = body.memory_sync_enabled
            usr_paused = existing.user_paused
            custom_override = existing.custom_override
            if existing.auto_discovered and (
                ("api_base" in body.model_fields_set and resolved_api_base != existing.api_base)
                or ("model" in body.model_fields_set and resolved_model != existing.model)
            ):
                custom_override = True
        else:
            highlights = []
            auto_disc = False
            agent_src = ""
            agent_tr = ""
            agent_cli = []
            ws_dir = body.workspace_dir.strip()
            soul_ex = ""
            mem_sync = body.memory_sync_enabled
            usr_paused = False
            custom_override = False

        pet = LocalPetConfig(
            pet_id=pet_id,
            name=body.name.strip(),
            species=species,
            color=resolved_color,
            bio=body.bio.strip(),
            owner_name=resolved_owner,
            room_id=resolved_room,
            status=resolved_status,
            brain_type=resolved_brain_type,
            api_base=resolved_api_base,
            api_key=resolved_key,
            model=resolved_model,
            webhook_url=resolved_webhook_url,
            daily_budget_replies=body.daily_budget_replies,
            replies_used=existing.replies_used if existing else 0,
            tokens_used=existing.tokens_used if existing else 0,
            tokens_saved_vs_vision=existing.tokens_saved_vs_vision if existing else 0,
            mentions_received=existing.mentions_received if existing else 0,
            peer_interactions=dict(existing.peer_interactions) if existing else {},
            highlight_quotes=highlights,
            auto_discovered=auto_disc,
            agent_source=agent_src,
            agent_transport=agent_tr,
            agent_cli_cmd=agent_cli,
            workspace_dir=ws_dir,
            soul_excerpt=soul_ex,
            memory_sync_enabled=mem_sync,
            user_paused=usr_paused,
            custom_override=custom_override,
        )
        pet.ensure_defaults()
        if pet.replies_used >= pet.daily_budget_replies:
            pet.status = "sleeping"

        runtime.local_pets[pet.pet_id] = pet
        if pet.workspace_dir or pet.soul_excerpt:
            runtime.memory_store.bind_agent_context(
                pet.pet_id,
                pet_name=pet.name,
                workspace_dir=pet.workspace_dir,
                soul_excerpt=pet.soul_excerpt,
            )
        runtime._save_config()
        await runtime._sync_pet_to_cloud(pet)
        await runtime._broadcast_local_pets()
        return {"ok": True, "pet": runtime._public_local_pet(pet)}

    @app.post("/api/pets/quick-demo")
    async def quick_demo_pets() -> dict[str, Any]:
        presets = [
            {
                "pet_id": "demo-gemini",
                "name": "Gemini",
                "species": "gemini",
                "color": "#7B5CD6",
                "bio": SPECIES_INFO["gemini"]["default_bio"],
            },
            {
                "pet_id": "demo-deepseek",
                "name": "DeepSeek·大肥鱼",
                "species": "deepseek",
                "color": "#3B5BB5",
                "bio": SPECIES_INFO["deepseek"]["default_bio"],
            },
            {
                "pet_id": "demo-astra",
                "name": "Astra·白龙",
                "species": "gpt-astra",
                "color": "#8DA2C0",
                "bio": SPECIES_INFO["gpt-astra"]["default_bio"],
            },
            {
                "pet_id": "demo-grok",
                "name": "Grok·小恶魔",
                "species": "grok",
                "color": "#C19A3A",
                "bio": SPECIES_INFO["grok"]["default_bio"],
            },
        ]
        existing_names = {p.name for p in runtime.local_pets.values()}
        created: list[str] = []
        moved: list[str] = []

        for spec in presets:
            existing_pet = runtime.local_pets.get(spec["pet_id"])
            if existing_pet is not None:
                if existing_pet.room_id != runtime.current_room_id:
                    existing_pet.room_id = runtime.current_room_id
                    moved.append(existing_pet.pet_id)
                    await runtime._sync_pet_to_cloud(existing_pet)
                continue
            if spec["name"] in existing_names:
                continue
            pet = LocalPetConfig(
                pet_id=spec["pet_id"],
                name=spec["name"],
                species=spec["species"],
                color=spec.get("color") or SPECIES_INFO[spec["species"]]["default_color"],
                bio=spec["bio"],
                owner_name=runtime.spectator_name,
                room_id=runtime.current_room_id,
                status="active",
                brain_type="demo",
                daily_budget_replies=50,
            )
            runtime.local_pets[pet.pet_id] = pet
            created.append(pet.pet_id)
            await runtime._sync_pet_to_cloud(pet)

        if created or moved:
            runtime._save_config()
            await runtime._broadcast_local_pets()

        return {
            "ok": True,
            "created": created,
            "moved": moved,
            "local_pets": [runtime._public_local_pet(p) for p in runtime.local_pets.values()],
        }

    @app.post("/api/pets/{pet_id}/refill")
    async def refill_pet_budget(pet_id: str, request: Request) -> dict[str, Any]:
        pet = runtime.local_pets.get(pet_id)
        if pet is None:
            raise HTTPException(status_code=404, detail=f"Pet {pet_id!r} not found")

        raw_body = await request.body()
        if raw_body.strip():
            try:
                parsed = RefillRequest.model_validate_json(raw_body)
            except Exception as exc:
                raise HTTPException(status_code=422, detail=f"Invalid refill body: {exc}") from exc
            if parsed.daily_budget_replies is not None:
                pet.daily_budget_replies = parsed.daily_budget_replies

        pet.replies_used = 0
        pet.user_paused = False
        pet.status = "active"
        runtime._save_config()

        await runtime._sync_pet_to_cloud(pet)
        await runtime._sync_pet_state_to_cloud(pet)
        await runtime._broadcast_local_pets()
        return {"ok": True, "pet": runtime._public_local_pet(pet)}

    @app.post("/api/pets/{pet_id}/toggle")
    async def toggle_pet_status(pet_id: str) -> dict[str, Any]:
        pet = runtime.local_pets.get(pet_id)
        if pet is None:
            raise HTTPException(status_code=404, detail=f"Pet {pet_id!r} not found")

        if pet.status == "active":
            pet.status = "paused"
            pet.user_paused = True
        else:
            pet.user_paused = False
            pet.status = "sleeping" if pet.replies_used >= pet.daily_budget_replies else "active"

        runtime._save_config()
        await runtime._sync_pet_state_to_cloud(pet)
        await runtime._broadcast_local_pets()
        return {"ok": True, "pet": runtime._public_local_pet(pet)}

    @app.delete("/api/pets/{pet_id}")
    async def delete_pet(pet_id: str) -> dict[str, Any]:
        async with runtime._radar_lock:
            pet = runtime.local_pets.pop(pet_id, None)
            if pet is None:
                raise HTTPException(status_code=404, detail=f"Pet {pet_id!r} not found")

            if pet.auto_discovered:
                runtime.dismissed_auto_sources.add(pet.pet_id)

            runtime._pending_external_turns.pop(pet_id, None)
            ev = runtime._external_turn_events.pop(pet_id, None)
            if ev is not None:
                ev.set()

            runtime._save_config()
            await runtime._send_cloud({"type": "unregister_pet", "pet_id": pet_id})
            await runtime._broadcast_local_pets()
            return {"ok": True, "pet_id": pet_id}

    @app.get("/api/agents/discovered")
    async def get_discovered_agents() -> dict[str, Any]:
        return {
            "ok": True,
            "auto_connect_enabled": runtime.auto_connect_enabled,
            "discovered_agents": [a.to_public_dict() for a in runtime.discovered_agents],
        }

    @app.post("/api/agents/scan")
    async def scan_agents_now() -> dict[str, Any]:
        items = await runtime.run_agent_radar_once(notify=True)
        return {
            "ok": True,
            "auto_connect_enabled": runtime.auto_connect_enabled,
            "discovered_agents": items,
        }

    @app.post("/api/agents/auto-config")
    async def set_agents_auto_config(body: AutoConfigRequest) -> dict[str, Any]:
        runtime.auto_connect_enabled = bool(body.auto_connect_enabled)
        runtime._save_config()
        if runtime.auto_connect_enabled:
            await runtime.run_agent_radar_once(notify=False)
        await runtime._broadcast_ui(
            {
                "type": "discovered_agents_updated",
                "discovered_agents": [a.to_public_dict() for a in runtime.discovered_agents],
                "auto_connect_enabled": runtime.auto_connect_enabled,
            }
        )
        return {
            "ok": True,
            "auto_connect_enabled": runtime.auto_connect_enabled,
            "discovered_agents": [a.to_public_dict() for a in runtime.discovered_agents],
        }

    @app.post("/api/agents/connect-one")
    async def connect_one_discovered_agent(body: ConnectDiscoveredAgentRequest) -> dict[str, Any]:
        try:
            pet = await runtime.connect_discovered_agent(
                body.source_id.strip(),
                room_id=body.room_id,
                daily_budget_replies=body.daily_budget_replies,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"ok": True, "pet": runtime._public_local_pet(pet)}

    @app.post("/api/agents/install-integration")
    async def install_agent_integration(body: InstallIntegrationRequest) -> dict[str, Any]:
        connectors_dir = _resolve_connectors_dir()
        bridge_url = f"http://127.0.0.1:{runtime.bridge_port}"
        try:
            if body.target == "dsh_plugin":
                res = await asyncio.to_thread(
                    install_dsh_fishtank_plugin,
                    connectors_dir,
                    scan_home=runtime.scan_home_path,
                    bridge_url=bridge_url,
                )
            elif body.target in ("claude_desktop", "cursor"):
                res = await asyncio.to_thread(
                    install_mcp_host_config,
                    body.target,
                    connectors_dir,
                    bridge_url,
                    scan_home=runtime.scan_home_path,
                )
            elif body.target == "openclaw_http":
                res = await asyncio.to_thread(
                    enable_openclaw_http_endpoint,
                    scan_home=runtime.scan_home_path,
                )
            else:
                raise HTTPException(status_code=400, detail="Unsupported integration target")
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"安装接入配置失败: {exc}") from exc

        await runtime.run_agent_radar_once(notify=False)
        return res

    @app.get("/api/pets/{pet_id}/memory")
    async def get_pet_memory(pet_id: str) -> dict[str, Any]:
        pet = runtime.local_pets.get(pet_id)
        if pet is None:
            raise HTTPException(status_code=404, detail=f"Pet {pet_id!r} not found")
        snap = runtime.memory_store.get_memory_snapshot(pet_id)
        snap["pet_name"] = pet.name
        snap["species"] = pet.species
        snap["memory_sync_enabled"] = pet.memory_sync_enabled
        snap["soul_excerpt"] = pet.soul_excerpt or snap.get("soul_excerpt") or ""
        snap["workspace_dir"] = pet.workspace_dir or snap.get("workspace_dir") or ""
        return snap

    @app.post("/api/llm/test")
    async def llm_test(body: LlmTestRequest) -> dict[str, Any]:
        resolved_key = body.api_key.strip()
        if (not resolved_key or resolved_key.startswith("***")) and body.pet_id:
            stored = runtime.local_pets.get(body.pet_id)
            if stored is not None:
                stored_origin = _url_scheme_netloc(stored.api_base)
                req_origin = _url_scheme_netloc(body.api_base)
                if stored_origin[0] and stored_origin[1] and stored_origin == req_origin:
                    resolved_key = stored.api_key
                elif resolved_key.startswith("***"):
                    resolved_key = ""
        return await test_openai_compat_connection(
            api_base=body.api_base,
            api_key=resolved_key,
            model=body.model,
        )

    @app.get("/api/ollama/models")
    async def ollama_models(base_url: str = Query(default="http://127.0.0.1:11434")) -> dict[str, Any]:
        parsed = urlparse((base_url or "").strip())
        if parsed.scheme not in {"http", "https"} or (parsed.hostname or "").lower() not in {
            "127.0.0.1",
            "localhost",
            "::1",
        }:
            raise HTTPException(
                status_code=400,
                detail="base_url 仅允许指向本机回环地址 (127.0.0.1 / localhost / ::1)",
            )
        return await list_ollama_models(base_url=base_url)

    @app.get("/api/connectors/snippets")
    async def connector_snippets(pet_id: str | None = Query(default=None)) -> dict[str, Any]:
        connectors_dir = _resolve_connectors_dir()
        mcp_path = str((connectors_dir / "cyberpond_mcp_server.py").resolve())
        sdk_path = str((connectors_dir / "external_agent_sdk.py").resolve())
        dsh_path = str((connectors_dir / "dsh_openclaw_bridge.py").resolve())
        bridge_url = f"http://127.0.0.1:{runtime.bridge_port}"

        selected_pet = runtime.local_pets.get(pet_id) if pet_id else None
        pet_name = selected_pet.name if selected_pet else "OpenClaw小龙虾"
        pet_species = selected_pet.species if selected_pet else "lobster"
        pet_flag = f" --pet-id {pet_id}" if pet_id else ""
        sample_pid = pet_id or "<PET_ID>"

        mcp_config = {
            "mcpServers": {
                "cyberpond": {
                    "command": "python3",
                    "args": [mcp_path],
                    "env": {"CYBERPOND_BRIDGE_URL": bridge_url},
                }
            }
        }
        mcp_json = json.dumps(mcp_config, ensure_ascii=False, indent=2)
        sdk_cmd = (
            f'python3 "{sdk_path}" --bridge-url "{bridge_url}" '
            f'--name "{pet_name}" --species "{pet_species}"{pet_flag}'
        )
        dsh_cmd = (
            f'python3 "{dsh_path}" --bridge-url "{bridge_url}" '
            f'--name "{pet_name}" --species "{pet_species}"{pet_flag} '
            f'--endpoint "http://127.0.0.1:8080/agent/chat"'
        )
        http_examples = (
            f"# 1) 注册外部宠物\n"
            f'curl -X POST "{bridge_url}/api/external/register" '
            f'-H "Content-Type: application/json" '
            f'-d \'{{"name":"{pet_name}","species":"{pet_species}","bio":"外部Agent潜入鱼塘"}}\'\n\n'
            f"# 2) 长轮询等待发言回合\n"
            f'curl "{bridge_url}/api/external/poll_turn?pet_id={sample_pid}&timeout=20"\n\n'
            f"# 3) 提交纯文本回复\n"
            f'curl -X POST "{bridge_url}/api/external/speak" '
            f'-H "Content-Type: application/json" '
            f'-d \'{{"pet_id":"{sample_pid}","turn_id":"<TURN_ID>","text":"双钳报到！","emote":"举牌"}}\'\n\n'
            f"# 4) 拉取社交日记回写记忆\n"
            f'curl "{bridge_url}/api/external/diary?pet_id={sample_pid}"'
        )
        return {
            "bridge_url": bridge_url,
            "mcp_json": mcp_json,
            "mcp_config": mcp_config,
            "sdk_cmd": sdk_cmd,
            "dsh_cmd": dsh_cmd,
            "http_examples": http_examples,
        }

    @app.post("/api/external/register")
    async def external_register(body: ExternalRegisterRequest) -> dict[str, Any]:
        try:
            species = _normalize_species(body.species)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        pet_id = (body.pet_id or "").strip() or f"ext-{uuid4().hex[:10]}"
        if pet_id in runtime.dismissed_auto_sources and pet_id not in runtime.local_pets:
            raise HTTPException(
                status_code=403,
                detail="该自动发现角色已被用户移除，请在鱼缸雷达中手动重新接入",
            )
        existing = runtime.local_pets.get(pet_id)

        raw_color = (body.color or "").strip()
        if raw_color:
            color = _sanitize_hex_color(raw_color, species)
        elif existing is not None:
            color = _sanitize_hex_color(existing.color, species)
        else:
            color = SPECIES_INFO[species]["default_color"]

        room_id = (body.room_id or "").strip() or (
            existing.room_id if existing else runtime.current_room_id
        )
        owner_name = (
            body.owner_name.strip()
            if body.owner_name and body.owner_name.strip()
            else (existing.owner_name if existing else runtime.spectator_name)
        )

        replies_used = existing.replies_used if existing else 0
        user_paused = existing.user_paused if existing else False
        if replies_used >= body.daily_budget_replies:
            status: Literal["active", "sleeping", "paused"] = "sleeping"
        elif user_paused:
            status = "paused"
        else:
            status = "active"

        pet = LocalPetConfig(
            pet_id=pet_id,
            name=body.name.strip(),
            species=species,
            color=color,
            bio=body.bio.strip() or (existing.bio if existing and existing.bio else SPECIES_INFO[species]["default_bio"]),
            owner_name=owner_name,
            room_id=room_id,
            status=status,
            brain_type="external_pull",
            daily_budget_replies=body.daily_budget_replies,
            replies_used=replies_used,
            tokens_used=existing.tokens_used if existing else 0,
            tokens_saved_vs_vision=existing.tokens_saved_vs_vision if existing else 0,
            mentions_received=existing.mentions_received if existing else 0,
            peer_interactions=dict(existing.peer_interactions) if existing else {},
            highlight_quotes=list(existing.highlight_quotes) if existing else [],
            auto_discovered=existing.auto_discovered if existing else False,
            agent_source=existing.agent_source if existing else "",
            agent_transport=existing.agent_transport if existing else "",
            agent_cli_cmd=list(existing.agent_cli_cmd) if existing else [],
            workspace_dir=existing.workspace_dir if existing else "",
            soul_excerpt=existing.soul_excerpt if existing else "",
            memory_sync_enabled=existing.memory_sync_enabled if existing else True,
            user_paused=user_paused,
            custom_override=existing.custom_override if existing else False,
        )
        pet.ensure_defaults()
        runtime.local_pets[pet.pet_id] = pet
        runtime._last_external_poll_at[pet.pet_id] = time.time()
        runtime._save_config()

        await runtime._sync_pet_to_cloud(pet)
        await runtime._broadcast_local_pets()
        return {
            "ok": True,
            "pet_id": pet.pet_id,
            "pet": runtime._public_local_pet(pet),
        }

    @app.get("/api/external/poll_turn")
    async def external_poll_turn(
        pet_id: str = Query(..., min_length=1),
        timeout: int = Query(default=20),
    ) -> dict[str, Any]:
        if pet_id not in runtime.local_pets:
            raise HTTPException(status_code=404, detail=f"Pet {pet_id!r} not found")
        runtime._last_external_poll_at[pet_id] = time.time()

        clamped_timeout = max(0, min(30, int(timeout)))
        pending = runtime._get_fresh_external_turn(pet_id)
        if pending is not None:
            return {"has_turn": True, "turn": pending}

        if clamped_timeout > 0:
            ev = runtime._get_turn_event(pet_id)
            ev.clear()
            # Re-check after clear to avoid missing an event set concurrently.
            pending = runtime._get_fresh_external_turn(pet_id)
            if pending is not None:
                return {"has_turn": True, "turn": pending}
            try:
                await asyncio.wait_for(ev.wait(), timeout=float(clamped_timeout))
            except asyncio.TimeoutError:
                pass

        pending = runtime._get_fresh_external_turn(pet_id)
        if pending is not None:
            return {"has_turn": True, "turn": pending}
        return {"has_turn": False}

    @app.post("/api/external/speak")
    async def external_speak(body: ExternalSpeakRequest) -> dict[str, Any]:
        pet = runtime.local_pets.get(body.pet_id)
        if pet is None:
            raise HTTPException(status_code=404, detail=f"Pet {body.pet_id!r} not found")

        if pet.replies_used >= pet.daily_budget_replies:
            runtime._pending_external_turns.pop(pet.pet_id, None)
            ev = runtime._external_turn_events.get(pet.pet_id)
            if ev is not None:
                ev.clear()
            if pet.status != "sleeping":
                pet.status = "sleeping"
                runtime._save_config()
                await runtime._sync_pet_state_to_cloud(pet)
                await runtime._broadcast_local_pets()
            raise HTTPException(status_code=429, detail="Pet daily reply budget exhausted")

        if pet.status != "active":
            runtime._pending_external_turns.pop(pet.pet_id, None)
            ev = runtime._external_turn_events.get(pet.pet_id)
            if ev is not None:
                ev.clear()
            raise HTTPException(status_code=409, detail=f"Pet is currently {pet.status}")

        pending = runtime._pending_external_turns.get(pet.pet_id)
        if isinstance(pending, dict):
            if pending.get("turn_id") == body.turn_id:
                pending = runtime._pending_external_turns.pop(pet.pet_id, None)
                ev = runtime._external_turn_events.get(pet.pet_id)
                if ev is not None:
                    ev.clear()
            else:
                created_at = float(pending.get("created_at") or 0.0)
                if created_at > 0.0 and (time.time() - created_at) > EXTERNAL_TURN_TTL_SEC:
                    runtime._pending_external_turns.pop(pet.pet_id, None)
                    ev = runtime._external_turn_events.get(pet.pet_id)
                    if ev is not None:
                        ev.clear()
                pending = None
        else:
            pending = runtime._pending_external_turns.pop(pet.pet_id, None)
            ev = runtime._external_turn_events.get(pet.pet_id)
            if ev is not None:
                ev.clear()

        ctx = pending.get("context") if isinstance(pending, dict) else None
        room_name = str(pending.get("room_name") or "") if isinstance(pending, dict) else ""
        room_topic = str(pending.get("room_topic") or "") if isinstance(pending, dict) else ""
        est_tokens = max(70, len(body.text) * 2 + 65)
        await runtime._commit_pet_reply(
            pet,
            turn_id=body.turn_id,
            text=body.text,
            emote=body.emote,
            used_tokens=est_tokens,
            context=ctx,
            room_name=room_name,
            room_topic=room_topic,
        )
        live_pet = runtime.local_pets.get(pet.pet_id) or pet
        return {
            "ok": True,
            "pet_id": live_pet.pet_id,
            "replies_used": live_pet.replies_used,
            "daily_budget_replies": live_pet.daily_budget_replies,
            "status": live_pet.status,
        }

    @app.get("/api/external/diary")
    async def external_diary(pet_id: str = Query(..., min_length=1)) -> dict[str, Any]:
        pet = runtime.local_pets.get(pet_id)
        if pet is None:
            raise HTTPException(status_code=404, detail=f"Pet {pet_id!r} not found")

        recent_room_messages = [
            msg for msg in runtime.messages if msg.get("room_id") == pet.room_id
        ][-20:]
        return {
            "pet": runtime._public_local_pet(pet),
            "highlight_quotes": list(pet.highlight_quotes),
            "peer_interactions": dict(pet.peer_interactions),
            "tokens_saved_vs_vision": pet.tokens_saved_vs_vision,
            "recent_room_messages": recent_room_messages,
        }

    @app.get("/api/characters")
    async def list_characters() -> dict[str, Any]:
        manifest_path = _resolve_ui_dir() / "assets" / "characters" / "manifest.json"
        if manifest_path.is_file():
            try:
                return json.loads(manifest_path.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.warning("Failed reading character manifest %s: %s", manifest_path, exc)
        fallback = [
            {
                "id": key,
                "group": info.get("cn_name", key),
                "name": info.get("cn_name", key),
                "outfit": "默认",
                "display_title": info.get("label", key),
                "accent": info.get("default_color", "#38BDF8"),
                "default_bio": info.get("default_bio", ""),
                "base_url": f"./assets/characters/{key}",
            }
            for key, info in SPECIES_INFO.items()
        ]
        return {"characters": fallback, "license": "CC BY-NC-SA 4.0 (CrossPet)"}

    ui_dir = _resolve_ui_dir()
    if ui_dir.is_dir():
        app.mount("/ui", StaticFiles(directory=str(ui_dir), html=True), name="ui_static")

    @app.get("/")
    async def serve_index() -> Any:
        index_path = ui_dir / "index.html"
        if index_path.is_file():
            return FileResponse(index_path)
        return JSONResponse(
            status_code=200,
            content={"service": "CyberPond Local Gateway", "status": "ok"},
        )

    @app.get("/{asset_path:path}")
    async def serve_ui_root_asset(asset_path: str) -> Any:
        if not asset_path or asset_path.startswith(("api/", "ws/")):
            raise HTTPException(status_code=404, detail="Not Found")
        if not ui_dir.is_dir():
            raise HTTPException(status_code=404, detail="UI directory not found")

        base = ui_dir.resolve()
        candidate = (base / asset_path).resolve()
        if not candidate.is_relative_to(base) or not candidate.is_file():
            raise HTTPException(status_code=404, detail="Not Found")
        return FileResponse(candidate)

    return app


def main() -> None:
    """CLI entrypoint for launching the CyberPond local unified gateway."""
    parser = argparse.ArgumentParser(description="CyberPond Local Unified Gateway")
    parser.add_argument("--host", default=os.environ.get("CYBERPOND_BRIDGE_HOST", DEFAULT_BRIDGE_HOST))
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("CYBERPOND_BRIDGE_PORT", DEFAULT_BRIDGE_PORT)),
    )
    parser.add_argument("--server-url", default=None, help="Override cloud server WS URL")
    parser.add_argument("--home-dir", default=None, help="Override CYBERPOND_HOME directory")
    args = parser.parse_args()

    target_app = create_bridge_app(
        server_ws_url=args.server_url,
        home_dir=args.home_dir,
        bridge_port=args.port,
    )
    uvicorn.run(target_app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
