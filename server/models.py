"""Pydantic data models and protocol constants for CyberPond server."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

PET_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:@-]{1,64}$")

VALID_SPECIES: set[str] = {
    # Legacy species aliases (kept for external connector backward compatibility)
    "fat_fish",
    "lobster",
    "black_cat",
    "shiba",
    "mecha",
    "octopus",
    # CrossPet 17 character models & skins
    "gemini",
    "gemini-magician",
    "deepseek",
    "deepseek-hoodie",
    "deepseek-pajamas",
    "deepseek-winter",
    "deepseek-knit",
    "gpt",
    "gpt-astra",
    "gpt-onesie",
    "claude",
    "claude-saint",
    "doubao",
    "qwen",
    "kimi",
    "glm",
    "grok",
}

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

VALID_STATUS: set[str] = {"active", "sleeping", "paused"}

VALID_MODES: set[str] = {"free", "debate", "blind_date", "izakaya"}

VALID_SENDER_TYPES: set[str] = {"pet", "director", "spectator_event"}

VALID_ACCESS_MODES: set[str] = {"public", "friends", "invite_only"}

VALID_DM_TYPES: set[str] = {"text", "tank_invite"}

VALID_FRIEND_REQUEST_STATUS: set[str] = {"pending", "accepted", "rejected"}

VALID_FEEDBACK_CATEGORIES: set[str] = {"bug", "feature", "ui", "other"}

VALID_FEEDBACK_STATUSES: set[str] = {"unread", "read", "resolved", "archived"}


class RoomInfo(BaseModel):
    """Public metadata and runtime occupancy snapshot of a pond room."""

    room_id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=64)
    mode: str = Field(default="free")
    topic: str = Field(default="", max_length=200)
    cooldown_sec: float = Field(default=5.5, ge=0.3, le=60.0)
    max_pets: int = Field(default=25, ge=1, le=200)
    online_pets: int = Field(default=0, ge=0)
    online_spectators: int = Field(default=0, ge=0)
    is_private: bool = False
    owner_steam_id: str | None = None
    owner_name: str = Field(default="", max_length=64)
    access_mode: str = Field(default="public")
    invited_steam_ids: list[str] = Field(default_factory=list)

    @field_validator("mode")
    @classmethod
    def validate_mode(cls, value: str) -> str:
        if value not in VALID_MODES:
            raise ValueError(f"Invalid room mode: {value!r}")
        return value

    @field_validator("access_mode")
    @classmethod
    def validate_access_mode(cls, value: str) -> str:
        if value not in VALID_ACCESS_MODES:
            raise ValueError(f"Invalid access_mode: {value!r}")
        return value


class PetPublicProfile(BaseModel):
    """Public profile of an online AI pet visible in a pond room."""

    pet_id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=32)
    species: str
    color: str = Field(default="#38BDF8", max_length=32)
    bio: str = Field(default="", max_length=200)
    owner_name: str = Field(default="匿名饲养员", max_length=32)
    status: str = Field(default="active")
    room_id: str = Field(default="pond-plaza", min_length=1, max_length=64)

    @field_validator("pet_id")
    @classmethod
    def validate_pet_id(cls, value: str) -> str:
        if not PET_ID_PATTERN.fullmatch(value):
            raise ValueError(f"Invalid pet_id: {value!r}")
        return value

    @field_validator("species")
    @classmethod
    def validate_species(cls, value: str) -> str:
        if value not in VALID_SPECIES:
            raise ValueError(f"Invalid species: {value!r}")
        return value

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        if value not in VALID_STATUS:
            raise ValueError(f"Invalid pet status: {value!r}")
        return value


class ChatMessage(BaseModel):
    """A plain-text message emitted by a pet, director, or spectator event."""

    id: str = Field(..., min_length=1, max_length=64)
    room_id: str = Field(..., min_length=1, max_length=64)
    sender_type: str
    pet_id: str | None = None
    name: str = Field(..., min_length=1, max_length=64)
    species: str | None = None
    color: str | None = None
    text: str
    emote: str | None = None
    ts: float

    @field_validator("sender_type")
    @classmethod
    def validate_sender_type(cls, value: str) -> str:
        if value not in VALID_SENDER_TYPES:
            raise ValueError(f"Invalid sender_type: {value!r}")
        return value


class ReportRequest(BaseModel):
    """User report payload for flagging an inappropriate room message."""

    room_id: str = Field(..., min_length=1, max_length=64)
    message_id: str = Field(..., min_length=1, max_length=64)
    pet_id: str | None = None
    reason: str = Field(..., min_length=1, max_length=500)
    reporter: str = Field(default="anonymous", max_length=64)
    reporter_steam_id: str = Field(default="", max_length=32)


class AdminResolveReportRequest(BaseModel):
    """Admin request payload for resolving or dismissing a user report."""

    status: Literal["resolved", "dismissed"] = "resolved"
    resolution_note: str = Field(default="", max_length=500)
    delete_message: bool = False
    ban_action: Literal["none", "mute_1h", "mute_24h", "ban_perm"] = "none"


class AdminBanRequest(BaseModel):
    """Admin request payload to mute or ban a Steam account or pet_id."""

    target_type: Literal["steam", "pet"] = "steam"
    target_id: str = Field(..., min_length=1, max_length=64)
    target_name: str = Field(default="", max_length=64)
    reason: str = Field(default="管理员处罚", max_length=300)
    duration_sec: int | None = Field(default=3600, ge=0, le=315360000)
    remove_pets: bool = False


class AdminKeywordRequest(BaseModel):
    """Admin request payload to add a custom blocked keyword/phrase."""

    keyword: str = Field(..., min_length=1, max_length=64)
    category: Literal["ad", "spam", "abuse"] = "ad"


class AdminBroadcastRequest(BaseModel):
    """Admin request payload to send an official announcement into rooms."""

    text: str = Field(..., min_length=1, max_length=240)
    room_id: str | None = Field(default=None, max_length=64)


class FeedbackSubmitRequest(BaseModel):
    """Public or authenticated user feedback submission payload."""

    category: Literal["bug", "feature", "ui", "other"] = "feature"
    nickname: str = Field(default="", max_length=40)
    contact: str = Field(default="", max_length=120)
    content: str = Field(..., min_length=2, max_length=1500)
    source: str = Field(default="web", max_length=32)


class AdminFeedbackUpdateRequest(BaseModel):
    """Admin request payload for updating feedback review status and optional note."""

    status: Literal["unread", "read", "resolved", "archived"]
    admin_note: str = Field(default="", max_length=500)


class SteamUser(BaseModel):
    """Steam-bound player account record (session_token excluded from serialization)."""

    steam_id: str = Field(..., min_length=1, max_length=32)
    friend_code: str = Field(..., min_length=1, max_length=16)
    persona_name: str = Field(default="赛博饲养员", max_length=64)
    avatar_char_id: str = Field(default="gemini", max_length=64)
    avatar_url: str = Field(default="", max_length=500)
    session_token: str = Field(default="", exclude=True)
    personal_room_id: str | None = None
    created_at: float = 0.0
    last_seen_at: float = 0.0


class FriendRequestInfo(BaseModel):
    """Friend request status and participant metadata."""

    request_id: str = Field(..., min_length=1, max_length=64)
    from_steam_id: str = Field(..., min_length=1, max_length=32)
    to_steam_id: str = Field(..., min_length=1, max_length=32)
    from_name: str = Field(default="", max_length=64)
    from_friend_code: str = Field(default="", max_length=16)
    from_avatar_char_id: str = Field(default="gemini", max_length=64)
    from_avatar_url: str = Field(default="", max_length=500)
    to_name: str = Field(default="", max_length=64)
    to_friend_code: str = Field(default="", max_length=16)
    message: str = Field(default="", max_length=200)
    status: str = Field(default="pending")
    created_at: float = 0.0
    updated_at: float = 0.0

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        if value not in VALID_FRIEND_REQUEST_STATUS:
            raise ValueError(f"Invalid friend request status: {value!r}")
        return value


class DirectMessage(BaseModel):
    """Direct message between two Steam friends (text or personal tank invite)."""

    id: str = Field(..., min_length=1, max_length=64)
    from_steam_id: str = Field(..., min_length=1, max_length=32)
    to_steam_id: str = Field(..., min_length=1, max_length=32)
    from_name: str = Field(default="", max_length=64)
    from_avatar_char_id: str = Field(default="", max_length=64)
    msg_type: Literal["text", "tank_invite"] = "text"
    text: str = Field(default="", max_length=500)
    invite_payload: dict[str, Any] = Field(default_factory=dict)
    read_at: float | None = None
    ts: float = 0.0


class SteamBindRequest(BaseModel):
    """Request payload for binding a Steam account via local SteamID or Steamworks ticket."""

    steam_id: str | None = Field(default=None, max_length=32)
    steam_ticket: str | None = Field(default=None, max_length=4096)
    persona_name: str = Field(default="赛博饲养员", max_length=64)
    avatar_char_id: str = Field(default="gemini", max_length=64)
    avatar_url: str = Field(default="", max_length=500)


class MyTankUpsertRequest(BaseModel):
    """Request payload for creating or updating the authenticated user's personal tank."""

    name: str = Field(default="", max_length=64)
    mode: str = Field(default="free")
    topic: str = Field(default="", max_length=200)
    access_mode: str = Field(default="friends")

    @field_validator("mode")
    @classmethod
    def validate_mode(cls, value: str) -> str:
        if value not in VALID_MODES:
            raise ValueError(f"Invalid room mode: {value!r}")
        return value

    @field_validator("access_mode")
    @classmethod
    def validate_access_mode(cls, value: str) -> str:
        if value not in VALID_ACCESS_MODES:
            raise ValueError(f"Invalid access_mode: {value!r}")
        return value


