"""Steam authentication helpers (SteamID64, OpenID 2.0, and optional Steamworks ticket)."""

from __future__ import annotations

import logging
import os
import re
from urllib.parse import urlencode, urlparse

import httpx

logger = logging.getLogger(__name__)

STEAM_OPENID_ENDPOINT = "https://steamcommunity.com/openid/login"
STEAM_AUTH_TICKET_URL = "https://api.steampowered.com/ISteamUserAuth/AuthenticateUserTicket/v1/"
STEAM_PLAYER_SUMMARIES_URL = "https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v2/"

_STEAM_ID_PATTERN = re.compile(r"^7656119\d{10}$")
_OPENID_CLAIMED_ID_PATTERN = re.compile(
    r"^https?://steamcommunity\.com/openid/id/(7656119\d{10})/?$"
)


def is_valid_steam_id(val: str) -> bool:
    """Return True when `val` is a 17-digit SteamID64 starting with `7656119`."""
    if not isinstance(val, str):
        return False
    return _STEAM_ID_PATTERN.fullmatch(val.strip()) is not None


def is_steamworks_auth_configured() -> bool:
    """Return True if both STEAM_WEB_API_KEY and STEAM_APP_ID are configured."""
    return bool(
        os.getenv("STEAM_WEB_API_KEY", "").strip()
        and os.getenv("STEAM_APP_ID", "").strip()
    )


def build_steam_openid_login_url(return_to_url: str, realm_url: str) -> str:
    """Construct a standard Steam OpenID 2.0 `checkid_setup` redirect URL."""
    params = {
        "openid.ns": "http://specs.openid.net/auth/2.0",
        "openid.mode": "checkid_setup",
        "openid.return_to": return_to_url,
        "openid.realm": realm_url,
        "openid.identity": "http://specs.openid.net/auth/2.0/identifier_select",
        "openid.claimed_id": "http://specs.openid.net/auth/2.0/identifier_select",
    }
    return f"{STEAM_OPENID_ENDPOINT}?{urlencode(params)}"


_REQUIRED_OPENID_SIGNED_FIELDS = frozenset(
    {"claimed_id", "identity", "return_to", "op_endpoint", "response_nonce"}
)


async def verify_steam_openid_callback(
    query_params: dict[str, str],
    expected_callback: str | None = None,
) -> str | None:
    """Verify a Steam OpenID 2.0 callback via `check_authentication` and return SteamID64."""
    if not isinstance(query_params, dict):
        return None

    mode = str(query_params.get("openid.mode") or "").strip()
    if mode != "id_res":
        return None

    claimed_id = str(query_params.get("openid.claimed_id") or "").strip()
    match = _OPENID_CLAIMED_ID_PATTERN.match(claimed_id)
    if match is None:
        return None
    steam_id = match.group(1)
    if not is_valid_steam_id(steam_id):
        return None

    identity = str(query_params.get("openid.identity") or "").strip()
    if identity != claimed_id:
        return None

    op_endpoint = str(query_params.get("openid.op_endpoint") or "").strip()
    if op_endpoint != STEAM_OPENID_ENDPOINT:
        return None

    sig = str(query_params.get("openid.sig") or "").strip()
    signed_raw = str(query_params.get("openid.signed") or "").strip()
    response_nonce = str(query_params.get("openid.response_nonce") or "").strip()
    if not sig or not signed_raw or not response_nonce:
        return None

    signed_fields = {part.strip() for part in signed_raw.split(",") if part.strip()}
    if not _REQUIRED_OPENID_SIGNED_FIELDS.issubset(signed_fields):
        return None

    return_to = str(query_params.get("openid.return_to") or "").strip()
    if expected_callback:
        expected_cb = expected_callback.strip()
        if not return_to or not return_to.startswith(expected_cb):
            return None
        parsed_rt = urlparse(return_to)
        parsed_exp = urlparse(expected_cb)
        if (
            parsed_rt.scheme != parsed_exp.scheme
            or parsed_rt.netloc != parsed_exp.netloc
            or parsed_rt.path != parsed_exp.path
        ):
            return None

    verify_payload: dict[str, str] = {
        str(k): str(v)
        for k, v in query_params.items()
        if str(k).startswith("openid.")
    }
    verify_payload["openid.mode"] = "check_authentication"

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(STEAM_OPENID_ENDPOINT, data=verify_payload)
        if resp.status_code != 200:
            logger.warning("Steam OpenID verification returned HTTP %s", resp.status_code)
            return None
        lines = {line.strip() for line in resp.text.splitlines() if line.strip()}
        if "is_valid:true" not in lines:
            return None
        return steam_id
    except Exception as exc:
        logger.warning("Steam OpenID verification request failed: %s", exc)
        return None


async def verify_steamworks_ticket_if_configured(steam_ticket: str) -> str | None:
    """Verify an encrypted Steamworks session ticket when API key & AppID are configured."""
    api_key = os.getenv("STEAM_WEB_API_KEY", "").strip()
    app_id = os.getenv("STEAM_APP_ID", "").strip()
    ticket = str(steam_ticket or "").strip()
    if not api_key or not app_id or not ticket:
        return None

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                STEAM_AUTH_TICKET_URL,
                params={
                    "key": api_key,
                    "appid": app_id,
                    "ticket": ticket,
                },
            )
        if resp.status_code != 200:
            logger.warning("Steamworks AuthenticateUserTicket returned HTTP %s", resp.status_code)
            return None
        data = resp.json()
        params = data.get("response", {}).get("params", {})
        if not isinstance(params, dict) or params.get("result") != "OK":
            return None
        steam_id = str(params.get("steamid") or "").strip()
        return steam_id if is_valid_steam_id(steam_id) else None
    except Exception as exc:
        logger.warning("Steamworks ticket verification failed: %s", exc)
        return None


async def fetch_steam_player_summary(steam_id: str) -> dict[str, str] | None:
    """Best-effort fetch of persona_name and avatar_url via Steam Web API when configured."""
    api_key = os.getenv("STEAM_WEB_API_KEY", "").strip()
    if not api_key or not is_valid_steam_id(steam_id):
        return None

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(
                STEAM_PLAYER_SUMMARIES_URL,
                params={"key": api_key, "steamids": steam_id},
            )
        if resp.status_code != 200:
            return None
        players = resp.json().get("response", {}).get("players", [])
        if not players or not isinstance(players[0], dict):
            return None
        player = players[0]
        return {
            "persona_name": str(player.get("personaname") or "").strip(),
            "avatar_url": str(
                player.get("avatarfull") or player.get("avatarmedium") or player.get("avatar") or ""
            ).strip(),
        }
    except Exception as exc:
        logger.debug("Optional Steam GetPlayerSummaries failed for %s: %s", steam_id, exc)
        return None
