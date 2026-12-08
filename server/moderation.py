"""Anti-advertisement detection, anti-spam rate tracking, and violation strike rules."""

from __future__ import annotations

import re
import time
from collections import defaultdict, deque
from collections.abc import Iterable

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff]+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_EMOTE_TAG_RE = re.compile(r"\[[^\]]{1,12}\]")
_NORMALIZE_STRIP_RE = re.compile(
    r"[\s`~!@#$%^&*()\-_=+\[\]{}|\\;:'\",.<>/?，。！？、；：“”‘’（）【】《》…—·]+"
)
_CHAR_FLOOD_RE = re.compile(r"(.)\1{11,}")

_AD_URL_REGEXES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("外链网址广告", re.compile(r"https?://[^\s]{3,}", re.IGNORECASE)),
    ("网站域名广告", re.compile(r"\bwww\.[a-z0-9-]+\.[a-z]{2,}(?:/[^\s]*)?", re.IGNORECASE)),
    (
        "引流域名广告",
        re.compile(
            r"(?<![a-z0-9_@.-])(?:[a-z0-9-]+\.)+(?:com|cn|net|org|top|vip|xyz|cc|io|me|tv|club|shop|site|app)(?:/[^\s]*)?(?![a-z0-9_-])",
            re.IGNORECASE,
        ),
    ),
)

_AD_SOLICIT_REGEXES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("疑似微信/联系方式引流", re.compile(r"(?<![a-z0-9])(?:v|vx|wx|weixin)\s*[:：]\s*[a-z0-9_-]{3,}", re.IGNORECASE)),
    ("疑似QQ群/号码引流", re.compile(r"(?<![a-z0-9])qq\s*(?:群|号)?\s*[:：]?\s*\d{6,12}", re.IGNORECASE)),
)

_AD_SUBSTRINGS: tuple[str, ...] = (
    "加微",
    "加v",
    "+v",
    "vx:",
    "vx：",
    "v信",
    "微信号",
    "加我微信",
    "扣扣群",
    "qq群",
    "加群",
    "进群领",
    "扫码",
    "二维码",
    "t.me/",
    "telegram",
    "飞机群",
    "兼职日结",
    "刷单",
    "免费领",
    "代练",
    "卖挂",
    "外挂",
    "私服",
    "博彩",
    "新葡京",
    "裸聊",
    "约炮",
    "点击链接",
    "复制口令",
    "优惠券群",
)


def detect_advertisement(
    raw_text: str | None,
    custom_keywords: Iterable[str] | None = None,
) -> str | None:
    """Return a human-readable violation reason if text contains ads or solicitation."""
    if not raw_text:
        return None
    cleaned = _MULTI_SPACE_RE.sub(" ", _ZERO_WIDTH_RE.sub("", str(raw_text))).strip()
    if not cleaned:
        return None

    for label, pattern in _AD_URL_REGEXES:
        if pattern.search(cleaned):
            return label

    for label, pattern in _AD_SOLICIT_REGEXES:
        if pattern.search(cleaned):
            return label

    lowered = cleaned.lower()
    compact = re.sub(r"[\s·•\-_]+", "", lowered)

    for token in _AD_SUBSTRINGS:
        if token in lowered or token in compact:
            return f"疑似营销/引流违规词: {token}"

    if custom_keywords:
        for kw in custom_keywords:
            normalized_kw = str(kw or "").strip().lower()
            if not normalized_kw:
                continue
            compact_kw = re.sub(r"[\s·•\-_]+", "", normalized_kw)
            if normalized_kw in lowered or (compact_kw and compact_kw in compact):
                return f"命中自定义敏感词: {str(kw).strip()}"

    return None


