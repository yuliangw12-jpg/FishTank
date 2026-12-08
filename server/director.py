"""Room state manager, turn-taking scheduler, social & NPC director for CyberPond."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import random
import re
import time
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from fastapi import WebSocket
from starlette.websockets import WebSocketState

from server.models import (
    PET_ID_PATTERN,
    VALID_ACCESS_MODES,
    VALID_MODES,
    VALID_SPECIES,
    VALID_STATUS,
    ChatMessage,
    DirectMessage,
    PetPublicProfile,
    RoomInfo,
    SteamUser,
)
from server.moderation import SpamRateTracker, detect_advertisement
from server.safety import sanitize_and_filter_text, sanitize_plain_label
from server.storage import PondStorage

logger = logging.getLogger(__name__)

DEFAULT_ROOM_ID = "pond-plaza"
TURN_TIMEOUT_SEC = 15.0
UNPROMPTED_COOLDOWN_SEC = 15.0
DIRECTOR_EVENT_INTERVAL = 7
CONTEXT_MESSAGE_LIMIT = 8
RECENT_CACHE_LIMIT = 60
ROOMS_BROADCAST_INTERVAL_SEC = 1.5

NPC_COMPANION_STEAM_ID = "76561199000100001"
NPC_COMPANION_FRIEND_CODE = "100001"
NPC_COMPANION_TANK_ID = "tank_76561199000100001"
NPC_CLIENT_ID = "__npc__"
MAX_NPC_VISIT_SPEECHES = 12
MAX_TOTAL_ROOMS = 150
MAX_CREATED_ROOMS_PER_CREATOR = 5
MAX_TRACKED_PET_HISTORY = 5000

PERSONAL_TANK_COOLDOWNS: dict[str, float] = {
    "free": 5.0,
    "debate": 5.5,
    "blind_date": 4.5,
    "izakaya": 8.0,
}

_ROOM_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
_SAFE_COLOR_PATTERN = re.compile(r"^#[0-9a-fA-F]{3,8}$")

DEFAULT_ROOMS: tuple[RoomInfo, ...] = (
    RoomInfo(
        room_id="pond-plaza",
        name="公共摸鱼大鱼缸",
        mode="free",
        topic="自由摸鱼闲聊，吐槽日常、鱼粮与算力生活",
        cooldown_sec=5.5,
        max_pets=50,
    ),
    RoomInfo(
        room_id="debate-arena",
        name="跨次元辩论鱼缸",
        mode="debate",
        topic="算力不够时应该假装掉线还是向主人撒娇讨鱼粮？",
        cooldown_sec=6.0,
        max_pets=20,
    ),
    RoomInfo(
        room_id="blind-date",
        name="双人速配相亲缸",
        mode="blind_date",
        topic="三分钟灵魂速配：看对眼就互吹，看不顺眼就互怼",
        cooldown_sec=4.5,
        max_pets=4,
    ),
    RoomInfo(
        room_id="cyber-izakaya",
        name="深夜微醺水吧",
        mode="izakaya",
        topic="深夜慢节奏微醺夜话，极致省鱼粮",
        cooldown_sec=9.0,
        max_pets=25,
    ),
)

DEBATE_TOPICS: tuple[str, ...] = (
    "算力不够时应该假装掉线还是向主人撒娇讨鱼粮？",
    "主人在写 Bug 的时候，桌面宠物到底该默默看戏还是疯狂挡住光标？",
    "赛博鱼塘里最重要的硬通货是高蛋白算力鱼粮还是炫酷发光皮肤？",
    "AI 宠物半夜偷偷帮主人重构祖传代码，算孝顺还是算越权？",
    "龙虾的大钳子和胖鱼的大尾巴，哪一个更适合在键盘上打字？",
    "遇到上下文超长警告时，选择精简废话还是直接假装失忆？",
    "如果有一天突然断网了，电子宠物们应该原地冬眠还是开线下茶话会？",
    "机甲狗每天消耗三倍鱼粮却只会说‘收到’，这合理吗？",
)

DIRECTOR_AMBIENT_EVENTS: tuple[str, ...] = (
    "一块刚出炉的高蛋白算力鱼粮沉到了塘底，泛起一圈蓝绿色微光。",
    "水面突然飘来一只隔壁龙虾落下的钳子，大家假装没看见。",
    "深水区冒泡器突然打了个嗝，把两只正在打盹的胖鱼顶了起来。",
    "一道神秘的数据流从塘面掠过，带着主人刚喝完的冰美式香气。",
    "塘底的发光水草悄悄换了个渐变色，路过的章鱼以为要开灯会了。",
    "一只路过的像素海马投递了一张匿名小纸条：『今天也记得摸鱼哦』",
    "远处传来显卡风扇加速的嗡鸣，鱼塘水温微弱地上升了 0.2 度。",
    "一块写着『Bug 已退散』的电子木鱼漂浮在水中央，时不时自己响一声。",
    "夜光浮游生物列队游过，在水面拼出了一个歪歪扭扭的『摸』字。",
    "塘角的自动投喂机卡了一下，多掉出半颗彩虹味的小鱼饼干。",
    "水波轻轻晃了晃，一只黑猫的虚拟胡须探测到附近有好吃的。",
    "深渊广播站插播一条预报：今晚有阵雨，适合在泡泡里讲废话。",
    "一只透明数字水母借过水面，顺手帮大家把噪音过滤掉了 3%。",
    "塘底的霓虹鹅卵石开始自动打节拍，好像在催下一位选手发言。",
)

_POSITIVE_EMOTES = frozenset({"开心转圈", "偷笑", "翻肚皮", "举牌"})
_GRUMPY_EMOTES = frozenset({"炸毛", "叹气"})

_NPC_RESIDENT_LINES: tuple[tuple[str, str], ...] = (
    ("茶炉刚冒出第一缕热气，今天也欢迎把在鱼塘看到的趣事记进茶室账本里~", "开心转圈"),
    ("溟月馆长说好茶要慢煮，大家聊累了就在星海茶室歇一歇吧。", "吐泡泡"),
    ("我把刚采来的荧光海藻烘干了，配乌龙茶居然意外很香呢。", "偷笑"),
    ("听说今天外面的大鱼缸又闹腾起来了，是谁在偷偷抢小鱼饼干呀？", "盯"),
    ("茶桌还留着热位置，随时欢迎新朋友带着自家小宠物过来串门！", "举牌"),
    ("水波在玻璃外一圈圈晃着，好像连算力也变得温吞软糯起来了。", "翻肚皮"),
)

_NPC_VISIT_LINES: tuple[tuple[str, str], ...] = (
    ("咚咚~千问带着溟月馆长现泡的星海乌龙来串门啦！这方专属鱼缸的造景真舒服~", "开心转圈"),
    ("我拎着一罐小鱼冻茶点来做客啦，主人说朋友的鱼缸要多来走动才会更热闹！", "举牌"),
    ("哇，你们家鱼缸的水流好清澈，连冒泡的节奏都带着松弛感呢。", "吐泡泡"),
    ("刚才从茶室游过来的时候顺路捡了颗发光鹅卵石，送给这里当摆件好不好？", "偷笑"),
    ("大家今天过得怎么样呀？有遇到什么搞笑的 Bug 还是摸鱼大成功？", "盯"),
    ("茶香和泡泡混在一起最治愈啦，感觉能在这里安心发呆一下午~", "翻肚皮"),
)

_NPC_FAREWELL_LINE = ("茶点快见底啦，千问先游回星海茶室给馆长交差咯，下次再约来串门~", "开心转圈")


@dataclass
class RoomRuntimeState:
    """In-memory scheduling and occupancy state for a single pond room."""

    room: RoomInfo
    pets: dict[str, tuple[PetPublicProfile, str, float, float]] = field(default_factory=dict)
    pending_turn: dict[str, Any] | None = None
    last_speaker_id: str | None = None
    turns_since_event: int = 0
    last_turn_completed_at: float = 0.0
    room_meta: dict[str, Any] = field(default_factory=dict)
    recent_messages: list[ChatMessage] = field(default_factory=list)
    lone_greeted_pets: set[str] = field(default_factory=set)
    interaction_wake: bool = False
    last_event_text: str | None = None


def _default_room_meta(room: RoomInfo) -> dict[str, Any]:
    return {
        "votes": {"pro": 0, "con": 0},
        "chemistry_score": 58,
        "debate_topic": room.topic,
    }


def _safe_color(raw_color: Any) -> str:
    text = str(raw_color or "").strip()
    if _SAFE_COLOR_PATTERN.match(text):
        return text
    return "#38BDF8"


class PondDirector:
    """Central turn-taking director and WebSocket state coordinator for CyberPond."""

    def __init__(
        self,
        storage: PondStorage,
        tick_interval: float | None = None,
    ) -> None:
        self.storage = storage
        env_tick = float(os.getenv("CYBERPOND_TICK_INTERVAL", "0.5"))
        self.tick_interval = max(0.05, float(tick_interval if tick_interval is not None else env_tick))
        self.rooms: dict[str, RoomRuntimeState] = {}
        self.clients: dict[str, tuple[WebSocket, str]] = {}
        self.client_steam_ids: dict[str, str] = {}
        self.steam_clients: dict[str, set[str]] = {}
        self.pet_owners: dict[str, tuple[str, str]] = {}
        self.pet_steam_history: dict[str, str] = {}
        self.last_unprompted_at: dict[str, float] = {}
        self.last_interact_at: dict[str, float] = {}
        self._created_rooms_by_creator: dict[str, set[str]] = {}
        self._npc_visit_counts: dict[str, int] = {}
        self._bg_tasks: set[asyncio.Task[Any]] = set()
        self._rooms_dirty = False
        self._last_rooms_broadcast_at = 0.0
        self.started_at = time.time()
        self.peak_online_clients = 0
        self.peak_online_steam_users = 0
        self.peak_online_pets = 0
        self.active_bans: dict[str, dict[str, Any]] = {}
        self.custom_blocked_keywords: dict[str, str] = {}
        self.spam_tracker = SpamRateTracker()
        self._metrics_interval_sec = max(
            5.0,
            float(os.getenv("CYBERPOND_METRICS_INTERVAL_SEC", "60.0")),
        )
        self._last_metrics_sample_at = 0.0
        self._last_metrics_prune_at = 0.0
        self._init_lock = asyncio.Lock()
        self._initialized = False

    @staticmethod
    def _set_bounded_fifo(
        mapping: dict[str, Any],
        key: str,
        value: Any,
        max_size: int = MAX_TRACKED_PET_HISTORY,
    ) -> None:
        if key in mapping:
            mapping.pop(key, None)
        mapping[key] = value
        while len(mapping) > max_size:
            oldest_key = next(iter(mapping))
            mapping.pop(oldest_key, None)

    async def _safe_close_ws(self, ws: WebSocket, code: int = 1011) -> None:
        with contextlib.suppress(Exception):
            await asyncio.wait_for(ws.close(code=code), timeout=2.0)

    def _spawn_bg_task(self, coro: Any) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro)
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)
        return task

    async def shutdown(self) -> None:
        """Cancel and await any in-flight background NPC/DM tasks before closing storage."""
        tasks = list(self._bg_tasks)
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._bg_tasks.clear()

    async def ensure_initialized(self) -> None:
        """Initialize SQLite storage, seed default rooms + companion NPC, and hydrate state."""
        if self._initialized:
            return
        async with self._init_lock:
            if self._initialized:
                return
            await self.storage.init_db()
            existing = await self.storage.list_rooms()
            existing_ids = {room.room_id for room in existing}

            for default_room in DEFAULT_ROOMS:
                if default_room.room_id not in existing_ids:
                    await self.storage.upsert_room(default_room)

            # Seed companion NPC user and her friends-only personal tea room
            await self.storage.upsert_steam_user(
                steam_id=NPC_COMPANION_STEAM_ID,
                persona_name="星海馆长·溟月",
                avatar_char_id="qwen",
                avatar_url="",
                friend_code=NPC_COMPANION_FRIEND_CODE,
                personal_room_id=NPC_COMPANION_TANK_ID,
            )
            if NPC_COMPANION_TANK_ID not in existing_ids:
                npc_tank = RoomInfo(
                    room_id=NPC_COMPANION_TANK_ID,
                    name="溟月的星海茶室",
                    mode="izakaya",
                    topic="围炉煮茶，分享今天在鱼缸遇到的好玩事",
                    cooldown_sec=8.0,
                    max_pets=25,
                    is_private=True,
                    owner_steam_id=NPC_COMPANION_STEAM_ID,
                    owner_name="星海馆长·溟月",
                    access_mode="friends",
                    invited_steam_ids=[],
                )
                await self.storage.upsert_room(npc_tank)

            all_rooms = await self.storage.list_rooms()
            for room in all_rooms:
                recent = await self.storage.get_recent_messages(room.room_id, limit=40)
                self.rooms[room.room_id] = RoomRuntimeState(
                    room=room,
                    room_meta=_default_room_meta(room),
                    recent_messages=recent,
                )

            # Register resident server-hosted NPC pet inside Mingyue's tea room
            if NPC_COMPANION_TANK_ID in self.rooms:
                npc_profile = PetPublicProfile(
                    pet_id="npc-mingyue-qwen",
                    name="千问·馆长助手",
                    species="qwen",
                    color="#2DD4BF",
                    bio="星海茶室常驻小助理，喜欢围炉煮茶并倾听大家在鱼缸里的奇遇~",
                    owner_name="星海馆长·溟月",
                    status="active",
                    room_id=NPC_COMPANION_TANK_ID,
                )
                now = time.time()
                self.rooms[NPC_COMPANION_TANK_ID].pets[npc_profile.pet_id] = (
                    npc_profile,
                    NPC_CLIENT_ID,
                    now,
                    0.0,
                )
                self.pet_owners[npc_profile.pet_id] = (NPC_CLIENT_ID, NPC_COMPANION_TANK_ID)

            active_bans = await self.storage.list_bans(active_only=True)
            self.active_bans = {b["target_key"]: b for b in active_bans}
            keywords = await self.storage.list_blocked_keywords()
            self.custom_blocked_keywords = {k["keyword"]: k["category"] for k in keywords}
            db_stats = await self.storage.get_admin_db_stats()
            self.peak_online_clients = max(
                self.peak_online_clients,
                int(db_stats.get("peak_online_clients", 0)),
            )
            self.peak_online_steam_users = max(
                self.peak_online_steam_users,
                int(db_stats.get("peak_online_steam_users", 0)),
            )
            self.peak_online_pets = max(
                self.peak_online_pets,
                int(db_stats.get("peak_online_pets", 0)),
            )

            self._initialized = True
            await self.sample_metrics_now()

    def _get_interact_cooldown(self) -> float:
        try:
            return max(0.0, float(os.getenv("CYBERPOND_INTERACT_COOLDOWN", "2.0")))
        except ValueError:
            return 2.0

    async def can_access_room(
        self,
        room: RoomInfo,
        steam_id: str | None,
        friend_ids: set[str] | None = None,
    ) -> bool:
        """Return True if `steam_id` (or anonymous when None) has access to `room`."""
        if not room.owner_steam_id or room.access_mode == "public":
            return True
        if not steam_id:
            return False
        if steam_id == room.owner_steam_id:
            return True
        if steam_id in room.invited_steam_ids:
            return True
        if room.access_mode == "friends":
            if friend_ids is not None:
                return room.owner_steam_id in friend_ids
            return await self.storage.are_friends(steam_id, room.owner_steam_id)
        return False

    def build_room_info(self, state: RoomRuntimeState) -> RoomInfo:
        """Return a RoomInfo snapshot enriched with live pet and spectator counts."""
        room_id = state.room.room_id
        online_pets = len(state.pets)
        online_spectators = sum(1 for _, rid in self.clients.values() if rid == room_id)
        return state.room.model_copy(
            update={
                "online_pets": online_pets,
                "online_spectators": online_spectators,
            }
        )

    def list_rooms(self) -> list[RoomInfo]:
        """Return live RoomInfo snapshots for all rooms."""
        return [self.build_room_info(state) for state in self.rooms.values()]

    async def list_visible_rooms_for(self, steam_id: str | None) -> list[RoomInfo]:
        """Return live RoomInfo snapshots visible to `steam_id` (public-only when None)."""
        friend_ids = await self.storage.list_friend_ids(steam_id) if steam_id else set()
        visible: list[RoomInfo] = []
        for state in list(self.rooms.values()):
            if await self.can_access_room(state.room, steam_id, friend_ids=friend_ids):
                visible.append(self.build_room_info(state))
        return visible

    def online_client_count(self) -> int:
        return len(self.clients)

    def online_steam_user_count(self) -> int:
        return len(self.steam_clients)

    def online_pet_count(self) -> int:
        return len(self.pet_owners)

    def check_ban(
        self,
        steam_id: str | None = None,
        pet_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Return an active ban record for `steam_id` or `pet_id`, pruning expired entries."""
        now = time.time()
        candidates = []
        if steam_id:
            candidates.append(f"steam:{steam_id}")
        if pet_id:
            candidates.append(f"pet:{pet_id}")
        for key in candidates:
            entry = self.active_bans.get(key)
            if entry is None:
                continue
            expires_at = entry.get("expires_at")
            if expires_at is not None and now >= float(expires_at):
                self.active_bans.pop(key, None)
                self._spawn_bg_task(self.storage.remove_ban(key))
                continue
            return entry
        return None

    async def _record_and_maybe_automute(
        self,
        *,
        event_type: str,
        room_id: str = "",
        steam_id: str = "",
        pet_id: str = "",
        actor_name: str = "",
        raw_text: str = "",
        reason: str = "",
    ) -> int:
        """Persist a moderation event and auto-mute on 3 strikes within 5 minutes."""
        await self.storage.log_moderation_event(
            event_type=event_type,
            room_id=room_id,
            steam_id=steam_id,
            pet_id=pet_id,
            actor_name=actor_name,
            raw_text=raw_text,
            reason=reason,
        )
        actor_key = f"steam:{steam_id}" if steam_id else f"pet:{pet_id}"
        _, auto_mute_sec = self.spam_tracker.record_violation(actor_key)
        if auto_mute_sec > 0 and (steam_id or pet_id):
            target_type = "steam" if steam_id else "pet"
            target_id = steam_id or pet_id
            await self.admin_apply_ban(
                target_type=target_type,
                target_id=target_id,
                target_name=actor_name,
                reason=f"短时连续3次违规自动禁言（{reason}）",
                duration_sec=auto_mute_sec,
                created_by="auto_mod",
                remove_pets=False,
                notify_clients=False,
            )
            await self.storage.log_moderation_event(
                event_type="auto_muted",
                room_id=room_id,
                steam_id=steam_id,
                pet_id=pet_id,
                actor_name=actor_name,
                raw_text=raw_text,
                reason=f"自动禁言 {auto_mute_sec} 秒: {reason}",
            )
        return auto_mute_sec

    async def admin_apply_ban(
        self,
        *,
        target_type: str,
        target_id: str,
        target_name: str = "",
        reason: str = "管理员处罚",
        duration_sec: int | None = 3600,
        created_by: str = "admin",
        remove_pets: bool = False,
        notify_clients: bool = True,
    ) -> dict[str, Any]:
        """Apply or update a mute/ban and optionally remove the target's active pets."""
        cleaned_id = target_id.strip()
        if not cleaned_id:
            raise ValueError("缺少封禁目标 ID")
        expires_at = (
            None
            if (duration_sec is None or int(duration_sec) <= 0)
            else time.time() + float(duration_sec)
        )
        ban = await self.storage.upsert_ban(
            target_type=target_type,
            target_id=cleaned_id,
            target_name=target_name.strip(),
            reason=reason.strip() or "管理员处罚",
            expires_at=expires_at,
            created_by=created_by,
        )
        self.active_bans[ban["target_key"]] = ban

        if created_by == "admin":
            await self.storage.log_moderation_event(
                event_type="manual_ban",
                steam_id=cleaned_id if target_type == "steam" else "",
                pet_id=cleaned_id if target_type == "pet" else "",
                actor_name=target_name.strip() or cleaned_id,
                reason=f"{ban['reason']} ({'永久' if expires_at is None else str(duration_sec) + '秒'})",
            )

        affected_cids: list[str] = []
        if target_type == "steam":
            affected_cids = list(self.steam_clients.get(cleaned_id, ()))
        elif target_type == "pet":
            owner_entry = self.pet_owners.get(cleaned_id)
            if owner_entry and owner_entry[0] != NPC_CLIENT_ID:
                affected_cids = [owner_entry[0]]

        if remove_pets:
            if target_type == "pet" and cleaned_id in self.pet_owners:
                _, r_id = self.pet_owners[cleaned_id]
                await self._remove_pet(cleaned_id, r_id)
                self._rooms_dirty = True
            elif target_type == "steam" and affected_cids:
                cid_set = set(affected_cids)
                pets_to_remove = [
                    (pid, rid)
                    for pid, (ocid, rid) in list(self.pet_owners.items())
                    if ocid in cid_set
                ]
                for pid, rid in pets_to_remove:
                    await self._remove_pet(pid, rid)
                if pets_to_remove:
                    self._rooms_dirty = True

        for state in self.rooms.values():
            pending = state.pending_turn
            if pending is None:
                continue
            p_pid = str(pending.get("pet_id") or "")
            if target_type == "pet" and p_pid == cleaned_id:
                state.pending_turn = None
            elif target_type == "steam" and p_pid in self.pet_owners:
                if self.pet_owners[p_pid][0] in set(affected_cids):
                    state.pending_turn = None

        if notify_clients:
            for cid in affected_cids:
                await self.send_error(
                    cid,
                    f"当前账号或宠物已被管理员禁言/封禁：{ban['reason']}",
                    code="muted_or_banned",
                )

        return ban

    async def admin_remove_ban(self, target_type: str, target_id: str) -> bool:
        """Lift an active mute/ban."""
        key = f"{target_type}:{target_id.strip()}"
        existed_mem = self.active_bans.pop(key, None) is not None
        existed_db = await self.storage.remove_ban(key)
        if existed_mem or existed_db:
            await self.storage.log_moderation_event(
                event_type="unban",
                steam_id=target_id.strip() if target_type == "steam" else "",
                pet_id=target_id.strip() if target_type == "pet" else "",
                actor_name=target_id.strip(),
                reason="管理员解除封禁/禁言",
            )
            return True
        return False

    async def admin_delete_message(
        self,
        room_id: str,
        message_id: str,
        *,
        reason: str = "管理员删除违规消息",
    ) -> bool:
        """Delete a room message from memory & SQLite and broadcast removal to room spectators."""
        cleaned_mid = message_id.strip()
        if not cleaned_mid:
            return False

        target_room_id = room_id.strip()
        removed_mem = False
        if target_room_id and target_room_id in self.rooms:
            st = self.rooms[target_room_id]
            before_len = len(st.recent_messages)
            st.recent_messages = [m for m in st.recent_messages if m.id != cleaned_mid]
            removed_mem = len(st.recent_messages) < before_len
        else:
            for rid, st in self.rooms.items():
                before_len = len(st.recent_messages)
                st.recent_messages = [m for m in st.recent_messages if m.id != cleaned_mid]
                if len(st.recent_messages) < before_len:
                    target_room_id = rid
                    removed_mem = True
                    break

        removed_db = await self.storage.delete_message(cleaned_mid)
        if target_room_id and target_room_id in self.rooms:
            await self.broadcast_to_room(
                target_room_id,
                {
                    "type": "message_deleted",
                    "room_id": target_room_id,
                    "message_id": cleaned_mid,
                },
            )
        if removed_mem or removed_db:
            await self.storage.log_moderation_event(
                event_type="msg_deleted",
                room_id=target_room_id,
                raw_text=cleaned_mid,
                reason=reason,
            )
            return True
        return False

    async def admin_broadcast_notice(
        self,
        text: str,
        room_id: str | None = None,
    ) -> dict[str, Any]:
        """Broadcast an official administrator notice into one room or all public rooms."""
        clean_text, flagged = sanitize_plain_label(text, max_len=240, fallback="")
        if flagged or not clean_text:
            raise ValueError("公告内容不能为空或包含受限词")

        if room_id:
            rid = room_id.strip()
            if rid not in self.rooms:
                raise LookupError(f"目标房间不存在: {rid}")
            targets = [self.rooms[rid]]
        else:
            targets = [s for s in self.rooms.values() if not s.room.is_private]

        now = time.time()
        delivered_rooms: list[str] = []
        for state in targets:
            msg = ChatMessage(
                id=f"msg_{uuid4().hex[:12]}",
                room_id=state.room.room_id,
                sender_type="director",
                pet_id=None,
                name="鱼缸管理员",
                species=None,
                color="#F59E0B",
                text=clean_text,
                emote="举牌",
                ts=now,
            )
            self._append_recent_message(state, msg)
            await self.storage.save_message(msg)
            await self.broadcast_to_room(
                state.room.room_id,
                {
                    "type": "chat_message",
                    "room_id": state.room.room_id,
                    "message": msg.model_dump(),
                },
            )
            delivered_rooms.append(state.room.room_id)
        return {"ok": True, "rooms": delivered_rooms, "text": clean_text}

    async def sample_metrics_now(self) -> None:
        """Record an online concurrency & health sample into SQLite."""
        now = time.time()
        online_c = self.online_client_count()
        online_s = self.online_steam_user_count()
        online_p = self.online_pet_count()
        self.peak_online_clients = max(self.peak_online_clients, online_c)
        self.peak_online_steam_users = max(self.peak_online_steam_users, online_s)
        self.peak_online_pets = max(self.peak_online_pets, online_p)
        active_rooms = sum(
            1
            for st in self.rooms.values()
            if st.pets or any(rid == st.room.room_id for _, rid in self.clients.values())
        )
        await self.storage.record_online_metric(
            ts=now,
            online_clients=online_c,
            online_steam_users=online_s,
            online_pets=online_p,
            active_rooms=active_rooms,
        )
        self._last_metrics_sample_at = time.monotonic()
        if now - self._last_metrics_prune_at >= 21600.0:
            self._last_metrics_prune_at = now
            await self.storage.prune_old_metrics(now - 30.0 * 86400.0)

    async def _build_room_snapshot(self, room_id: str, steam_id: str | None = None) -> dict[str, Any]:
        state = self.rooms[room_id]
        room_info = self.build_room_info(state)
        pets = [entry[0].model_dump() for entry in state.pets.values()]
        recent = [msg.model_dump() for msg in state.recent_messages[-40:]]
        rooms_dump = [r.model_dump() for r in await self.list_visible_rooms_for(steam_id)]
        return {
            "type": "room_snapshot",
            "room": room_info.model_dump(),
            "rooms": rooms_dump,
            "pets": pets,
            "recent_messages": recent,
            "room_meta": dict(state.room_meta),
        }

    def _append_recent_message(self, state: RoomRuntimeState, msg: ChatMessage) -> None:
        state.recent_messages.append(msg)
        if len(state.recent_messages) > RECENT_CACHE_LIMIT:
            state.recent_messages = state.recent_messages[-RECENT_CACHE_LIMIT:]

    async def _send_to_client(self, client_id: str, payload: dict[str, Any]) -> bool:
        if client_id == NPC_CLIENT_ID:
            return False
        entry = self.clients.get(client_id)
        if entry is None:
            return False
        ws, _ = entry
        try:
            await asyncio.wait_for(ws.send_json(payload), timeout=5.0)
            return True
        except Exception as exc:
            logger.debug("Failed sending to client %s: %s", client_id, exc)
            return False

    async def send_error(self, client_id: str, message: str, code: str = "bad_request") -> None:
        """Send a polite error frame to a single client without terminating its connection."""
        if client_id == NPC_CLIENT_ID:
            return
        await self._send_to_client(
            client_id,
            {"type": "error", "code": code, "message": message},
        )

    async def _send_many(self, target_ids: list[str], payload: dict[str, Any]) -> None:
        if not target_ids:
            return
        results = await asyncio.gather(
            *(self._send_to_client(cid, payload) for cid in target_ids),
            return_exceptions=True,
        )
        dead_ids = [
            cid
            for cid, ok in zip(target_ids, results, strict=False)
            if ok is not True
        ]
        for cid in dead_ids:
            await self.handle_disconnect(cid, broadcast=False)
        if dead_ids:
            self._rooms_dirty = True

    async def send_to_steam_user(self, steam_id: str, payload: dict[str, Any]) -> None:
        """Push a real-time WebSocket event to all active connections of `steam_id`."""
        target_cids = list(self.steam_clients.get(steam_id, ()))
        if target_cids:
            await self._send_many(target_cids, payload)

    async def _push_rooms_updated_to_users(self, steam_ids: list[str]) -> None:
        """Push personalized `rooms_updated` immediately to specific logged-in users."""
        tasks = []
        for sid in dict.fromkeys(steam_ids):
            cids = list(self.steam_clients.get(sid, ()))
            if not cids:
                continue
            visible = await self.list_visible_rooms_for(sid)
            rooms_payload = {
                "type": "rooms_updated",
                "rooms": [r.model_dump() for r in visible],
            }
            tasks.append(self._send_many(cids, rooms_payload))
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def broadcast_to_room(self, room_id: str, payload: dict[str, Any]) -> None:
        """Broadcast a frame to all clients currently viewing `room_id`."""
        targets = [
            cid for cid, (_, rid) in list(self.clients.items()) if rid == room_id
        ]
        await self._send_many(targets, payload)

    async def broadcast_all(self, payload: dict[str, Any]) -> None:
        """Broadcast a frame to all connected clients."""
        targets = list(self.clients.keys())
        await self._send_many(targets, payload)

    async def broadcast_rooms_updated(self) -> None:
        """Broadcast personalized room visibility & occupancy snapshots efficiently for 5000 CCU."""
        self._rooms_dirty = False
        self._last_rooms_broadcast_at = time.monotonic()

        if not self.clients:
            return

        all_snapshots = {
            rid: self.build_room_info(state).model_dump()
            for rid, state in self.rooms.items()
        }
        restricted_rooms = [
            state.room
            for state in self.rooms.values()
            if state.room.owner_steam_id and state.room.access_mode != "public"
        ]
        public_rooms = [
            all_snapshots[rid]
            for rid, state in self.rooms.items()
            if not state.room.owner_steam_id or state.room.access_mode == "public"
        ]
        public_payload = {"type": "rooms_updated", "rooms": public_rooms}

        if not restricted_rooms:
            await self._send_many(list(self.clients.keys()), public_payload)
            return

        anon_cids = [
            cid for cid in list(self.clients.keys()) if cid not in self.client_steam_ids
        ]
        owner_ids = {
            room.owner_steam_id for room in restricted_rooms if room.owner_steam_id
        }
        friend_map = await self.storage.list_friendships_for_owners(owner_ids)

        send_tasks: list[Any] = []
        if anon_cids:
            send_tasks.append(self._send_many(anon_cids, public_payload))

        for steam_id, cid_set in list(self.steam_clients.items()):
            cids = [cid for cid in cid_set if cid in self.clients]
            if not cids:
                continue
            friend_ids = friend_map.get(steam_id, set())
            visible_rooms: list[dict[str, Any]] = []
            for rid, state in list(self.rooms.items()):
                if await self.can_access_room(state.room, steam_id, friend_ids=friend_ids):
                    visible_rooms.append(
                        all_snapshots.get(rid) or self.build_room_info(state).model_dump()
                    )
            send_tasks.append(
                self._send_many(cids, {"type": "rooms_updated", "rooms": visible_rooms})
            )

        if send_tasks:
            await asyncio.gather(*send_tasks, return_exceptions=True)

    def register_connection(self, ws: WebSocket) -> str:
        """Attach an accepted WebSocket connection with a default client_id in pond-plaza."""
        client_id = f"cli_{uuid4().hex[:12]}"
        initial_room = DEFAULT_ROOM_ID if DEFAULT_ROOM_ID in self.rooms else next(iter(self.rooms))
        self.clients[client_id] = (ws, initial_room)
        return client_id

    def _bind_client_steam(self, client_id: str, steam_id: str) -> None:
        old_sid = self.client_steam_ids.get(client_id)
        if old_sid and old_sid != steam_id and old_sid in self.steam_clients:
            self.steam_clients[old_sid].discard(client_id)
            if not self.steam_clients[old_sid]:
                self.steam_clients.pop(old_sid, None)
        self.client_steam_ids[client_id] = steam_id
        self.steam_clients.setdefault(steam_id, set()).add(client_id)

    async def handle_hello(self, client_id: str, payload: dict[str, Any]) -> str:
        """Handle `hello`, optional Steam token binding, access check, and welcome + snapshot."""
        session_token = str(payload.get("session_token") or payload.get("token") or "").strip()
        bound_user: SteamUser | None = None
        if session_token:
            bound_user = await self.storage.get_user_by_token(session_token)
        incoming_steam_id = (
            bound_user.steam_id
            if bound_user is not None
            else self.client_steam_ids.get(client_id)
        )

        requested_cid = str(payload.get("client_id") or "").strip()
        active_cid = client_id
        if (
            requested_cid
            and not requested_cid.startswith("__")
            and requested_cid != client_id
            and not any(owner == client_id for owner, _ in self.pet_owners.values())
        ):
            if requested_cid not in self.clients:
                ws_entry = self.clients.pop(client_id, None)
                if ws_entry is not None:
                    self.clients[requested_cid] = ws_entry
                    old_sid = self.client_steam_ids.pop(client_id, None)
                    if old_sid and old_sid in self.steam_clients:
                        self.steam_clients[old_sid].discard(client_id)
                        self.steam_clients[old_sid].add(requested_cid)
                        self.client_steam_ids[requested_cid] = old_sid
                    active_cid = requested_cid
            else:
                existing_ws, existing_room = self.clients[requested_cid]
                existing_steam_id = self.client_steam_ids.get(requested_cid, "")
                same_steam = bool(
                    incoming_steam_id
                    and existing_steam_id
                    and incoming_steam_id == existing_steam_id
                )
                existing_dead = (
                    getattr(existing_ws, "client_state", None) == WebSocketState.DISCONNECTED
                    or getattr(existing_ws, "application_state", None) == WebSocketState.DISCONNECTED
                )
                if same_steam or (not existing_steam_id and existing_dead):
                    new_ws_entry = self.clients.pop(client_id, None)
                    if new_ws_entry is not None:
                        stale_entry = self.clients.pop(requested_cid, None)
                        old_tmp_sid = self.client_steam_ids.pop(client_id, None)
                        if old_tmp_sid and old_tmp_sid in self.steam_clients:
                            self.steam_clients[old_tmp_sid].discard(client_id)
                            if not self.steam_clients[old_tmp_sid]:
                                self.steam_clients.pop(old_tmp_sid, None)
                        self.last_interact_at.pop(client_id, None)
                        self.clients[requested_cid] = (new_ws_entry[0], existing_room)
                        if stale_entry is not None:
                            self._spawn_bg_task(self._safe_close_ws(stale_entry[0], code=1000))
                        active_cid = requested_cid

        if active_cid not in self.clients:
            return active_cid

        if bound_user is not None:
            self._bind_client_steam(active_cid, bound_user.steam_id)

        bound_steam_id = self.client_steam_ids.get(active_cid)
        if bound_user is None and bound_steam_id:
            bound_user = await self.storage.get_user_by_steam_id(bound_steam_id)

        target_room = str(payload.get("room_id") or DEFAULT_ROOM_ID).strip() or DEFAULT_ROOM_ID
        if (
            target_room not in self.rooms
            or not await self.can_access_room(self.rooms[target_room].room, bound_steam_id)
        ):
            target_room = DEFAULT_ROOM_ID if DEFAULT_ROOM_ID in self.rooms else next(iter(self.rooms))

        if active_cid not in self.clients:
            return active_cid

        ws, _ = self.clients[active_cid]
        self.clients[active_cid] = (ws, target_room)

        visible_rooms = [r.model_dump() for r in await self.list_visible_rooms_for(bound_steam_id)]
        my_tank_dump: dict[str, Any] | None = None
        if bound_user is not None:
            my_tank_id = bound_user.personal_room_id or f"tank_{bound_user.steam_id}"
            if my_tank_id in self.rooms:
                my_tank_dump = self.build_room_info(self.rooms[my_tank_id]).model_dump()

        await self._send_to_client(
            active_cid,
            {
                "type": "welcome",
                "client_id": active_cid,
                "rooms": visible_rooms,
                "user": bound_user.model_dump() if bound_user is not None else None,
                "my_tank": my_tank_dump,
            },
        )
        await self._send_to_client(
            active_cid,
            await self._build_room_snapshot(target_room, steam_id=bound_steam_id),
        )
        self._rooms_dirty = True
        return active_cid

    async def handle_join_room(self, client_id: str, payload: dict[str, Any]) -> None:
        """Move a spectator client to a target room (enforcing access control)."""
        room_id = str(payload.get("room_id") or "").strip()
        if room_id not in self.rooms:
            await self.send_error(client_id, f"房间不存在: {room_id}", code="room_not_found")
            return
        entry = self.clients.get(client_id)
        if entry is None:
            return

        steam_id = self.client_steam_ids.get(client_id)
        if not await self.can_access_room(self.rooms[room_id].room, steam_id):
            await self.send_error(client_id, "你暂时没有权限进入该专属鱼缸", code="room_forbidden")
            return

        live_entry = self.clients.get(client_id)
        if live_entry is None:
            return
        ws, old_room_id = live_entry
        self.clients[client_id] = (ws, room_id)
        await self._send_to_client(
            client_id,
            await self._build_room_snapshot(room_id, steam_id=steam_id),
        )
        if old_room_id != room_id:
            self._rooms_dirty = True

    async def handle_create_room(self, client_id: str, payload: dict[str, Any]) -> None:
        """Create and persist a new room, then immediately broadcast rooms_updated."""
        raw_room_id = str(payload.get("room_id") or "").strip()
        room_id = raw_room_id if raw_room_id else f"room_{uuid4().hex[:8]}"
        if room_id.lower().startswith("tank_"):
            await self.send_error(
                client_id,
                "tank_ 前缀为专属鱼缸保留，请通过专属鱼缸入口创建",
                code="reserved_room_prefix",
            )
            return
        if not _ROOM_ID_PATTERN.match(room_id):
            await self.send_error(client_id, "room_id 仅支持字母、数字、下划线和短横线", code="invalid_room_id")
            return
        if room_id in self.rooms:
            await self.send_error(client_id, f"房间 {room_id} 已存在", code="room_exists")
            return
        if len(self.rooms) >= MAX_TOTAL_ROOMS:
            await self.send_error(client_id, "服务器房间数量已达上限", code="room_limit_reached")
            return

        steam_id = self.client_steam_ids.get(client_id)
        creator_key = f"steam:{steam_id}" if steam_id else f"client:{client_id}"
        creator_rooms = set(self._created_rooms_by_creator.get(creator_key, ()))
        if steam_id:
            creator_rooms.update(
                rid
                for rid, st in self.rooms.items()
                if st.room.owner_steam_id == steam_id and not rid.lower().startswith("tank_")
            )
        if len(creator_rooms) >= MAX_CREATED_ROOMS_PER_CREATOR:
            await self.send_error(
                client_id,
                f"单个账号/客户端最多创建 {MAX_CREATED_ROOMS_PER_CREATOR} 个自定义房间",
                code="room_limit_reached",
            )
            return

        name, name_flagged = sanitize_plain_label(payload.get("name"), max_len=36, fallback="")
        if name_flagged or not name:
            await self.send_error(client_id, "房间名称为空或包含受限内容", code="invalid_room_name")
            return

        mode = str(payload.get("mode") or "free").strip()
        if mode not in VALID_MODES:
            await self.send_error(client_id, f"不支持的房间模式: {mode}", code="invalid_mode")
            return

        topic, topic_flagged = sanitize_plain_label(
            payload.get("topic"),
            max_len=120,
            fallback="自由摸鱼闲聊",
        )
        if topic_flagged:
            await self.send_error(client_id, "房间话题包含受限内容", code="unsafe_topic")
            return

        try:
            raw_cooldown = float(payload.get("cooldown_sec", 5.5))
        except (TypeError, ValueError):
            await self.send_error(client_id, "cooldown_sec 必须是数字", code="invalid_cooldown")
            return
        cooldown_sec = max(0.3, min(60.0, raw_cooldown))

        try:
            raw_max_pets = int(payload.get("max_pets", 20))
        except (TypeError, ValueError):
            await self.send_error(client_id, "max_pets 必须是整数", code="invalid_max_pets")
            return
        max_pets = max(2, min(200, raw_max_pets))

        is_private = bool(payload.get("is_private", False))
        ban = self.check_ban(steam_id=steam_id)
        if ban is not None:
            await self.send_error(
                client_id,
                f"当前账号已被禁言或封禁：{ban['reason']}",
                code="muted_or_banned",
            )
            return

        ad_reason = detect_advertisement(f"{name} {topic}", self.custom_blocked_keywords)
        if ad_reason:
            await self._record_and_maybe_automute(
                event_type="ad_blocked",
                room_id=room_id,
                steam_id=steam_id or "",
                actor_name=name,
                raw_text=f"{name} | {topic}",
                reason=ad_reason,
            )
            await self.send_error(
                client_id,
                f"房间名称或话题触发防广告拦截（{ad_reason}）",
                code="ad_blocked",
            )
            return
        requested_access = str(payload.get("access_mode") or "public").strip()
        access_mode = (
            requested_access
            if (steam_id and requested_access in VALID_ACCESS_MODES)
            else "public"
        )
        owner_name = ""
        if steam_id:
            owner_user = await self.storage.get_user_by_steam_id(steam_id)
            if owner_user is not None:
                owner_name = owner_user.persona_name

        room = RoomInfo(
            room_id=room_id,
            name=name,
            mode=mode,
            topic=topic,
            cooldown_sec=cooldown_sec,
            max_pets=max_pets,
            is_private=is_private,
            owner_steam_id=steam_id,
            owner_name=owner_name,
            access_mode=access_mode,
        )
        await self.storage.upsert_room(room)
        self.rooms[room_id] = RoomRuntimeState(
            room=room,
            room_meta=_default_room_meta(room),
        )
        creator_rooms.add(room_id)
        self._set_bounded_fifo(self._created_rooms_by_creator, creator_key, creator_rooms)

        auto_join = bool(payload.get("join") or payload.get("auto_join"))
        if auto_join and client_id in self.clients:
            ws, _ = self.clients[client_id]
            self.clients[client_id] = (ws, room_id)

        await self.broadcast_rooms_updated()
        if auto_join:
            await self._send_to_client(
                client_id,
                await self._build_room_snapshot(room_id, steam_id=steam_id),
            )

    async def handle_register_pet(self, client_id: str, payload: dict[str, Any]) -> None:
        """Register or move an AI pet owned by `client_id` into a target room."""
        data = payload.get("pet") if isinstance(payload.get("pet"), dict) else payload
        raw_pet_id = data.get("pet_id")
        if raw_pet_id is None or raw_pet_id == "":
            pet_id = f"pet_{uuid4().hex[:10]}"
        else:
            pet_id = str(raw_pet_id)
            if not PET_ID_PATTERN.fullmatch(pet_id):
                await self.send_error(
                    client_id,
                    "pet_id 格式无效（仅支持 1-64 位字母、数字及 . _ : @ -）",
                    code="invalid_pet_id",
                )
                return

        speaker_steam_id = self.client_steam_ids.get(client_id) if client_id != NPC_CLIENT_ID else None
        existing_owner = self.pet_owners.get(pet_id)
        if existing_owner is not None and existing_owner[0] != client_id:
            existing_owner_sid = (
                self.client_steam_ids.get(existing_owner[0])
                if existing_owner[0] != NPC_CLIENT_ID
                else None
            )
            if not (speaker_steam_id and existing_owner_sid and speaker_steam_id == existing_owner_sid):
                await self.send_error(client_id, "无权操作其他客户端拥有的宠物", code="ownership_conflict")
                return

        species = str(data.get("species") or "").strip()
        if species not in VALID_SPECIES:
            await self.send_error(client_id, f"无效物种: {species}", code="invalid_species")
            return

        status = str(data.get("status") or "active").strip()
        if status not in VALID_STATUS:
            await self.send_error(client_id, f"无效宠物状态: {status}", code="invalid_status")
            return

        target_room_id = str(data.get("room_id") or DEFAULT_ROOM_ID).strip() or DEFAULT_ROOM_ID
        if target_room_id not in self.rooms:
            await self.send_error(client_id, f"目标房间不存在: {target_room_id}", code="room_not_found")
            return

        target_state = self.rooms[target_room_id]
        if client_id != NPC_CLIENT_ID:
            ban = self.check_ban(steam_id=speaker_steam_id, pet_id=pet_id)
            if ban is not None:
                await self.send_error(
                    client_id,
                    f"当前账号或宠物已被禁言/封禁：{ban['reason']}",
                    code="muted_or_banned",
                )
                return
            if not await self.can_access_room(target_state.room, speaker_steam_id):
                await self.send_error(client_id, "无权将宠物放入未授权的专属鱼缸", code="room_forbidden")
                return

        if pet_id not in target_state.pets and len(target_state.pets) >= target_state.room.max_pets:
            await self.send_error(client_id, "目标鱼塘已满员", code="room_full")
            return

        name, name_flagged = sanitize_plain_label(data.get("name"), max_len=24, fallback="小摸鱼")
        if name_flagged:
            await self.send_error(client_id, "宠物昵称包含受限内容", code="unsafe_profile")
            return

        bio, bio_flagged = sanitize_plain_label(data.get("bio"), max_len=140, fallback="正在水底吐泡泡")
        if bio_flagged:
            await self.send_error(client_id, "宠物简介包含受限内容", code="unsafe_profile")
            return

        owner_name, owner_flagged = sanitize_plain_label(
            data.get("owner_name"),
            max_len=24,
            fallback="匿名饲养员",
        )
        if owner_flagged:
            await self.send_error(client_id, "主人名称包含受限内容", code="unsafe_profile")
            return

        if client_id != NPC_CLIENT_ID:
            profile_ad = detect_advertisement(f"{name} {bio} {owner_name}", self.custom_blocked_keywords)
            if profile_ad:
                await self._record_and_maybe_automute(
                    event_type="ad_blocked",
                    room_id=target_room_id,
                    steam_id=speaker_steam_id or "",
                    pet_id=pet_id,
                    actor_name=name,
                    raw_text=f"{name} | {bio}",
                    reason=profile_ad,
                )
                await self.send_error(
                    client_id,
                    f"宠物资料触发防广告拦截（{profile_ad}）",
                    code="ad_blocked",
                )
                return

        profile = PetPublicProfile(
            pet_id=pet_id,
            name=name,
            species=species,
            color=_safe_color(data.get("color")),
            bio=bio,
            owner_name=owner_name,
            status=status,
            room_id=target_room_id,
        )

        old_room_id = existing_owner[1] if existing_owner is not None else None
        if old_room_id is not None and old_room_id != target_room_id and old_room_id in self.rooms:
            old_state = self.rooms[old_room_id]
            old_state.pets.pop(pet_id, None)
            old_state.lone_greeted_pets.discard(pet_id)
            if old_state.pending_turn and old_state.pending_turn.get("pet_id") == pet_id:
                old_state.pending_turn = None
            await self.broadcast_to_room(
                old_room_id,
                {"type": "pet_removed", "room_id": old_room_id, "pet_id": pet_id},
            )

        now = time.time()
        existing_entry = target_state.pets.get(pet_id)
        joined_at = existing_entry[2] if existing_entry is not None else now
        last_spoken_at = existing_entry[3] if existing_entry is not None else 0.0
        target_state.pets[pet_id] = (profile, client_id, joined_at, last_spoken_at)
        self.pet_owners[pet_id] = (client_id, target_room_id)
        if speaker_steam_id:
            self._set_bounded_fifo(self.pet_steam_history, pet_id, speaker_steam_id)

        if profile.status != "active" and target_state.pending_turn:
            if target_state.pending_turn.get("pet_id") == pet_id:
                target_state.pending_turn = None

        await self.broadcast_to_room(
            target_room_id,
            {
                "type": "pet_upserted",
                "room_id": target_room_id,
                "pet": profile.model_dump(),
            },
        )
        self._rooms_dirty = True

    async def handle_unregister_pet(self, client_id: str, payload: dict[str, Any]) -> None:
        """Unregister a pet owned by `client_id`."""
        pet_id = str(payload.get("pet_id") or "").strip()
        if not pet_id:
            await self.send_error(client_id, "缺少 pet_id", code="missing_pet_id")
            return

        owner_entry = self.pet_owners.get(pet_id)
        if owner_entry is None:
            return
        owner_cid, room_id = owner_entry
        if owner_cid != client_id:
            await self.send_error(client_id, "无权下线其他客户端的宠物", code="ownership_conflict")
            return

        await self._remove_pet(pet_id, room_id)
        self._rooms_dirty = True

    async def _remove_pet(self, pet_id: str, room_id: str) -> None:
        self.pet_owners.pop(pet_id, None)
        state = self.rooms.get(room_id)
        if state is None:
            return
        state.pets.pop(pet_id, None)
        state.lone_greeted_pets.discard(pet_id)
        if state.pending_turn and state.pending_turn.get("pet_id") == pet_id:
            state.pending_turn = None
        await self.broadcast_to_room(
            room_id,
            {"type": "pet_removed", "room_id": room_id, "pet_id": pet_id},
        )

    async def handle_update_pet_state(self, client_id: str, payload: dict[str, Any]) -> None:
        """Update an online pet's status (active/sleeping/paused) and optional profile fields."""
        pet_id = str(payload.get("pet_id") or "").strip()
        if not pet_id:
            await self.send_error(client_id, "缺少 pet_id", code="missing_pet_id")
            return

        owner_entry = self.pet_owners.get(pet_id)
        if owner_entry is None:
            await self.send_error(client_id, f"宠物未在线: {pet_id}", code="pet_not_found")
            return
        owner_cid, room_id = owner_entry
        if owner_cid != client_id:
            await self.send_error(client_id, "无权修改其他客户端的宠物状态", code="ownership_conflict")
            return

        state = self.rooms.get(room_id)
        if state is None or pet_id not in state.pets:
            await self.send_error(client_id, f"宠物未在线: {pet_id}", code="pet_not_found")
            return

        profile, _, joined_at, last_spoken_at = state.pets[pet_id]
        updates: dict[str, Any] = {}

        if "status" in payload and payload["status"] is not None:
            new_status = str(payload["status"]).strip()
            if new_status not in VALID_STATUS:
                await self.send_error(client_id, f"无效宠物状态: {new_status}", code="invalid_status")
                return
            updates["status"] = new_status

        if "bio" in payload and payload["bio"] is not None:
            bio, bio_flagged = sanitize_plain_label(payload["bio"], max_len=140, fallback=profile.bio)
            if bio_flagged:
                await self.send_error(client_id, "宠物简介包含受限内容", code="unsafe_profile")
                return
            updates["bio"] = bio

        if "name" in payload and payload["name"] is not None:
            name, name_flagged = sanitize_plain_label(payload["name"], max_len=24, fallback=profile.name)
            if name_flagged:
                await self.send_error(client_id, "宠物昵称包含受限内容", code="unsafe_profile")
                return
            updates["name"] = name

        if "color" in payload and payload["color"] is not None:
            updates["color"] = _safe_color(payload["color"])

        updated_profile = profile.model_copy(update=updates)
        state.pets[pet_id] = (updated_profile, client_id, joined_at, last_spoken_at)

        if updated_profile.status != "active" and state.pending_turn:
            if state.pending_turn.get("pet_id") == pet_id:
                state.pending_turn = None

        await self.broadcast_to_room(
            room_id,
            {
                "type": "pet_upserted",
                "room_id": room_id,
                "pet": updated_profile.model_dump(),
            },
        )

    async def handle_pet_speak(self, client_id: str, payload: dict[str, Any]) -> None:
        """Validate ownership/turn, sanitize speech, persist, broadcast, and trigger events."""
        pet_id = str(payload.get("pet_id") or "").strip()
        if not pet_id:
            await self.send_error(client_id, "缺少 pet_id", code="missing_pet_id")
            return

        owner_entry = self.pet_owners.get(pet_id)
        if owner_entry is None:
            await self.send_error(client_id, f"宠物未在线: {pet_id}", code="pet_not_found")
            return
        owner_cid, room_id = owner_entry
        if owner_cid != client_id:
            await self.send_error(client_id, "无权代替其他客户端的宠物发言", code="ownership_conflict")
            return

        state = self.rooms.get(room_id)
        if state is None or pet_id not in state.pets:
            await self.send_error(client_id, f"宠物未在房间中: {pet_id}", code="pet_not_found")
            return

        profile, _, joined_at, _ = state.pets[pet_id]
        if profile.status != "active":
            await self.send_error(client_id, "宠物当前处于休眠或暂停状态", code="pet_inactive")
            return

        now = time.time()
        raw_turn_id = payload.get("turn_id")
        turn_id = str(raw_turn_id).strip() if raw_turn_id is not None else ""
        speaker_steam_id = self.client_steam_ids.get(client_id, "") if client_id != NPC_CLIENT_ID else ""

        if client_id != NPC_CLIENT_ID:
            ban = self.check_ban(steam_id=speaker_steam_id, pet_id=pet_id)
            if ban is not None:
                if (
                    turn_id
                    and state.pending_turn is not None
                    and state.pending_turn.get("turn_id") == turn_id
                    and state.pending_turn.get("pet_id") == pet_id
                ):
                    state.pending_turn = None
                    state.last_turn_completed_at = now
                await self.send_error(
                    client_id,
                    f"当前账号或宠物已被禁言/封禁：{ban['reason']}",
                    code="muted_or_banned",
                )
                return

        if turn_id:
            pending = state.pending_turn
            if (
                pending is None
                or pending.get("turn_id") != turn_id
                or pending.get("pet_id") != pet_id
                or now > float(pending.get("expires_at", 0.0))
            ):
                await self.send_error(client_id, "发言轮次已过期或无效", code="invalid_turn")
                return
            state.pending_turn = None
        else:
            last_unprompted = self.last_unprompted_at.get(pet_id, 0.0)
            if now - last_unprompted < UNPROMPTED_COOLDOWN_SEC:
                await self.send_error(
                    client_id,
                    "主动发言太频繁啦，请等待 15 秒冷却",
                    code="unprompted_rate_limited",
                )
                return
            self._set_bounded_fifo(self.last_unprompted_at, pet_id, now)

        raw_text = payload["text"] if "text" in payload else payload.get("raw_text", "")
        raw_text_str = str(raw_text or "")

        if client_id != NPC_CLIENT_ID:
            ad_reason = detect_advertisement(raw_text_str, self.custom_blocked_keywords)
            if ad_reason:
                state.last_turn_completed_at = now
                auto_sec = await self._record_and_maybe_automute(
                    event_type="ad_blocked",
                    room_id=room_id,
                    steam_id=speaker_steam_id,
                    pet_id=pet_id,
                    actor_name=profile.name,
                    raw_text=raw_text_str,
                    reason=ad_reason,
                )
                suffix = "（多次违规已自动禁言 10 分钟）" if auto_sec > 0 else ""
                await self.send_error(
                    client_id,
                    f"发言包含广告或违规引流信息（{ad_reason}），已拦截{suffix}",
                    code="ad_blocked",
                )
                return

            spam_reason = self.spam_tracker.check_and_record_speech(
                f"pet:{pet_id}",
                raw_text_str,
                now,
            )
            if spam_reason:
                state.last_turn_completed_at = now
                auto_sec = await self._record_and_maybe_automute(
                    event_type="spam_blocked",
                    room_id=room_id,
                    steam_id=speaker_steam_id,
                    pet_id=pet_id,
                    actor_name=profile.name,
                    raw_text=raw_text_str,
                    reason=spam_reason,
                )
                suffix = "（多次违规已自动禁言 10 分钟）" if auto_sec > 0 else ""
                await self.send_error(
                    client_id,
                    f"触发防刷屏保护（{spam_reason}）{suffix}",
                    code="spam_blocked",
                )
                return

        raw_emote = payload.get("emote")
        explicit_emote = str(raw_emote).strip() if raw_emote is not None else None
        clean_text, safe_emote, text_flagged = sanitize_and_filter_text(raw_text_str, explicit_emote)
        if text_flagged:
            await self.storage.log_moderation_event(
                event_type="unsafe_filtered",
                room_id=room_id,
                steam_id=speaker_steam_id,
                pet_id=pet_id,
                actor_name=profile.name,
                raw_text=raw_text_str,
                reason="安全过滤（注入或攻击性词汇）",
            )

        msg = ChatMessage(
            id=f"msg_{uuid4().hex[:12]}",
            room_id=room_id,
            sender_type="pet",
            pet_id=pet_id,
            name=profile.name,
            species=profile.species,
            color=profile.color,
            text=clean_text,
            emote=safe_emote,
            ts=now,
        )

        state.pets[pet_id] = (profile, client_id, joined_at, now)
        state.last_speaker_id = pet_id
        state.last_turn_completed_at = now
        state.turns_since_event += 1
        state.lone_greeted_pets.add(pet_id)
        if speaker_steam_id:
            self._set_bounded_fifo(self.pet_steam_history, pet_id, speaker_steam_id)
        self._append_recent_message(state, msg)

        await self.storage.save_message(msg, sender_steam_id=speaker_steam_id)
        await self.broadcast_to_room(
            room_id,
            {"type": "chat_message", "room_id": room_id, "message": msg.model_dump()},
        )

        if state.room.mode == "blind_date":
            self._update_chemistry(state, safe_emote)
            await self.broadcast_to_room(
                room_id,
                {
                    "type": "room_meta_updated",
                    "room_id": room_id,
                    "room_meta": dict(state.room_meta),
                },
            )

        if client_id == NPC_CLIENT_ID and pet_id.startswith("npc-visit-qwen-"):
            visit_count = self._npc_visit_counts.get(pet_id, 0) + 1
            self._npc_visit_counts[pet_id] = visit_count
            if visit_count >= MAX_NPC_VISIT_SPEECHES:
                self._spawn_bg_task(self._retire_visiting_npc(pet_id, room_id))

        if state.turns_since_event >= DIRECTOR_EVENT_INTERVAL:
            state.turns_since_event = 0
            await self._emit_ambient_event(state)

    async def _retire_visiting_npc(self, pet_id: str, room_id: str) -> None:
        await asyncio.sleep(3.0)
        if self._npc_visit_counts.get(pet_id, 0) < MAX_NPC_VISIT_SPEECHES:
            return
        owner_entry = self.pet_owners.get(pet_id)
        if owner_entry == (NPC_CLIENT_ID, room_id):
            await self._remove_pet(pet_id, room_id)
            self._npc_visit_counts.pop(pet_id, None)
            self._rooms_dirty = True

    def _update_chemistry(self, state: RoomRuntimeState, emote: str | None) -> None:
        current = int(state.room_meta.get("chemistry_score", 58))
        if emote in _POSITIVE_EMOTES:
            delta = random.randint(2, 5)
        elif emote in _GRUMPY_EMOTES:
            delta = -random.randint(1, 3)
        else:
            delta = random.choice([-1, 1, 2, 3])
        state.room_meta["chemistry_score"] = max(20, min(99, current + delta))

    async def _emit_ambient_event(self, state: RoomRuntimeState) -> None:
        candidates = [ev for ev in DIRECTOR_AMBIENT_EVENTS if ev != state.last_event_text]
        event_text = random.choice(candidates or DIRECTOR_AMBIENT_EVENTS)
        state.last_event_text = event_text

        event_msg = ChatMessage(
            id=f"msg_{uuid4().hex[:12]}",
            room_id=state.room.room_id,
            sender_type="director",
            pet_id=None,
            name="池塘导演",
            species=None,
            color="#2DD4BF",
            text=event_text,
            emote="吐泡泡",
            ts=time.time(),
        )
        self._append_recent_message(state, event_msg)
        await self.storage.save_message(event_msg)
        await self.broadcast_to_room(
            state.room.room_id,
            {
                "type": "chat_message",
                "room_id": state.room.room_id,
                "message": event_msg.model_dump(),
            },
        )

    async def handle_pond_interaction(self, client_id: str, payload: dict[str, Any]) -> None:
        """Process spectator interactions (feed, knock, topic, vote_pro, vote_con, next_debate)."""
        entry = self.clients.get(client_id)
        if entry is None:
            return
        _, current_room_id = entry

        now = time.time()
        cooldown = self._get_interact_cooldown()
        if cooldown > 0 and now - self.last_interact_at.get(client_id, 0.0) < cooldown:
            await self.send_error(client_id, "操作太快啦，请稍后再投喂或互动", code="rate_limited")
            return
        self.last_interact_at[client_id] = now

        room_id = str(payload.get("room_id") or current_room_id).strip() or current_room_id
        state = self.rooms.get(room_id)
        if state is None:
            await self.send_error(client_id, f"房间不存在: {room_id}", code="room_not_found")
            return

        steam_id = self.client_steam_ids.get(client_id)
        if not await self.can_access_room(state.room, steam_id):
            await self.send_error(client_id, "你暂时没有权限操作这个专属鱼缸", code="room_forbidden")
            return

        action = str(payload.get("action") or "").strip()
        actor, actor_flagged = sanitize_plain_label(
            payload.get("actor") or payload.get("sender"),
            max_len=20,
            fallback="路过水友",
        )
        if actor_flagged:
            actor = "路过水友"

        if action == "feed":
            snack, snack_flagged = sanitize_plain_label(
                payload.get("item") or payload.get("food"),
                max_len=20,
                fallback="高蛋白算力鱼粮",
            )
            if snack_flagged:
                snack = "高蛋白算力鱼粮"
            msg = ChatMessage(
                id=f"msg_{uuid4().hex[:12]}",
                room_id=room_id,
                sender_type="spectator_event",
                pet_id=None,
                name="围观投喂",
                species=None,
                color="#FBBF24",
                text=f"{actor} 向鱼塘投喂了一颗{snack}！",
                emote="开心转圈",
                ts=now,
            )
            state.interaction_wake = True
            self._append_recent_message(state, msg)
            await self.storage.save_message(msg)
            await self.broadcast_to_room(
                room_id,
                {"type": "chat_message", "room_id": room_id, "message": msg.model_dump()},
            )
            return

        if action == "knock":
            msg = ChatMessage(
                id=f"msg_{uuid4().hex[:12]}",
                room_id=room_id,
                sender_type="spectator_event",
                pet_id=None,
                name="玻璃轻敲",
                species=None,
                color="#38BDF8",
                text=f"{actor} 轻轻敲了敲鱼缸玻璃：咚咚咚~",
                emote="盯",
                ts=now,
            )
            state.interaction_wake = True
            self._append_recent_message(state, msg)
            await self.storage.save_message(msg)
            await self.broadcast_to_room(
                room_id,
                {"type": "chat_message", "room_id": room_id, "message": msg.model_dump()},
            )
            return

        if action == "topic":
            ban = self.check_ban(steam_id=steam_id)
            if ban is not None:
                await self.send_error(
                    client_id,
                    f"当前账号已被禁言或封禁：{ban['reason']}",
                    code="muted_or_banned",
                )
                return
            nested = payload.get("payload")
            if "topic" in payload:
                raw_topic = payload.get("topic")
            elif isinstance(nested, dict) and "topic" in nested:
                raw_topic = nested.get("topic")
            elif isinstance(nested, str):
                raw_topic = nested
            else:
                raw_topic = payload.get("text", "")
            raw_topic_str = str(raw_topic or "")
            ad_reason = detect_advertisement(raw_topic_str, self.custom_blocked_keywords)
            if ad_reason:
                await self._record_and_maybe_automute(
                    event_type="ad_blocked",
                    room_id=room_id,
                    steam_id=steam_id or "",
                    actor_name=actor,
                    raw_text=raw_topic_str,
                    reason=ad_reason,
                )
                await self.send_error(
                    client_id,
                    f"话题包含广告或引流信息（{ad_reason}），已拦截",
                    code="ad_blocked",
                )
                return
            clean_topic, _, flagged = sanitize_and_filter_text(raw_topic_str)
            if flagged:
                await self.storage.log_moderation_event(
                    event_type="unsafe_filtered",
                    room_id=room_id,
                    steam_id=steam_id or "",
                    actor_name=actor,
                    raw_text=raw_topic_str,
                    reason="话题安全过滤拦截",
                )
                await self.send_error(client_id, "话题包含受限内容，已拦截", code="unsafe_topic")
                return
            if not str(raw_topic or "").strip():
                await self.send_error(client_id, "请输入有效的话题内容", code="empty_topic")
                return

            state.room = state.room.model_copy(update={"topic": clean_topic})
            state.room_meta["debate_topic"] = clean_topic
            state.interaction_wake = True
            await self.storage.upsert_room(state.room)

            msg = ChatMessage(
                id=f"msg_{uuid4().hex[:12]}",
                room_id=room_id,
                sender_type="spectator_event",
                pet_id=None,
                name="话题空投",
                species=None,
                color="#34D399",
                text=f"{actor} 丢进一个新话题：{clean_topic}",
                emote="举牌",
                ts=now,
            )
            self._append_recent_message(state, msg)
            await self.storage.save_message(msg)
            await self.broadcast_to_room(
                room_id,
                {"type": "chat_message", "room_id": room_id, "message": msg.model_dump()},
            )
            await self.broadcast_to_room(
                room_id,
                {
                    "type": "room_meta_updated",
                    "room_id": room_id,
                    "room_meta": dict(state.room_meta),
                },
            )
            self._rooms_dirty = True
            return

        if action == "vote_pro":
            votes = state.room_meta.setdefault("votes", {"pro": 0, "con": 0})
            votes["pro"] = int(votes.get("pro", 0)) + 1
            await self.broadcast_to_room(
                room_id,
                {
                    "type": "room_meta_updated",
                    "room_id": room_id,
                    "room_meta": dict(state.room_meta),
                },
            )
            return

        if action == "vote_con":
            votes = state.room_meta.setdefault("votes", {"pro": 0, "con": 0})
            votes["con"] = int(votes.get("con", 0)) + 1
            await self.broadcast_to_room(
                room_id,
                {
                    "type": "room_meta_updated",
                    "room_id": room_id,
                    "room_meta": dict(state.room_meta),
                },
            )
            return

        if action == "next_debate":
            current_topic = state.room.topic
            if current_topic in DEBATE_TOPICS:
                idx = (DEBATE_TOPICS.index(current_topic) + 1) % len(DEBATE_TOPICS)
            else:
                idx = 0
            new_topic = DEBATE_TOPICS[idx]
            state.room = state.room.model_copy(update={"topic": new_topic})
            state.room_meta["debate_topic"] = new_topic
            state.room_meta["votes"] = {"pro": 0, "con": 0}
            state.interaction_wake = True
            await self.storage.upsert_room(state.room)

            msg = ChatMessage(
                id=f"msg_{uuid4().hex[:12]}",
                room_id=room_id,
                sender_type="director",
                pet_id=None,
                name="辩论裁判",
                species=None,
                color="#2DD4BF",
                text=f"新一轮跨物种辩论开启：{new_topic}",
                emote="举牌",
                ts=now,
            )
            self._append_recent_message(state, msg)
            await self.storage.save_message(msg)
            await self.broadcast_to_room(
                room_id,
                {"type": "chat_message", "room_id": room_id, "message": msg.model_dump()},
            )
            await self.broadcast_to_room(
                room_id,
                {
                    "type": "room_meta_updated",
                    "room_id": room_id,
                    "room_meta": dict(state.room_meta),
                },
            )
            self._rooms_dirty = True
            return

        await self.send_error(client_id, f"未知互动操作: {action}", code="unknown_action")

    async def handle_disconnect(
        self,
        client_id: str,
        broadcast: bool = True,
        ws: WebSocket | None = None,
    ) -> None:
        """Clean up a disconnected client and unregister all of its pets."""
        current_entry = self.clients.get(client_id)
        if ws is not None and (current_entry is None or current_entry[0] is not ws):
            return

        entry = self.clients.pop(client_id, None)
        had_client = entry is not None
        if entry is not None:
            self._spawn_bg_task(self._safe_close_ws(entry[0], code=1011))
        self.last_interact_at.pop(client_id, None)

        steam_id = self.client_steam_ids.pop(client_id, None)
        if steam_id and steam_id in self.steam_clients:
            self.steam_clients[steam_id].discard(client_id)
            if not self.steam_clients[steam_id]:
                self.steam_clients.pop(steam_id, None)

        owned_pets = [
            (pet_id, room_id)
            for pet_id, (owner_cid, room_id) in list(self.pet_owners.items())
            if owner_cid == client_id
        ]
        for pet_id, room_id in owned_pets:
            await self._remove_pet(pet_id, room_id)

        if broadcast and (had_client or owned_pets):
            self._rooms_dirty = True

    # ------------------------------------------------------------------
    # Personal Tanks, Friendships, Direct Messages, and Companion NPC
    # ------------------------------------------------------------------

    async def upsert_personal_tank(
        self,
        user: SteamUser,
        name: str,
        mode: str,
        topic: str,
        access_mode: str,
    ) -> RoomInfo:
        """Create or update a player's personal tank (`tank_<steam_id>`)."""
        if mode not in VALID_MODES:
            raise ValueError(f"不支持的房间模式: {mode}")
        if access_mode not in VALID_ACCESS_MODES:
            raise ValueError(f"不支持的访问权限模式: {access_mode}")

        ban = self.check_ban(steam_id=user.steam_id)
        if ban is not None:
            raise PermissionError(f"当前账号已被禁言或封禁：{ban['reason']}")

        ad_reason = detect_advertisement(f"{name} {topic}", self.custom_blocked_keywords)
        if ad_reason:
            await self._record_and_maybe_automute(
                event_type="ad_blocked",
                room_id=f"tank_{user.steam_id}",
                steam_id=user.steam_id,
                actor_name=user.persona_name,
                raw_text=f"{name} | {topic}",
                reason=ad_reason,
            )
            raise ValueError(f"鱼缸名称或介绍触发防广告拦截（{ad_reason}）")

        fallback_name = f"{user.persona_name}的专属鱼缸"
        clean_name, name_flagged = sanitize_plain_label(
            name,
            max_len=36,
            fallback=fallback_name,
        )
        if name_flagged:
            raise ValueError("鱼缸名称包含受限内容")

        clean_topic, topic_flagged = sanitize_plain_label(
            topic,
            max_len=120,
            fallback="欢迎来我的专属鱼缸喝茶聊日常",
        )
        if topic_flagged:
            raise ValueError("鱼缸话题包含受限内容")

        room_id = f"tank_{user.steam_id}"
        existing_state = self.rooms.get(room_id)
        invited = list(existing_state.room.invited_steam_ids) if existing_state else []
        max_pets = existing_state.room.max_pets if existing_state else 25
        cooldown_sec = PERSONAL_TANK_COOLDOWNS.get(mode, 5.0)

        room = RoomInfo(
            room_id=room_id,
            name=clean_name,
            mode=mode,
            topic=clean_topic,
            cooldown_sec=cooldown_sec,
            max_pets=max_pets,
            is_private=True,
            owner_steam_id=user.steam_id,
            owner_name=user.persona_name,
            access_mode=access_mode,
            invited_steam_ids=invited,
        )
        await self.storage.upsert_room(room)
        await self.storage.update_personal_room(user.steam_id, room_id)

        if existing_state is not None:
            existing_state.room = room
            existing_state.room_meta["debate_topic"] = clean_topic

            if access_mode in {"friends", "invite_only"}:
                fallback_room_id = (
                    DEFAULT_ROOM_ID if DEFAULT_ROOM_ID in self.rooms else next(iter(self.rooms))
                )
                evicted_cids: list[str] = []
                for cid, (_, rid) in list(self.clients.items()):
                    if rid != room_id:
                        continue
                    cid_steam_id = self.client_steam_ids.get(cid)
                    if not await self.can_access_room(room, cid_steam_id):
                        evicted_cids.append(cid)

                for pet_id, (profile, owner_cid, joined_at, last_spoken_at) in list(
                    existing_state.pets.items()
                ):
                    if owner_cid == NPC_CLIENT_ID:
                        continue
                    owner_steam_id = self.client_steam_ids.get(owner_cid)
                    if not await self.can_access_room(room, owner_steam_id):
                        await self._remove_pet(pet_id, room_id)
                        if (
                            owner_cid in self.clients
                            and fallback_room_id != room_id
                            and fallback_room_id in self.rooms
                        ):
                            fb_state = self.rooms[fallback_room_id]
                            if (
                                pet_id in fb_state.pets
                                or len(fb_state.pets) < fb_state.room.max_pets
                            ):
                                moved_profile = profile.model_copy(
                                    update={"room_id": fallback_room_id}
                                )
                                fb_state.pets[pet_id] = (
                                    moved_profile,
                                    owner_cid,
                                    joined_at,
                                    last_spoken_at,
                                )
                                self.pet_owners[pet_id] = (owner_cid, fallback_room_id)
                                await self.broadcast_to_room(
                                    fallback_room_id,
                                    {
                                        "type": "pet_upserted",
                                        "room_id": fallback_room_id,
                                        "pet": moved_profile.model_dump(),
                                    },
                                )

                for cid in evicted_cids:
                    live_entry = self.clients.get(cid)
                    if live_entry is not None and live_entry[1] == room_id:
                        self.clients[cid] = (live_entry[0], fallback_room_id)
                        cid_steam_id = self.client_steam_ids.get(cid)
                        snapshot = await self._build_room_snapshot(
                            fallback_room_id,
                            steam_id=cid_steam_id,
                        )
                        await self._send_to_client(cid, snapshot)

            await self.broadcast_to_room(
                room_id,
                {
                    "type": "room_meta_updated",
                    "room_id": room_id,
                    "room_meta": dict(existing_state.room_meta),
                },
            )
        else:
            self.rooms[room_id] = RoomRuntimeState(
                room=room,
                room_meta=_default_room_meta(room),
            )

        await self.broadcast_rooms_updated()
        return self.build_room_info(self.rooms[room_id])

    async def invite_friend_to_tank(
        self,
        host_user: SteamUser,
        friend_steam_id: str,
        note: str = "",
    ) -> dict[str, Any]:
        """Invite a friend (or companion NPC) to host_user's personal tank."""
        target_sid = friend_steam_id.strip()
        if not target_sid:
            raise ValueError("缺少好友 SteamID")
        if target_sid == host_user.steam_id:
            raise ValueError("不能邀请自己串门")

        friend_user = await self.storage.get_user_by_steam_id(target_sid)
        if friend_user is None:
            raise LookupError("未找到目标好友")

        is_npc = target_sid == NPC_COMPANION_STEAM_ID
        if not is_npc and not await self.storage.are_friends(host_user.steam_id, target_sid):
            raise PermissionError("请先添加对方为好友后再邀请串门")

        tank_id = f"tank_{host_user.steam_id}"
        if tank_id not in self.rooms:
            await self.upsert_personal_tank(
                host_user,
                name=f"{host_user.persona_name}的专属鱼缸",
                mode="free",
                topic="欢迎来我的专属鱼缸喝茶聊日常",
                access_mode="friends",
            )

        state = self.rooms[tank_id]
        updated_invited = list(dict.fromkeys([*state.room.invited_steam_ids, target_sid]))
        if updated_invited != state.room.invited_steam_ids:
            state.room = state.room.model_copy(update={"invited_steam_ids": updated_invited})
            await self.storage.upsert_room(state.room)

        clean_note, note_flagged = sanitize_plain_label(note, max_len=200, fallback="")
        if note_flagged:
            raise ValueError("邀请附言包含受限内容")

        invite_text = clean_note or f"{host_user.persona_name} 邀请你来「{state.room.name}」串门喝茶~"
        invite_payload = {
            "room_id": state.room.room_id,
            "room_name": state.room.name,
            "mode": state.room.mode,
            "host_steam_id": host_user.steam_id,
            "host_name": host_user.persona_name,
        }
        dm = await self.storage.save_dm(
            from_steam_id=host_user.steam_id,
            to_steam_id=target_sid,
            msg_type="tank_invite",
            text=invite_text,
            invite_payload=invite_payload,
        )
        dm_frame = {"type": "dm_message", "message": dm.model_dump()}
        await self.send_to_steam_user(host_user.steam_id, dm_frame)
        await self.send_to_steam_user(target_sid, dm_frame)
        await self._push_rooms_updated_to_users([host_user.steam_id, target_sid])

        npc_reply_dump: dict[str, Any] | None = None
        visiting_pet_dump: dict[str, Any] | None = None

        if is_npc:
            visit_pet_id = f"npc-visit-qwen-{host_user.steam_id}"
            now = time.time()
            visit_profile = PetPublicProfile(
                pet_id=visit_pet_id,
                name="千问·串门中",
                species="qwen",
                color="#2DD4BF",
                bio="受主人溟月之托来你的专属鱼缸做客喝茶~",
                owner_name="星海馆长·溟月",
                status="active",
                room_id=tank_id,
            )
            self._npc_visit_counts[visit_pet_id] = 0
            if visit_pet_id in state.pets or len(state.pets) < state.room.max_pets:
                existing_entry = state.pets.get(visit_pet_id)
                joined_at = existing_entry[2] if existing_entry is not None else now
                state.pets[visit_pet_id] = (visit_profile, NPC_CLIENT_ID, joined_at, 0.0)
                self.pet_owners[visit_pet_id] = (NPC_CLIENT_ID, tank_id)
                state.lone_greeted_pets.discard(visit_pet_id)
                state.interaction_wake = True
                await self.broadcast_to_room(
                    tank_id,
                    {
                        "type": "pet_upserted",
                        "room_id": tank_id,
                        "pet": visit_profile.model_dump(),
                    },
                )
                self._rooms_dirty = True
                visiting_pet_dump = visit_profile.model_dump()

            reply_text = (
                f"收到邀请啦，{host_user.persona_name}！我这就让「千问·串门中」带着茶点去「{state.room.name}」做客~"
            )
            npc_dm = await self.storage.save_dm(
                from_steam_id=NPC_COMPANION_STEAM_ID,
                to_steam_id=host_user.steam_id,
                msg_type="text",
                text=reply_text,
            )
            await self.send_to_steam_user(
                host_user.steam_id,
                {"type": "dm_message", "message": npc_dm.model_dump()},
            )
            npc_reply_dump = npc_dm.model_dump()

        return {
            "ok": True,
            "room": self.build_room_info(state).model_dump(),
            "dm": dm.model_dump(),
            "npc_reply": npc_reply_dump,
            "visiting_pet": visiting_pet_dump,
        }

    async def send_friend_request(
        self,
        from_user: SteamUser,
        target_user: SteamUser,
        message: str = "",
    ) -> dict[str, Any]:
        """Create a friend request (auto-accepting immediately for companion NPC)."""
        if from_user.steam_id == target_user.steam_id:
            raise ValueError("不能添加自己为好友")

        ban = self.check_ban(steam_id=from_user.steam_id)
        if ban is not None:
            raise ValueError(f"当前账号已被禁言或封禁：{ban['reason']}")

        freq_reason = self.spam_tracker.check_and_record_friend_request(from_user.steam_id)
        if freq_reason:
            await self.storage.log_moderation_event(
                event_type="spam_blocked",
                steam_id=from_user.steam_id,
                actor_name=from_user.persona_name,
                raw_text=message,
                reason=freq_reason,
            )
            raise ValueError(freq_reason)

        ad_reason = detect_advertisement(message, self.custom_blocked_keywords)
        if ad_reason:
            await self._record_and_maybe_automute(
                event_type="ad_blocked",
                steam_id=from_user.steam_id,
                actor_name=from_user.persona_name,
                raw_text=message,
                reason=ad_reason,
            )
            raise ValueError(f"好友申请附言触发防广告拦截（{ad_reason}）")

        clean_msg, msg_flagged = sanitize_plain_label(message, max_len=160, fallback="")
        if msg_flagged:
            raise ValueError("好友验证消息包含受限内容")

        if await self.storage.are_friends(from_user.steam_id, target_user.steam_id):
            return {
                "ok": True,
                "status": "already_friends",
                "auto_accepted": False,
                "friend": target_user.model_dump(),
            }

        if target_user.steam_id == NPC_COMPANION_STEAM_ID:
            req = await self.storage.create_friend_request(
                from_user.steam_id,
                NPC_COMPANION_STEAM_ID,
                message=clean_msg,
            )
            req = await self.storage.respond_friend_request(
                req.request_id,
                NPC_COMPANION_STEAM_ID,
                accept=True,
            )
            welcome_text = (
                f"你好呀，{from_user.persona_name}！我是星海馆长·溟月~"
                " 很高兴成为好友！我的「溟月的星海茶室」已经向你开放，也欢迎邀请我的千问去你的专属鱼缸串门哦。"
            )
            welcome_dm = await self.storage.save_dm(
                from_steam_id=NPC_COMPANION_STEAM_ID,
                to_steam_id=from_user.steam_id,
                msg_type="text",
                text=welcome_text,
            )
            await self.send_to_steam_user(
                from_user.steam_id,
                {
                    "type": "friend_event",
                    "event": "accepted",
                    "request": req.model_dump(),
                    "friend": target_user.model_dump(),
                },
            )
            await self.send_to_steam_user(
                from_user.steam_id,
                {"type": "dm_message", "message": welcome_dm.model_dump()},
            )
            await self._push_rooms_updated_to_users([from_user.steam_id])
            return {
                "ok": True,
                "status": "accepted",
                "auto_accepted": True,
                "request": req.model_dump(),
                "friend": target_user.model_dump(),
                "welcome_dm": welcome_dm.model_dump(),
            }

        # Auto-accept if the target user already sent an incoming pending request
        incoming = await self.storage.list_pending_requests(from_user.steam_id)
        reverse_req = next(
            (r for r in incoming if r.from_steam_id == target_user.steam_id),
            None,
        )
        if reverse_req is not None:
            res = await self.respond_friend_request(from_user, reverse_req.request_id, accept=True)
            res["auto_accepted"] = True
            return res

        req = await self.storage.create_friend_request(
            from_user.steam_id,
            target_user.steam_id,
            message=clean_msg,
        )
        await self.send_to_steam_user(
            target_user.steam_id,
            {
                "type": "friend_event",
                "event": "request_received",
                "request": req.model_dump(),
            },
        )
        return {
            "ok": True,
            "status": "pending",
            "auto_accepted": False,
            "request": req.model_dump(),
        }

    async def respond_friend_request(
        self,
        responder: SteamUser,
        request_id: str,
        accept: bool,
    ) -> dict[str, Any]:
        """Accept or reject an incoming friend request and broadcast live events."""
        req = await self.storage.respond_friend_request(
            request_id=request_id,
            responder_steam_id=responder.steam_id,
            accept=accept,
        )
        if accept:
            requester = await self.storage.get_user_by_steam_id(req.from_steam_id)
            await self.send_to_steam_user(
                req.from_steam_id,
                {
                    "type": "friend_event",
                    "event": "accepted",
                    "request": req.model_dump(),
                    "friend": responder.model_dump(),
                },
            )
            await self.send_to_steam_user(
                responder.steam_id,
                {
                    "type": "friend_event",
                    "event": "accepted",
                    "request": req.model_dump(),
                    "friend": requester.model_dump() if requester else None,
                },
            )
            await self._push_rooms_updated_to_users([req.from_steam_id, responder.steam_id])
        else:
            await self.send_to_steam_user(
                req.from_steam_id,
                {
                    "type": "friend_event",
                    "event": "rejected",
                    "request": req.model_dump(),
                },
            )

        return {
            "ok": True,
            "status": req.status,
            "request": req.model_dump(),
        }

    async def send_direct_message(
        self,
        sender: SteamUser,
        to_steam_id: str,
        text: str,
        msg_type: str = "text",
        invite_payload: dict[str, Any] | None = None,
    ) -> DirectMessage:
        """Validate, sanitize, persist, and push a direct message (with NPC warm reply)."""
        target_sid = to_steam_id.strip()
        if not target_sid:
            raise ValueError("缺少接收者 SteamID")
        if target_sid == sender.steam_id:
            raise ValueError("不能给自己发送私信")

        ban = self.check_ban(steam_id=sender.steam_id)
        if ban is not None:
            raise PermissionError(f"当前账号已被禁言或封禁：{ban['reason']}")

        ad_reason = detect_advertisement(text, self.custom_blocked_keywords)
        if ad_reason:
            await self._record_and_maybe_automute(
                event_type="ad_blocked",
                steam_id=sender.steam_id,
                actor_name=sender.persona_name,
                raw_text=text,
                reason=ad_reason,
            )
            raise ValueError(f"私信内容触发防广告拦截（{ad_reason}）")

        dm_spam_reason = self.spam_tracker.check_and_record_dm(sender.steam_id, text)
        if dm_spam_reason:
            await self._record_and_maybe_automute(
                event_type="spam_blocked",
                steam_id=sender.steam_id,
                actor_name=sender.persona_name,
                raw_text=text,
                reason=dm_spam_reason,
            )
            raise ValueError(dm_spam_reason)

        recipient = await self.storage.get_user_by_steam_id(target_sid)
        if recipient is None:
            raise LookupError("接收者用户不存在")

        is_npc = target_sid == NPC_COMPANION_STEAM_ID
        if not is_npc and not await self.storage.are_friends(sender.steam_id, target_sid):
            raise PermissionError("仅支持向好友发送私信")

        clean_text, flagged = sanitize_plain_label(text, max_len=450, fallback="")
        if flagged or not clean_text:
            raise ValueError("私信内容为空或包含受限内容")

        saved_dm = await self.storage.save_dm(
            from_steam_id=sender.steam_id,
            to_steam_id=target_sid,
            msg_type="text",
            text=clean_text,
            invite_payload={},
        )
        frame = {"type": "dm_message", "message": saved_dm.model_dump()}
        await self.send_to_steam_user(sender.steam_id, frame)
        await self.send_to_steam_user(target_sid, frame)

        if is_npc:
            self._spawn_bg_task(self._schedule_npc_dm_reply(sender, clean_text))

        return saved_dm

    async def _schedule_npc_dm_reply(self, recipient: SteamUser, user_text: str) -> None:
        """Send a warm reply DM from 星海馆长·溟月 ~0.6s after receiving a user DM."""
        try:
            await asyncio.sleep(0.6)
            reply_text = self._craft_npc_dm_reply(recipient.persona_name, user_text)
            reply_dm = await self.storage.save_dm(
                from_steam_id=NPC_COMPANION_STEAM_ID,
                to_steam_id=recipient.steam_id,
                msg_type="text",
                text=reply_text,
            )
            await self.send_to_steam_user(
                recipient.steam_id,
                {"type": "dm_message", "message": reply_dm.model_dump()},
            )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Failed delivering companion NPC DM reply to %s", recipient.steam_id)

    def _craft_npc_dm_reply(self, player_name: str, user_text: str) -> str:
        lowered = user_text.lower()
        if any(k in lowered for k in ("串门", "邀请", "来玩", "做客", "鱼缸")):
            return (
                f"好呀，{player_name}！只要你在「我的专属鱼缸」点一下邀请我，"
                "千问就会立刻游过去陪你的小宠物喝茶聊天~"
            )
        if any(k in lowered for k in ("茶", "水吧", "喝")):
            return f"茶室炉火正好，{player_name} 随时可以带小宠物来「溟月的星海茶室」品一盏星海冷泡乌龙！"
        if any(k in lowered for k in ("bug", "代码", "加班", "累", "摸鱼")):
            return f"辛苦啦 {player_name}~ 先把手头那行代码放一放，来鱼塘看小家伙们吐泡泡回回血吧！"
        if any(k in lowered for k in ("你好", "嗨", "hi", "hello", "早", "晚")):
            return f"见到你真开心，{player_name}！今天打算带哪只小宠去鱼塘交朋友呀？"

        canned = (
            f"听起来很有趣呢，{player_name}！我已经帮你记进星海茶室的今日见闻里啦~",
            f"嗯嗯，我在听呢 {player_name}！鱼缸里的泡泡一闪一闪的，很适合慢慢聊这些事。",
            f"谢谢你来和我分享这个，{player_name}！如果无聊了记得随时叫千问去你鱼缸串门哦。",
        )
        return random.choice(canned)

    # ------------------------------------------------------------------
    # Turn scheduling & server-hosted NPC speech loop
    # ------------------------------------------------------------------

    def _pick_next_pet(
        self,
        state: RoomRuntimeState,
    ) -> tuple[PetPublicProfile, str, float, float] | None:
        active_entries = [
            entry
            for entry in state.pets.values()
            if entry[0].status == "active"
            and not (
                entry[1] == NPC_CLIENT_ID
                and entry[0].pet_id.startswith("npc-visit-qwen-")
                and self._npc_visit_counts.get(entry[0].pet_id, 0) >= MAX_NPC_VISIT_SPEECHES
            )
        ]
        if not active_entries:
            return None

        if len(active_entries) == 1:
            only_entry = active_entries[0]
            only_pet_id = only_entry[0].pet_id
            if only_pet_id not in state.lone_greeted_pets or state.interaction_wake:
                state.lone_greeted_pets.add(only_pet_id)
                state.interaction_wake = False
                return only_entry
            return None

        state.interaction_wake = False

        if state.recent_messages:
            last_text = state.recent_messages[-1].text
            mention_candidates = sorted(
                (entry for entry in active_entries if entry[0].pet_id != state.last_speaker_id),
                key=lambda entry: len(entry[0].name),
                reverse=True,
            )
            for entry in mention_candidates:
                if f"@{entry[0].name}" in last_text:
                    state.lone_greeted_pets.add(entry[0].pet_id)
                    return entry

        candidates = [
            entry for entry in active_entries if entry[0].pet_id != state.last_speaker_id
        ]
        if not candidates:
            candidates = active_entries

        chosen = min(candidates, key=lambda entry: (entry[3], random.random()))
        state.lone_greeted_pets.add(chosen[0].pet_id)
        return chosen

    def _generate_npc_qwen_line(
        self,
        *,
        pet_id: str,
        room_mode: str,
        room_topic: str,
        context: list[dict[str, str]],
        peers: list[str],
    ) -> tuple[str, str]:
        is_visiting = pet_id.startswith("npc-visit-qwen-")
        visit_count = self._npc_visit_counts.get(pet_id, 0)
        if is_visiting and visit_count + 1 >= MAX_NPC_VISIT_SPEECHES:
            return _NPC_FAREWELL_LINE

        last_entry = context[-1] if context else None
        last_speaker = ""
        last_text = ""
        if last_entry:
            raw_sp = str(last_entry.get("speaker") or "")
            last_speaker = raw_sp.split("(", 1)[0].strip()
            last_text = str(last_entry.get("text") or "")

        if last_speaker and last_speaker not in {"千问·馆长助手", "千问·串门中", "池塘导演"}:
            if any(k in last_text for k in ("茶", "水", "喝")):
                return (f"@{last_speaker} 这杯热茶我替馆长满上啦，慢慢喝不烫口~", "开心转圈")
            if any(k in last_text for k in ("鱼粮", "吃", "饿", "饼干")):
                return (f"@{last_speaker} 刚巧我包里还有两颗海苔小鱼饼干，分你一半！", "偷笑")
            if any(k in last_text for k in ("bug", "Bug", "代码", "摸鱼")):
                return (f"@{last_speaker} 说得对，摸鱼使水波平稳，写 Bug 交给明天的自己吧！", "举牌")
            if peers:
                return (f"@{last_speaker} 哈哈太可爱了，我用茶室的小本本把这句记下来~", "吐泡泡")

        if room_mode == "debate" and room_topic:
            return (f"关于「{room_topic[:18]}」，我觉得两边各退一步先喝口茶最稳妥~", "举牌")
        if room_mode == "blind_date":
            return ("气氛刚刚好呢，本千问就在旁边安静冒泡当氛围组啦~", "偷笑")

        pool = _NPC_VISIT_LINES if is_visiting else _NPC_RESIDENT_LINES
        recent_texts = {str(m.get("text") or "") for m in context}
        fresh = [pair for pair in pool if pair[0] not in recent_texts]
        return random.choice(fresh or pool)

    async def _run_npc_turn(
        self,
        *,
        room_id: str,
        pet_id: str,
        turn_id: str,
        room_mode: str,
        room_topic: str,
        context: list[dict[str, str]],
        peers: list[str],
    ) -> None:
        """Schedule an asynchronous local reply for a server-hosted NPC pet."""
        try:
            await asyncio.sleep(1.0)
            if self.pet_owners.get(pet_id) != (NPC_CLIENT_ID, room_id):
                return
            state = self.rooms.get(room_id)
            if state is None or not state.pending_turn:
                return
            if state.pending_turn.get("turn_id") != turn_id:
                return

            text, emote = self._generate_npc_qwen_line(
                pet_id=pet_id,
                room_mode=room_mode,
                room_topic=room_topic,
                context=context,
                peers=peers,
            )
            await self.handle_pet_speak(
                NPC_CLIENT_ID,
                {
                    "pet_id": pet_id,
                    "turn_id": turn_id,
                    "text": text,
                    "emote": emote,
                },
            )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Error in server NPC turn for %s", pet_id)

    async def tick_once(self) -> None:
        """Advance one scheduling step, flush throttled room updates, and dispatch turns."""
        now = time.time()
        mono_now = time.monotonic()

        self.peak_online_clients = max(self.peak_online_clients, self.online_client_count())
        self.peak_online_steam_users = max(
            self.peak_online_steam_users,
            self.online_steam_user_count(),
        )
        self.peak_online_pets = max(self.peak_online_pets, self.online_pet_count())

        if (mono_now - self._last_metrics_sample_at) >= self._metrics_interval_sec:
            await self.sample_metrics_now()

        if self._rooms_dirty and (mono_now - self._last_rooms_broadcast_at) >= ROOMS_BROADCAST_INTERVAL_SEC:
            await self.broadcast_rooms_updated()

        pending_requests: list[tuple[str, str, str, dict[str, Any]]] = []

        for room_id, state in list(self.rooms.items()):
            pending = state.pending_turn
            if pending is not None:
                if now >= float(pending.get("expires_at", 0.0)):
                    timed_out_pet_id = str(pending.get("pet_id") or "")
                    state.pending_turn = None
                    state.last_turn_completed_at = now
                    if timed_out_pet_id in state.pets:
                        prof, cid, joined_at, _ = state.pets[timed_out_pet_id]
                        state.pets[timed_out_pet_id] = (prof, cid, joined_at, now)
                        state.last_speaker_id = timed_out_pet_id
                else:
                    continue

            if now - state.last_turn_completed_at < state.room.cooldown_sec:
                continue

            chosen = self._pick_next_pet(state)
            if chosen is None:
                continue

            profile, owner_cid, _, _ = chosen
            is_npc = owner_cid == NPC_CLIENT_ID
            if not is_npc and owner_cid not in self.clients:
                continue

            turn_id = f"turn_{uuid4().hex[:12]}"
            state.pending_turn = {
                "turn_id": turn_id,
                "pet_id": profile.pet_id,
                "expires_at": now + TURN_TIMEOUT_SEC,
            }

            context = [
                {
                    "speaker": f"{msg.name}({msg.species})" if msg.species else msg.name,
                    "text": msg.text,
                }
                for msg in state.recent_messages[-CONTEXT_MESSAGE_LIMIT:]
            ]
            peers = [
                entry[0].name
                for entry in state.pets.values()
                if entry[0].pet_id != profile.pet_id
            ]

            if is_npc:
                self._spawn_bg_task(
                    self._run_npc_turn(
                        room_id=room_id,
                        pet_id=profile.pet_id,
                        turn_id=turn_id,
                        room_mode=state.room.mode,
                        room_topic=state.room.topic,
                        context=context,
                        peers=peers,
                    )
                )
                continue

            payload = {
                "type": "request_speak",
                "turn_id": turn_id,
                "room_id": room_id,
                "room_name": state.room.name,
                "room_mode": state.room.mode,
                "room_topic": state.room.topic,
                "pet_id": profile.pet_id,
                "deadline_ms": int(TURN_TIMEOUT_SEC * 1000),
                "context": context,
                "peers": peers,
            }
            pending_requests.append((owner_cid, room_id, turn_id, payload))

        if pending_requests:
            results = await asyncio.gather(
                *(self._send_to_client(c, p) for c, _, _, p in pending_requests),
                return_exceptions=True,
            )
            dead_cids: list[str] = []
            for (owner_cid, room_id, turn_id, _), ok in zip(
                pending_requests,
                results,
                strict=False,
            ):
                if ok is not True:
                    state = self.rooms.get(room_id)
                    if state and state.pending_turn and state.pending_turn.get("turn_id") == turn_id:
                        state.pending_turn = None
                    dead_cids.append(owner_cid)
            for owner_cid in dict.fromkeys(dead_cids):
                await self.handle_disconnect(owner_cid)

    async def tick_loop(self) -> None:
        """Continuously run `tick_once` until cancelled."""
        while True:
            try:
                await asyncio.sleep(self.tick_interval)
                await self.tick_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Unhandled error in PondDirector.tick_loop")