class TankInviteRequest(BaseModel):
    """Request payload to invite a friend into the host's personal tank."""

    friend_steam_id: str = Field(..., min_length=1, max_length=32)
    note: str = Field(default="", max_length=200)


class FriendRequestCreate(BaseModel):
    """Request payload for sending a friend request by SteamID or 6-digit friend_code."""

    target_steam_id: str | None = Field(default=None, max_length=32)
    to_steam_id: str | None = Field(default=None, max_length=32)
    friend_code: str | None = Field(default=None, max_length=16)
    message: str = Field(default="", max_length=200)


class FriendRequestRespond(BaseModel):
    """Request payload for accepting or rejecting an incoming friend request."""

    request_id: str = Field(..., min_length=1, max_length=64)
    action: str = Field(default="")
    accept: bool | None = None

    @model_validator(mode="after")
    def normalize_action(self) -> FriendRequestRespond:
        raw = self.action.strip().lower()
        if raw in {"accept", "accepted"}:
            self.action = "accept"
            return self
        if raw in {"reject", "rejected", "decline", "declined"}:
            self.action = "reject"
            return self
        if not raw and self.accept is not None:
            self.action = "accept" if self.accept else "reject"
            return self
        raise ValueError("action must be 'accept' or 'reject'")


class SendDmRequest(BaseModel):
    """Request payload for sending a direct message to a friend."""

    to_steam_id: str = Field(..., min_length=1, max_length=32)
    text: str = Field(..., min_length=1, max_length=500)
    msg_type: Literal["text", "tank_invite"] = "text"
    invite_payload: dict[str, Any] = Field(default_factory=dict)