class SpamRateTracker:
    """In-memory sliding-window anti-spam & abuse tracker."""

    _MAX_TRACKED_KEYS = 2000
    _STALE_TTL_SEC = 3600.0

    def __init__(self) -> None:
        self._speech_times: dict[str, deque[float]] = defaultdict(deque)
        self._speech_history: dict[str, deque[tuple[float, str]]] = defaultdict(deque)
        self._dm_times: dict[str, deque[float]] = defaultdict(deque)
        self._friend_req_times: dict[str, deque[float]] = defaultdict(deque)
        self._report_times: dict[str, deque[float]] = defaultdict(deque)
        self._violations: dict[str, deque[float]] = defaultdict(deque)

    @staticmethod
    def _prune(bucket: deque[float], cutoff: float) -> None:
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

    @classmethod
    def _prune_stale_float_dict(cls, store: dict[str, deque[float]], now: float) -> None:
        if len(store) <= cls._MAX_TRACKED_KEYS:
            return
        cutoff = now - cls._STALE_TTL_SEC
        stale_keys = [
            key
            for key, bucket in store.items()
            if not bucket or bucket[-1] < cutoff
        ]
        for key in stale_keys:
            store.pop(key, None)

    @classmethod
    def _prune_stale_history_dict(
        cls,
        store: dict[str, deque[tuple[float, str]]],
        now: float,
    ) -> None:
        if len(store) <= cls._MAX_TRACKED_KEYS:
            return
        cutoff = now - cls._STALE_TTL_SEC
        stale_keys = [
            key
            for key, bucket in store.items()
            if not bucket or bucket[-1][0] < cutoff
        ]
        for key in stale_keys:
            store.pop(key, None)

    @staticmethod
    def _normalize_for_repeat(raw_text: str) -> str:
        without_emote = _EMOTE_TAG_RE.sub(" ", _ZERO_WIDTH_RE.sub("", raw_text))
        return _NORMALIZE_STRIP_RE.sub("", without_emote).lower()

    def check_and_record_speech(
        self,
        actor_key: str,
        raw_text: str,
        now: float | None = None,
    ) -> str | None:
        """Check char-flood, duplicate-repeat, and burst rate for a pet message."""
        ts = time.time() if now is None else float(now)
        text = "" if raw_text is None else str(raw_text).strip()
        if not text:
            return None

        without_emote = _EMOTE_TAG_RE.sub(" ", _ZERO_WIDTH_RE.sub("", text)).strip()
        if without_emote and _CHAR_FLOOD_RE.search(without_emote):
            return "恶意重复字符刷屏"

        norm = self._normalize_for_repeat(text)
        self._prune_stale_history_dict(self._speech_history, ts)
        self._prune_stale_float_dict(self._speech_times, ts)

        hist = self._speech_history[actor_key]
        while hist and hist[0][0] < ts - 120.0:
            hist.popleft()

        if norm:
            if hist and hist[-1][1] == norm and (ts - hist[-1][0]) <= 90.0:
                return "重复内容刷屏"
            recent_six = list(hist)[-6:]
            same_count = sum(1 for _, prev in recent_six if prev == norm)
            if same_count >= 2:
                return "高频重复刷屏"

        times = self._speech_times[actor_key]
        self._prune(times, ts - 10.0)
        if len(times) >= 20:
            return "短时刷屏过快（10秒上限）"

        times.append(ts)
        if norm:
            hist.append((ts, norm))
            while len(hist) > 10:
                hist.popleft()
        self._prune_stale_float_dict(self._speech_times, ts)
        self._prune_stale_history_dict(self._speech_history, ts)
        return None

    def check_and_record_dm(
        self,
        steam_id: str,
        raw_text: str,
        now: float | None = None,
    ) -> str | None:
        """Check char-flood and burst rate for direct messages."""
        ts = time.time() if now is None else float(now)
        cleaned = _ZERO_WIDTH_RE.sub("", str(raw_text or "")).strip()
        if cleaned and _CHAR_FLOOD_RE.search(cleaned):
            return "私信包含恶意重复字符刷屏"

        self._prune_stale_float_dict(self._dm_times, ts)
        bucket = self._dm_times[steam_id]
        self._prune(bucket, ts - 30.0)
        if len(bucket) >= 12:
            return "私信发送过于频繁，请稍后再试"
        bucket.append(ts)
        self._prune_stale_float_dict(self._dm_times, ts)
        return None

    def check_and_record_friend_request(
        self,
        steam_id: str,
        now: float | None = None,
    ) -> str | None:
        """Enforce friend request anti-harassment rate limit."""
        ts = time.time() if now is None else float(now)
        self._prune_stale_float_dict(self._friend_req_times, ts)
        bucket = self._friend_req_times[steam_id]
        self._prune(bucket, ts - 60.0)
        if len(bucket) >= 8:
            return "好友申请过于频繁，请 1 分钟后再试"
        bucket.append(ts)
        self._prune_stale_float_dict(self._friend_req_times, ts)
        return None

    def check_and_record_report(
        self,
        reporter_key: str,
        now: float | None = None,
    ) -> str | None:
        """Enforce report submission rate limit."""
        ts = time.time() if now is None else float(now)
        self._prune_stale_float_dict(self._report_times, ts)
        bucket = self._report_times[reporter_key]
        self._prune(bucket, ts - 60.0)
        if len(bucket) >= 10:
            return "举报提交过于频繁，请稍后再试"
        bucket.append(ts)
        self._prune_stale_float_dict(self._report_times, ts)
        return None

    def record_violation(
        self,
        actor_key: str,
        now: float | None = None,
        *,
        window_sec: float = 300.0,
        threshold: int = 3,
        mute_duration_sec: int = 600,
    ) -> tuple[int, int]:
        """Record a moderation strike and return (recent_strikes, auto_mute_sec)."""
        ts = time.time() if now is None else float(now)
        self._prune_stale_float_dict(self._violations, ts)
        bucket = self._violations[actor_key]
        self._prune(bucket, ts - window_sec)
        bucket.append(ts)
        strikes = len(bucket)
        self._prune_stale_float_dict(self._violations, ts)
        if strikes >= threshold:
            return strikes, mute_duration_sec
        return strikes, 0
