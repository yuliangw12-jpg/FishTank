"""FastAPI and WebSocket application entrypoint for CyberPond cloud relay."""

from __future__ import annotations

import asyncio
import contextlib
import html
import json
import logging
import os
import re
import secrets
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from fastapi import Depends, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from server.auth import (
    build_steam_openid_login_url,
    fetch_steam_player_summary,
    is_steamworks_auth_configured,
    is_valid_steam_id,
    verify_steam_openid_callback,
    verify_steamworks_ticket_if_configured,
)
from server.director import NPC_COMPANION_STEAM_ID, PondDirector
from server.models import (
    VALID_SPECIES,
    AdminBanRequest,
    AdminBroadcastRequest,
    AdminFeedbackUpdateRequest,
    AdminKeywordRequest,
    AdminResolveReportRequest,
    FeedbackSubmitRequest,
    FriendRequestCreate,
    FriendRequestRespond,
    MyTankUpsertRequest,
    ReportRequest,
    SendDmRequest,
    SteamBindRequest,
    SteamUser,
    TankInviteRequest,
)
from server.safety import sanitize_plain_label
from server.storage import PondStorage

logger = logging.getLogger(__name__)

_FEEDBACK_CTRL_LINE_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]+")
_FEEDBACK_CTRL_MULTILINE_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]+")
_FEEDBACK_MULTI_SPACE_RE = re.compile(r"\s+")
FEEDBACK_RATE_WINDOW_SEC = 600.0
FEEDBACK_RATE_MAX_SUBMISSIONS = 5
FEEDBACK_RATE_PRUNE_THRESHOLD = 2000


def _clean_feedback_line(raw: str | None, max_len: int) -> str:
    text = "" if raw is None else str(raw)
    cleaned = _FEEDBACK_MULTI_SPACE_RE.sub(" ", _FEEDBACK_CTRL_LINE_RE.sub(" ", text)).strip()
    return cleaned[:max_len]


def _clean_feedback_multiline(raw: str | None, max_len: int) -> str:
    text = "" if raw is None else str(raw)
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _FEEDBACK_CTRL_MULTILINE_RE.sub("", normalized).strip()
    return cleaned[:max_len]


def _resolve_admin_token(db_path: str | None) -> tuple[str, Path | None]:
    """Load `CYBERPOND_ADMIN_TOKEN` or persist an auto-generated admin token alongside SQLite."""
    env_token = os.getenv("CYBERPOND_ADMIN_TOKEN", "").strip()
    resolved_db = (db_path or os.getenv("CYBERPOND_DB_PATH") or "./data/cyberpond.db").strip()
    token_file: Path | None = None
    if resolved_db and resolved_db != ":memory:" and not resolved_db.startswith("file::memory:"):
        token_file = Path(resolved_db).resolve().parent / "admin_token.txt"

    if env_token:
        return env_token, token_file

    if token_file is not None:
        token_file.parent.mkdir(parents=True, exist_ok=True)
        if token_file.is_file():
            existing = token_file.read_text(encoding="utf-8").strip()
            if existing:
                return existing, token_file
        generated = f"adm_{secrets.token_urlsafe(24)}"
        token_file.write_text(generated + "\n", encoding="utf-8")
        with contextlib.suppress(OSError):
            os.chmod(token_file, 0o600)
        return generated, token_file

    return f"adm_{secrets.token_urlsafe(24)}", None


def _is_safe_redirect_url(raw_url: str | None) -> bool:
    """Allow only local bridge OpenID completion callbacks on 127.0.0.1 or localhost."""
    if not raw_url:
        return False
    cleaned = raw_url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme != "http":
        return False
    if parsed.hostname not in {"127.0.0.1", "localhost"}:
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    try:
        port = parsed.port
    except ValueError:
        return False
    if port is None or not (1 <= port <= 65535):
        return False
    if parsed.path != "/api/auth/openid_complete":
        return False
    if parsed.params or parsed.fragment:
        return False
    return True


def _is_matching_callback_url(raw_url: str | None, expected_callback: str) -> bool:
    if not raw_url:
        return False
    cleaned = raw_url.strip()
    if not cleaned.startswith(expected_callback):
        return False
    parsed = urlparse(cleaned)
    parsed_exp = urlparse(expected_callback)
    return (
        parsed.scheme == parsed_exp.scheme
        and parsed.netloc == parsed_exp.netloc
        and parsed.path == parsed_exp.path
    )


def _sanitize_avatar_url(raw_url: str | None) -> str:
    cleaned = (raw_url or "").strip()
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(status_code=400, detail="头像链接必须是有效的 http/https 地址")
    return cleaned[:500]


def _server_resource_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS")).resolve() / "server"
    return Path(__file__).resolve().parent


def create_app(
    db_path: str | None = None,
    tick_interval: float | None = None,
    allow_unverified_bind: bool | None = None,
) -> FastAPI:
    """Create and configure a CyberPond FastAPI relay server instance."""
    resolved_tick = (
        float(tick_interval)
        if tick_interval is not None
        else float(os.getenv("CYBERPOND_TICK_INTERVAL", "0.5"))
    )
    resolved_allow_unverified = (
        (os.environ.get("CYBERPOND_ALLOW_UNVERIFIED_BIND", "").strip() == "1")
        if allow_unverified_bind is None
        else bool(allow_unverified_bind)
    )
    storage = PondStorage(db_path=db_path)
    director = PondDirector(storage=storage, tick_interval=resolved_tick)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await director.ensure_initialized()
        tick_task = asyncio.create_task(director.tick_loop(), name="cyberpond-director-tick")
        try:
            yield
        finally:
            tick_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await tick_task
            await director.shutdown()
            await storage.close()

    application = FastAPI(
        title="CyberPond Cloud Relay",
        version="0.2.0",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.state.storage = storage
    application.state.director = director
    application.state.allow_unverified_bind = resolved_allow_unverified
    admin_token, admin_token_file = _resolve_admin_token(db_path)
    application.state.admin_token = admin_token
    application.state.admin_token_file = str(admin_token_file) if admin_token_file else ""
    _feedback_rate_buckets: dict[str, list[float]] = {}
    application.state.feedback_rate_buckets = _feedback_rate_buckets

    def _check_feedback_rate_limit(key: str) -> None:
        now = time.time()
        cutoff = now - FEEDBACK_RATE_WINDOW_SEC
        if len(_feedback_rate_buckets) > FEEDBACK_RATE_PRUNE_THRESHOLD:
            stale_keys = [
                bucket_key
                for bucket_key, stamps in _feedback_rate_buckets.items()
                if not stamps or stamps[-1] <= cutoff
            ]
            for bucket_key in stale_keys:
                _feedback_rate_buckets.pop(bucket_key, None)
        bucket = [ts for ts in _feedback_rate_buckets.get(key, []) if ts > cutoff]
        if len(bucket) >= FEEDBACK_RATE_MAX_SUBMISSIONS:
            _feedback_rate_buckets[key] = bucket
            raise HTTPException(
                status_code=429,
                detail="提交反馈过于频繁，请 10 分钟后再试",
            )
        bucket.append(now)
        _feedback_rate_buckets[key] = bucket

    async def get_optional_user(request: Request) -> SteamUser | None:
        await director.ensure_initialized()
        auth_header = request.headers.get("authorization", "").strip()
        if not auth_header:
            return None
        parts = auth_header.split(None, 1)
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return None
        token = parts[1].strip()
        if not token:
            return None
        return await storage.get_user_by_token(token)

    async def get_current_user(request: Request) -> SteamUser:
        user = await get_optional_user(request)
        if user is None:
            raise HTTPException(status_code=401, detail="未登录或登录凭证无效")
        return user

    async def require_admin(request: Request) -> None:
        await director.ensure_initialized()
        candidate = request.headers.get("x-admin-token", "").strip()
        if not candidate:
            auth_header = request.headers.get("authorization", "").strip()
            parts = auth_header.split(None, 1)
            if len(parts) == 2 and parts[0].lower() == "bearer":
                candidate = parts[1].strip()
        if not candidate or not secrets.compare_digest(
            candidate.encode("utf-8"),
            application.state.admin_token.encode("utf-8"),
        ):
            raise HTTPException(status_code=401, detail="管理员令牌无效或未提供")

    def _get_personal_tank_dump(user: SteamUser) -> dict[str, Any] | None:
        tank_id = user.personal_room_id or f"tank_{user.steam_id}"
        state = director.rooms.get(tank_id)
        if state is None:
            return None
        return director.build_room_info(state).model_dump()

    @application.get("/api/server/health")
    async def server_health() -> dict[str, Any]:
        await director.ensure_initialized()
        return {
            "ok": True,
            "online_clients": director.online_client_count(),
            "online_steam_users": director.online_steam_user_count(),
            "online_pets": director.online_pet_count(),
            "rooms": len(director.rooms),
            "allow_unverified_bind": application.state.allow_unverified_bind,
        }

    @application.get("/api/server/rooms")
    async def server_rooms(request: Request) -> dict[str, Any]:
        await director.ensure_initialized()
        user = await get_optional_user(request)
        steam_id = user.steam_id if user is not None else None
        return {
            "rooms": [room.model_dump() for room in await director.list_visible_rooms_for(steam_id)],
        }

    @application.post("/api/server/report")
    async def server_report(req: ReportRequest, request: Request) -> dict[str, Any]:
        await director.ensure_initialized()
        user = await get_optional_user(request)
        reporter_steam_id = user.steam_id if user is not None else ""
        reporter_name = req.reporter or "anonymous"
        if user is not None and reporter_name in {"", "anonymous", "赛博饲养员"}:
            reporter_name = user.persona_name

        rate_limit_key = (
            user.steam_id
            if user is not None
            else f"ip:{request.client.host if request.client else 'unknown'}"
        )
        rate_err = director.spam_tracker.check_and_record_report(rate_limit_key)
        if rate_err:
            raise HTTPException(status_code=429, detail=rate_err)

        target_msg = None
        room_state = director.rooms.get(req.room_id)
        if room_state is not None:
            target_msg = next(
                (m for m in room_state.recent_messages if m.id == req.message_id),
                None,
            )
        db_pair = await storage.get_message_with_steam_id(req.message_id)
        db_steam_id = db_pair[1] if db_pair is not None else ""
        if target_msg is None and db_pair is not None:
            target_msg = db_pair[0]

        resolved_pet_id = (target_msg.pet_id if target_msg is not None else None) or req.pet_id
        target_name = target_msg.name if target_msg is not None else ""
        message_text = target_msg.text if target_msg is not None else ""
        target_steam_id = db_steam_id
        if not target_steam_id and resolved_pet_id and resolved_pet_id in director.pet_owners:
            owner_cid, _ = director.pet_owners[resolved_pet_id]
            target_steam_id = director.client_steam_ids.get(owner_cid, "")
        if not target_steam_id:
            target_steam_id = director.pet_steam_history.get(resolved_pet_id or "", "")

        enriched_req = req.model_copy(
            update={
                "pet_id": resolved_pet_id,
                "reporter": reporter_name,
                "reporter_steam_id": reporter_steam_id,
            }
        )
        report_id = await storage.save_report(
            enriched_req,
            reporter_steam_id=reporter_steam_id,
            target_steam_id=target_steam_id,
            target_name=target_name,
            message_text=message_text,
        )
        return {
            "ok": True,
            "report_id": report_id,
        }

    # ------------------------------------------------------------------
    # Public Feedback & Sponsorship Page / Submission API
    # ------------------------------------------------------------------

    @application.get("/feedback")
    async def feedback_public_page() -> Any:
        feedback_html = _server_resource_dir() / "feedback_ui.html"
        if feedback_html.is_file():
            return HTMLResponse(feedback_html.read_text(encoding="utf-8"))
        return HTMLResponse("<h1>Feedback UI missing</h1>", status_code=404)

    @application.get("/assets/sponsor_wechat.jpg")
    async def sponsor_wechat_asset() -> Any:
        asset_path = _server_resource_dir() / "sponsor_wechat.jpg"
        if not asset_path.is_file():
            raise HTTPException(status_code=404, detail="赞赏码图片不存在")
        return FileResponse(asset_path, media_type="image/jpeg")

    @application.post("/api/server/feedback")
    async def server_submit_feedback(
        req: FeedbackSubmitRequest,
        request: Request,
    ) -> dict[str, Any]:
        await director.ensure_initialized()
        user = await get_optional_user(request)

        clean_content = _clean_feedback_multiline(req.content, max_len=1500)
        if len(clean_content) < 2:
            raise HTTPException(status_code=400, detail="反馈内容至少需要 2 个有效字符")

        clean_nickname = _clean_feedback_line(req.nickname, max_len=40)
        if not clean_nickname:
            clean_nickname = (
                _clean_feedback_line(user.persona_name, max_len=40)
                if user is not None
                else ""
            ) or "匿名玩家"
        clean_contact = _clean_feedback_line(req.contact, max_len=120)
        clean_source = _clean_feedback_line(req.source, max_len=32) or "web"
        steam_id = user.steam_id if user is not None else ""

        rate_limit_key = (
            user.steam_id
            if user is not None
            else f"ip:{request.client.host if request.client else 'unknown'}"
        )
        _check_feedback_rate_limit(rate_limit_key)

        row = await storage.create_feedback(
            category=req.category,
            nickname=clean_nickname,
            contact=clean_contact,
            steam_id=steam_id,
            content=clean_content,
            source=clean_source,
        )
        return {
            "ok": True,
            "feedback_id": row["feedback_id"],
            "feedback": row,
        }

    # ------------------------------------------------------------------
    # Steam Auth Endpoints
    # ------------------------------------------------------------------

    @application.post("/api/server/auth/steam_bind")
    async def auth_steam_bind(req: SteamBindRequest) -> dict[str, Any]:
        await director.ensure_initialized()
        resolved_steam_id: str | None = None
        allow_existing = True

        if req.steam_ticket and is_steamworks_auth_configured():
            ticket_sid = await verify_steamworks_ticket_if_configured(req.steam_ticket)
            if not ticket_sid:
                raise HTTPException(status_code=401, detail="Steamworks 票据校验失败")
            if req.steam_id and req.steam_id.strip() != ticket_sid:
                raise HTTPException(status_code=401, detail="SteamID 与票据不匹配")
            resolved_steam_id = ticket_sid
        elif application.state.allow_unverified_bind:
            candidate = (req.steam_id or "").strip()
            if not is_valid_steam_id(candidate):
                raise HTTPException(
                    status_code=400,
                    detail="无效的 SteamID64（需为 7656119 开头的 17 位数字）",
                )
            if candidate == NPC_COMPANION_STEAM_ID:
                raise HTTPException(status_code=403, detail="不能绑定内置陪聊馆长账号")
            existing = await storage.get_user_by_steam_id(candidate)
            if existing is not None:
                raise HTTPException(
                    status_code=401,
                    detail="该 SteamID 已绑定，请使用 Steam 官方网页登录或 Steamworks 票据",
                )
            resolved_steam_id = candidate
            allow_existing = False
        else:
            raise HTTPException(
                status_code=401,
                detail="当前服务器已启用 Steam 官方安全登录，请使用 Steam 网页登录或 Steamworks 票据",
            )

        if resolved_steam_id == NPC_COMPANION_STEAM_ID:
            raise HTTPException(status_code=403, detail="不能绑定内置陪聊馆长账号")

        clean_name, name_flagged = sanitize_plain_label(
            req.persona_name,
            max_len=32,
            fallback=f"Steam玩家_{resolved_steam_id[-4:]}",
        )
        if name_flagged:
            raise HTTPException(status_code=400, detail="昵称包含受限内容")

        avatar_char_id = (req.avatar_char_id or "gemini").strip()
        if avatar_char_id not in VALID_SPECIES:
            avatar_char_id = "gemini"
        avatar_url = _sanitize_avatar_url(req.avatar_url)

        try:
            user = await storage.upsert_steam_user(
                steam_id=resolved_steam_id,
                persona_name=clean_name,
                avatar_char_id=avatar_char_id,
                avatar_url=avatar_url,
                rotate_token=True,
                allow_existing=allow_existing,
            )
        except FileExistsError as exc:
            raise HTTPException(
                status_code=401,
                detail="该 SteamID 已绑定，请使用 Steam 官方网页登录或 Steamworks 票据",
            ) from exc
        return {
            "ok": True,
            "session_token": user.session_token,
            "user": user.model_dump(),
            "my_tank": _get_personal_tank_dump(user),
        }

    @application.get("/api/server/auth/openid/start")
    async def auth_openid_start(
        request: Request,
        return_to: str | None = Query(default=None),
        realm: str | None = Query(default=None),
        next: str | None = Query(default=None),
        bridge_callback: str | None = Query(default=None),
        json_only: bool = Query(default=False),
    ) -> Any:
        await director.ensure_initialized()
        base_realm = (realm or f"{request.url.scheme}://{request.url.netloc}").strip()
        target_next = next or bridge_callback
        expected_callback = f"{str(request.base_url).rstrip('/')}/api/server/auth/openid/callback"
        if return_to and _is_matching_callback_url(return_to, expected_callback):
            resolved_return_to = return_to.strip()
        else:
            resolved_return_to = expected_callback
            if target_next and _is_safe_redirect_url(target_next):
                sep = "&" if "?" in resolved_return_to else "?"
                resolved_return_to = f"{resolved_return_to}{sep}{urlencode({'next': target_next.strip()})}"

        login_url = build_steam_openid_login_url(
            return_to_url=resolved_return_to,
            realm_url=base_realm,
        )
        if json_only:
            return {"ok": True, "login_url": login_url}
        return RedirectResponse(url=login_url, status_code=302)

    @application.get("/api/server/auth/openid/callback", name="auth_openid_callback")
    async def auth_openid_callback(request: Request) -> Any:
        await director.ensure_initialized()
        query_params = dict(request.query_params)
        expected_callback = f"{str(request.base_url).rstrip('/')}/api/server/auth/openid/callback"
        steam_id = await verify_steam_openid_callback(
            query_params,
            expected_callback=expected_callback,
        )
        if not steam_id or steam_id == NPC_COMPANION_STEAM_ID:
            raise HTTPException(status_code=401, detail="Steam OpenID 校验失败")

        summary = await fetch_steam_player_summary(steam_id)
        existing = await storage.get_user_by_steam_id(steam_id)
        persona_name = None
        avatar_url = None
        if summary:
            if summary.get("persona_name"):
                cleaned, flagged = sanitize_plain_label(
                    summary["persona_name"],
                    max_len=32,
                    fallback="",
                )
                if not flagged and cleaned:
                    persona_name = cleaned
            if summary.get("avatar_url"):
                avatar_url = summary["avatar_url"][:500]
        elif existing is None:
            persona_name = f"Steam玩家_{steam_id[-4:]}"

        user = await storage.upsert_steam_user(
            steam_id=steam_id,
            persona_name=persona_name,
            avatar_url=avatar_url,
            rotate_token=True,
        )
        my_tank = _get_personal_tank_dump(user)

        next_url = query_params.get("next", "").strip()
        if _is_safe_redirect_url(next_url):
            parsed_next = urlparse(next_url)
            preserved_params = [
                (k, v)
                for k, v in parse_qsl(parsed_next.query, keep_blank_values=True)
                if k not in {"session_token", "steam_id"}
            ]
            preserved_params.extend(
                [("session_token", user.session_token), ("steam_id", user.steam_id)]
            )
            redirect_target = urlunparse(
                (
                    parsed_next.scheme,
                    parsed_next.netloc,
                    parsed_next.path,
                    "",
                    urlencode(preserved_params),
                    "",
                )
            )
            return RedirectResponse(url=redirect_target, status_code=302)

        accept = request.headers.get("accept", "").lower()
        if "text/html" in accept and "application/json" not in accept:
            done_json = json.dumps(
                {
                    "type": "fishtank_steam_auth_done",
                    "ok": True,
                },
                ensure_ascii=False,
            ).replace("<", "\\u003c")
            safe_name = html.escape(user.persona_name)
            safe_code = html.escape(user.friend_code)
            return HTMLResponse(
                content=(
                    "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
                    "<title>CyberPond Steam 绑定成功</title>"
                    "<style>body{background:#06121e;color:#e2f6ff;font-family:sans-serif;"
                    "display:flex;align-items:center;justify-content:center;height:100vh;margin:0}"
                    ".card{background:#0c2135;border:1px solid #2dd4bf66;border-radius:16px;"
                    "padding:28px 32px;text-align:center;max-width:420px}"
                    "h2{color:#2dd4bf;margin-top:0}</style></head><body>"
                    f"<div class='card'><h2>Steam 绑定成功</h2>"
                    f"<p>欢迎回来，<strong>{safe_name}</strong>（好友码：{safe_code}）</p>"
                    "<p>可关闭此页面返回 CyberPond 鱼塘。</p></div>"
                    f"<script>if(window.opener){{window.opener.postMessage({done_json}, '*');}}</script>"
                    "</body></html>"
                )
            )

        return {
            "ok": True,
            "session_token": user.session_token,
            "user": user.model_dump(),
            "my_tank": my_tank,
        }

    @application.get("/api/server/auth/me")
    async def auth_me(user: SteamUser = Depends(get_current_user)) -> dict[str, Any]:
        unread_dm_count = await storage.count_unread_dms(user.steam_id)
        pending_requests = await storage.list_pending_requests(user.steam_id)
        return {
            "ok": True,
            "user": user.model_dump(),
            "my_tank": _get_personal_tank_dump(user),
            "unread_dm_count": unread_dm_count,
            "pending_friend_requests": len(pending_requests),
        }

    # ------------------------------------------------------------------
    # Personal Tank Endpoints
    # ------------------------------------------------------------------

    @application.post("/api/server/my-tank")
    async def upsert_my_tank(
        req: MyTankUpsertRequest,
        user: SteamUser = Depends(get_current_user),
    ) -> dict[str, Any]:
        try:
            room_info = await director.upsert_personal_tank(
                user=user,
                name=req.name,
                mode=req.mode,
                topic=req.topic,
                access_mode=req.access_mode,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        room_dump = room_info.model_dump()
        return {
            "ok": True,
            "room": room_dump,
            "my_tank": room_dump,
        }

    @application.post("/api/server/my-tank/invite")
    async def invite_to_my_tank(
        req: TankInviteRequest,
        user: SteamUser = Depends(get_current_user),
    ) -> dict[str, Any]:
        try:
            return await director.invite_friend_to_tank(
                host_user=user,
                friend_steam_id=req.friend_steam_id,
                note=req.note,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # Friends Endpoints
    # ------------------------------------------------------------------

    @application.get("/api/server/friends")
    async def list_friends(user: SteamUser = Depends(get_current_user)) -> dict[str, Any]:
        friends = await storage.list_friends(user.steam_id)
        pending = await storage.list_pending_requests(user.steam_id)
        outgoing = await storage.list_outgoing_requests(user.steam_id)
        unread_map = await storage.get_unread_dm_counts_by_sender(user.steam_id)

        friend_items: list[dict[str, Any]] = []
        friend_ids: set[str] = set()
        for friend in friends:
            friend_ids.add(friend.steam_id)
            item = friend.model_dump()
            is_online = (
                friend.steam_id == NPC_COMPANION_STEAM_ID
                or friend.steam_id in director.steam_clients
            )
            item["online"] = is_online
            item["unread_count"] = unread_map.get(friend.steam_id, 0)
            current_room_id = ""
            current_room_name = ""
            if friend.steam_id == NPC_COMPANION_STEAM_ID:
                npc_room = director.rooms.get("tank_76561199000100001")
                if npc_room:
                    current_room_id = npc_room.room.room_id
                    current_room_name = npc_room.room.name
            else:
                for cid in director.steam_clients.get(friend.steam_id, set()):
                    c_entry = director.clients.get(cid)
                    if c_entry:
                        rid = c_entry[1]
                        current_room_id = rid
                        r_state = director.rooms.get(rid)
                        current_room_name = r_state.room.name if r_state else rid
                        break
            item["current_room_id"] = current_room_id
            item["current_room_name"] = current_room_name
            tank_id = friend.personal_room_id or f"tank_{friend.steam_id}"
            tank_state = director.rooms.get(tank_id)
            item["has_personal_tank"] = tank_state is not None
            item["personal_tank_access"] = tank_state.room.access_mode if tank_state else ""
            friend_items.append(item)

        recommended: list[dict[str, Any]] = []
        if NPC_COMPANION_STEAM_ID not in friend_ids:
            npc_user = await storage.get_user_by_steam_id(NPC_COMPANION_STEAM_ID)
            if npc_user is not None:
                npc_dump = npc_user.model_dump()
                npc_dump["online"] = True
                recommended.append(npc_dump)

        return {
            "ok": True,
            "friends": friend_items,
            "pending_requests": [r.model_dump() for r in pending],
            "outgoing_requests": [r.model_dump() for r in outgoing],
            "recommended": recommended,
            "unread_total": sum(unread_map.values()),
        }

    @application.get("/api/server/friends/search")
    async def search_friends(
        q: str = Query(default="", max_length=64),
        user: SteamUser = Depends(get_current_user),
    ) -> dict[str, Any]:
        matches = await storage.search_users(
            query=q,
            exclude_steam_id=user.steam_id,
            limit=20,
        )
        friend_ids = await storage.list_friend_ids(user.steam_id)
        outgoing_ids = {r.to_steam_id for r in await storage.list_outgoing_requests(user.steam_id)}
        incoming_ids = {r.from_steam_id for r in await storage.list_pending_requests(user.steam_id)}

        users_out: list[dict[str, Any]] = []
        for candidate in matches:
            item = candidate.model_dump()
            item["is_friend"] = candidate.steam_id in friend_ids
            item["pending_outgoing"] = candidate.steam_id in outgoing_ids
            item["pending_incoming"] = candidate.steam_id in incoming_ids
            item["online"] = (
                candidate.steam_id == NPC_COMPANION_STEAM_ID
                or candidate.steam_id in director.steam_clients
            )
            users_out.append(item)
        return {"ok": True, "users": users_out}

    @application.post("/api/server/friends/request")
    async def create_friend_request(
        req: FriendRequestCreate,
        user: SteamUser = Depends(get_current_user),
    ) -> dict[str, Any]:
        target_sid = (req.target_steam_id or req.to_steam_id or "").strip()
        target_code = (req.friend_code or "").strip()
        target_user: SteamUser | None = None

        if target_sid:
            target_user = await storage.get_user_by_steam_id(target_sid)
        elif target_code:
            target_user = await storage.get_user_by_friend_code(target_code)
        else:
            raise HTTPException(status_code=400, detail="请提供 target_steam_id 或 friend_code")

        if target_user is None:
            raise HTTPException(status_code=404, detail="未找到目标玩家")

        try:
            return await director.send_friend_request(
                from_user=user,
                target_user=target_user,
                message=req.message,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post("/api/server/friends/respond")
    async def respond_friend_request(
        req: FriendRequestRespond,
        user: SteamUser = Depends(get_current_user),
    ) -> dict[str, Any]:
        try:
            return await director.respond_friend_request(
                responder=user,
                request_id=req.request_id,
                accept=(req.action == "accept"),
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # Direct Message Endpoints
    # ------------------------------------------------------------------

    @application.get("/api/server/dm/{friend_steam_id}")
    async def get_dm_history(
        friend_steam_id: str,
        limit: int = Query(default=80, ge=1, le=200),
        mark_read: bool = Query(default=True),
        user: SteamUser = Depends(get_current_user),
    ) -> dict[str, Any]:
        peer_id = friend_steam_id.strip()
        peer = await storage.get_user_by_steam_id(peer_id)
        if peer is None:
            raise HTTPException(status_code=404, detail="目标用户不存在")
        if peer_id != NPC_COMPANION_STEAM_ID and not await storage.are_friends(user.steam_id, peer_id):
            raise HTTPException(status_code=403, detail="仅支持查看好友的私信记录")

        messages = await storage.list_dms(user.steam_id, peer_id, limit=limit)
        marked = await storage.mark_dms_read(user.steam_id, peer_id) if mark_read else 0
        return {
            "ok": True,
            "friend_steam_id": peer_id,
            "messages": [m.model_dump() for m in messages],
            "marked_read": marked,
        }

    @application.post("/api/server/dm/send")
    async def send_dm(
        req: SendDmRequest,
        user: SteamUser = Depends(get_current_user),
    ) -> dict[str, Any]:
        try:
            dm = await director.send_direct_message(
                sender=user,
                to_steam_id=req.to_steam_id,
                text=req.text,
                msg_type="text",
                invite_payload={},
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {
            "ok": True,
            "message": dm.model_dump(),
        }

    # ------------------------------------------------------------------
    # Operator Admin Dashboard & Moderation APIs
    # ------------------------------------------------------------------

    @application.get("/admin")
    async def admin_dashboard_page() -> Any:
        admin_html = _server_resource_dir() / "admin_ui.html"
        if admin_html.is_file():
            return FileResponse(admin_html)
        return HTMLResponse("<h1>Admin UI missing</h1>", status_code=404)

    @application.get("/api/admin/overview")
    async def admin_overview(_: None = Depends(require_admin)) -> dict[str, Any]:
        db_stats = await storage.get_admin_db_stats()
        online_c = director.online_client_count()
        online_s = director.online_steam_user_count()
        online_p = director.online_pet_count()
        rooms_sorted = sorted(
            (r.model_dump() for r in director.list_rooms()),
            key=lambda r: (r["online_pets"] + r["online_spectators"], r["online_pets"]),
            reverse=True,
        )
        active_rooms = sum(
            1 for r in rooms_sorted if r["online_pets"] > 0 or r["online_spectators"] > 0
        )
        db_stats["active_users_24h"] = max(int(db_stats.get("active_users_24h", 0)), online_s)
        return {
            "ok": True,
            "server_time": time.time(),
            "started_at": director.started_at,
            "uptime_sec": max(0, int(time.time() - director.started_at)),
            "online_clients": online_c,
            "online_steam_users": online_s,
            "online_pets": online_p,
            "active_rooms": active_rooms,
            "total_rooms": len(director.rooms),
            "peak_online_clients": max(director.peak_online_clients, online_c),
            "peak_online_steam_users": max(director.peak_online_steam_users, online_s),
            "peak_online_pets": max(director.peak_online_pets, online_p),
            "unread_feedback": int(db_stats.get("unread_feedback", 0)),
            "total_feedback": int(db_stats.get("total_feedback", 0)),
            "db_stats": db_stats,
            "rooms": rooms_sorted[:50],
        }

    @application.get("/api/admin/metrics")
    async def admin_metrics(
        hours: int = Query(default=24, ge=1, le=168),
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        since_ts = time.time() - float(hours) * 3600.0
        series = await storage.list_online_metrics(since_ts=since_ts, limit=500)
        if not series:
            series = [
                {
                    "id": 0,
                    "ts": time.time(),
                    "online_clients": director.online_client_count(),
                    "online_steam_users": director.online_steam_user_count(),
                    "online_pets": director.online_pet_count(),
                    "active_rooms": sum(
                        1
                        for st in director.rooms.values()
                        if st.pets
                        or any(rid == st.room.room_id for _, rid in director.clients.values())
                    ),
                    "total_users": 0,
                    "total_messages": 0,
                    "total_reports_pending": 0,
                    "total_blocks": 0,
                }
            ]
        return {"ok": True, "hours": hours, "series": series}

    @application.get("/api/admin/reports")
    async def admin_list_reports(
        status: str = Query(default="all"),
        limit: int = Query(default=100, ge=1, le=500),
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        reports = await storage.list_reports(status=status, limit=limit)
        return {"ok": True, "reports": reports}

    @application.get("/api/admin/feedback")
    async def admin_list_feedback(
        status: str = Query(default="all"),
        category: str = Query(default="all"),
        limit: int = Query(default=100, ge=1, le=500),
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        items = await storage.list_feedback(status=status, category=category, limit=limit)
        stats = await storage.count_feedback_stats()
        return {
            "ok": True,
            "feedback": items,
            "stats": stats,
        }

    @application.post("/api/admin/feedback/{feedback_id}/status")
    async def admin_update_feedback_status(
        feedback_id: str,
        req: AdminFeedbackUpdateRequest,
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        admin_note = (
            _clean_feedback_multiline(req.admin_note, max_len=500)
            if "admin_note" in req.model_fields_set
            else None
        )
        updated = await storage.update_feedback_status(
            feedback_id,
            status=req.status,
            admin_note=admin_note,
        )
        if updated is None:
            raise HTTPException(status_code=404, detail="反馈记录不存在")
        return {
            "ok": True,
            "feedback": updated,
        }

    @application.post("/api/admin/reports/{report_id}/resolve")
    async def admin_resolve_report(
        report_id: str,
        req: AdminResolveReportRequest,
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        report = await storage.get_report_by_id(report_id)
        if report is None:
            raise HTTPException(status_code=404, detail="举报记录不存在")

        deleted = False
        if req.delete_message:
            deleted = await director.admin_delete_message(
                room_id=report["room_id"],
                message_id=report["message_id"],
                reason=f"举报审核删除 ({report_id})",
            )

        ban_applied: dict[str, Any] | None = None
        if req.ban_action != "none":
            duration_map: dict[str, int | None] = {
                "mute_1h": 3600,
                "mute_24h": 86400,
                "ban_perm": None,
            }
            duration_sec = duration_map[req.ban_action]
            target_steam_id = (report.get("target_steam_id") or "").strip()
            target_pet_id = (report.get("pet_id") or "").strip()
            if not target_steam_id and target_pet_id and target_pet_id in director.pet_owners:
                owner_cid, _ = director.pet_owners[target_pet_id]
                target_steam_id = director.client_steam_ids.get(owner_cid, "")

            if target_steam_id:
                ban_applied = await director.admin_apply_ban(
                    target_type="steam",
                    target_id=target_steam_id,
                    target_name=report.get("target_name") or target_steam_id,
                    reason=req.resolution_note.strip() or f"举报核实处罚：{report['reason']}",
                    duration_sec=duration_sec,
                    created_by="admin",
                    remove_pets=(req.ban_action == "ban_perm"),
                )
            elif target_pet_id:
                ban_applied = await director.admin_apply_ban(
                    target_type="pet",
                    target_id=target_pet_id,
                    target_name=report.get("target_name") or target_pet_id,
                    reason=req.resolution_note.strip() or f"举报核实处罚：{report['reason']}",
                    duration_sec=duration_sec,
                    created_by="admin",
                    remove_pets=(req.ban_action == "ban_perm"),
                )

        updated = await storage.resolve_report(
            report_id=report_id,
            status=req.status,
            resolution_note=req.resolution_note,
        )
        return {
            "ok": True,
            "report": updated,
            "message_deleted": deleted,
            "ban": ban_applied,
        }

    @application.get("/api/admin/moderation/events")
    async def admin_moderation_events(
        event_type: str = Query(default="all"),
        limit: int = Query(default=100, ge=1, le=500),
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        events = await storage.list_moderation_events(event_type=event_type, limit=limit)
        return {"ok": True, "events": events}

    @application.get("/api/admin/bans")
    async def admin_list_bans(
        active_only: bool = Query(default=True),
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        bans = await storage.list_bans(active_only=active_only)
        return {"ok": True, "bans": bans}

    @application.post("/api/admin/bans")
    async def admin_create_ban(
        req: AdminBanRequest,
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        try:
            ban = await director.admin_apply_ban(
                target_type=req.target_type,
                target_id=req.target_id,
                target_name=req.target_name,
                reason=req.reason,
                duration_sec=req.duration_sec,
                created_by="admin",
                remove_pets=req.remove_pets,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "ban": ban}

    @application.delete("/api/admin/bans/{target_type}/{target_id}")
    async def admin_delete_ban(
        target_type: str,
        target_id: str,
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        if target_type not in {"steam", "pet"}:
            raise HTTPException(status_code=400, detail="target_type 必须是 steam 或 pet")
        removed = await director.admin_remove_ban(target_type, target_id)
        return {"ok": True, "removed": removed}

    @application.get("/api/admin/keywords")
    async def admin_list_keywords(_: None = Depends(require_admin)) -> dict[str, Any]:
        keywords = await storage.list_blocked_keywords()
        return {"ok": True, "keywords": keywords}

    @application.post("/api/admin/keywords")
    async def admin_add_keyword(
        req: AdminKeywordRequest,
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        try:
            entry = await storage.add_blocked_keyword(req.keyword, req.category)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        director.custom_blocked_keywords[entry["keyword"]] = entry["category"]
        return {"ok": True, "keyword": entry}

    @application.delete("/api/admin/keywords")
    async def admin_delete_keyword(
        keyword: str = Query(..., min_length=1),
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        cleaned = keyword.strip().lower()
        director.custom_blocked_keywords.pop(cleaned, None)
        removed = await storage.remove_blocked_keyword(cleaned)
        return {"ok": True, "removed": removed, "keyword": cleaned}

    @application.post("/api/admin/broadcast")
    async def admin_broadcast(
        req: AdminBroadcastRequest,
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        try:
            return await director.admin_broadcast_notice(req.text, room_id=req.room_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # WebSocket Pond Relay
    # ------------------------------------------------------------------

    @application.websocket("/ws/pond")
    async def ws_pond(websocket: WebSocket) -> None:
        await websocket.accept()
        await director.ensure_initialized()
        client_id = director.register_connection(websocket)

        try:
            while True:
                raw_text = await websocket.receive_text()
                try:
                    payload = json.loads(raw_text)
                except json.JSONDecodeError:
                    await director.send_error(
                        client_id,
                        "无效的 JSON 格式消息",
                        code="bad_json",
                    )
                    continue

                if not isinstance(payload, dict):
                    await director.send_error(
                        client_id,
                        "消息体必须是 JSON 对象",
                        code="bad_payload",
                    )
                    continue

                msg_type = str(payload.get("type") or "").strip()
                try:
                    if msg_type == "hello":
                        client_id = await director.handle_hello(client_id, payload)
                    elif msg_type == "join_room":
                        await director.handle_join_room(client_id, payload)
                    elif msg_type == "create_room":
                        await director.handle_create_room(client_id, payload)
                    elif msg_type == "register_pet":
                        await director.handle_register_pet(client_id, payload)
                    elif msg_type == "unregister_pet":
                        await director.handle_unregister_pet(client_id, payload)
                    elif msg_type == "update_pet_state":
                        await director.handle_update_pet_state(client_id, payload)
                    elif msg_type == "pet_speak":
                        await director.handle_pet_speak(client_id, payload)
                    elif msg_type == "pond_interaction":
                        await director.handle_pond_interaction(client_id, payload)
                    elif msg_type == "ping":
                        await websocket.send_json({"type": "pong", "ts": time.time()})
                    else:
                        await director.send_error(
                            client_id,
                            f"未知消息类型: {msg_type}",
                            code="unknown_type",
                        )
                except WebSocketDisconnect:
                    raise
                except Exception as exc:
                    logger.exception("Error handling WS message %s for %s", msg_type, client_id)
                    await director.send_error(
                        client_id,
                        f"处理消息失败: {exc}",
                        code="internal_error",
                    )
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            logger.debug("WebSocket closed unexpectedly for %s: %s", client_id, exc)
        finally:
            await director.handle_disconnect(client_id, ws=websocket)

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("CYBERPOND_HOST", "0.0.0.0")
    port = int(os.getenv("CYBERPOND_PORT", "8765"))
    uvicorn.run(app, host=host, port=port)
