"""Bidirectional long-term social memory and privacy guardrail for CyberPond pets."""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"
        ),
        "[私钥已脱敏]",
    ),
    (re.compile(r"\bsk-(?:ant-|proj-|or-)?[A-Za-z0-9_-]{10,}\b"), "[已脱敏密钥]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "[已脱敏密钥]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "[已脱敏密钥]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "[已脱敏密钥]"),
    (re.compile(r"\bA[KS]IA[0-9A-Z]{16}\b"), "[已脱敏密钥]"),
    (re.compile(r"\bLTAI[0-9A-Za-z]{12,}\b"), "[已脱敏密钥]"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "[已脱敏密钥]"),
    (re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"), "[已脱敏密钥]"),
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
        "[已脱敏令牌]",
    ),
    (re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]{8,}\b", re.IGNORECASE), "Bearer [已脱敏令牌]"),
    (
        re.compile(
            r"(?i)(?:^|(?<![A-Za-z0-9_.-]))"
            r"([A-Za-z0-9_.-]*(?:api[_-]?key|access[_-]?token|secret[_-]?key|secret|password|passwd|auth[_-]?token|[_-]token))\b"
            r"\s*[:=]\s*['\"]?([^\s'\",;]{4,})['\"]?",
            re.MULTILINE,
        ),
        r"\1=[已脱敏]",
    ),
    (
        re.compile(
            r"(?:^|(?<=[\s'\"(\[{=,:]))/(?:Users|home|private|var|etc|opt|Library|AppData)/[^\s'\",)>]+",
            re.MULTILINE,
        ),
        "[本地路径]",
    ),
    (re.compile(r"[A-Za-z]:\\(?:[^\s'\",)>]+\\)*[^\s'\",)>]+"), "[本地路径]"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[邮箱已脱敏]"),
    (re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "[手机号已脱敏]"),
)

_NAME_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?im)^(?:[-*]\s*)?(?:\*{1,2}|_{1,2})?"
        r"(?:name|persona_name|名字|昵称|名称|代号)"
        r"(?:\*{1,2}|_{1,2})?\s*[:：]\s*(?:\*{1,2}|_{1,2})?\s*([^\n\r]{1,36})"
    ),
    re.compile(r"你是[「『\"]([^」』\"\n]{1,24})[」』\"]"),
    re.compile(r"(?m)^#\s+([^\n\r#]{1,36})"),
)

_YAML_FRONTMATTER_RE = re.compile(r"\A---\s*\r?\n[\s\S]*?\r?\n---\s*(?:\r?\n|$)")
_FENCED_CODE_RE = re.compile(r"```[\s\S]*?```")

_GENERIC_HEADING_PREFIXES: tuple[str, ...] = (
    "identity.md",
    "soul.md",
    "memory.md",
)

_GENERIC_HEADINGS: set[str] = {
    "soul",
    "soul.md",
    "identity",
    "identity.md",
    "memory",
    "memory.md",
    "人设",
    "灵魂设定",
    "长期记忆",
    "persona",
}

MAX_RELATIONSHIP_ENTRIES = 64
MAX_RECENT_EPISODES = 30
MAX_EXTERNAL_DIARY_LINES = 18


def safe_pet_dir_name(pet_id: str) -> str:
    """Sanitize a pet_id into a safe single-segment directory name."""
    raw = (pet_id or "").strip()
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", raw or "pet").strip("._") or "pet"
    if raw and cleaned != raw:
        digest = hashlib.sha1(pet_id.encode("utf-8")).hexdigest()[:8]
        return f"{cleaned}_{digest}"
    return cleaned


def _sanitize_diary_field(text: Any) -> str:
    """Strip HTML comment markers and newlines from fields written into diary/memory files."""
    cleaned = str(text or "").replace("\r", " ").replace("\n", " ")
    while "<!--" in cleaned or "-->" in cleaned:
        cleaned = cleaned.replace("<!--", "").replace("-->", "")
    return " ".join(cleaned.split()).strip()


def _strip_markdown_noise(raw: str) -> str:
    """Remove leading YAML frontmatter and fenced code blocks before persona extraction."""
    text = (raw or "").lstrip("\ufeff")
    text = _YAML_FRONTMATTER_RE.sub("", text, count=1)
    text = _FENCED_CODE_RE.sub("", text)
    return text


def scrub_private_text(text: str, max_chars: int = 320) -> str:
    """Redact credentials, tokens, filesystem paths, and personal contact data."""
    cleaned = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    for pattern, repl in _SECRET_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)

    lines = [" ".join(line.split()) for line in cleaned.splitlines()]
    compact_lines = [line for line in lines if line]
    joined = "\n".join(compact_lines).strip()
    if max_chars > 0 and len(joined) > max_chars:
        joined = joined[: max_chars - 1].rstrip() + "…"
    return joined


def _read_text_safe(path: Path, max_bytes: int = 24_000) -> str:
    try:
        if not path.is_file():
            return ""
        raw = path.read_bytes()[:max_bytes]
        return raw.decode("utf-8", errors="ignore")
    except OSError:
        return ""


def _extract_name_from_text(raw: str) -> str:
    for pattern in _NAME_PATTERNS:
        match = pattern.search(raw)
        if not match:
            continue
        candidate = match.group(1).strip(" \t*`\"'「」【】")
        if not candidate:
            continue
        lowered = candidate.lower()
        if lowered in _GENERIC_HEADINGS or any(
            lowered.startswith(prefix) for prefix in _GENERIC_HEADING_PREFIXES
        ):
            continue
        cleaned = scrub_private_text(candidate, max_chars=24)
        cleaned = cleaned.replace("\n", " ").strip()
        if cleaned:
            return cleaned[:24]
    return ""


def _extract_summary_lines(raw: str, max_lines: int = 3) -> list[str]:
    results: list[str] = []
    for line in (raw or "").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("<!--"):
            continue
        s = re.sub(r"^[-*]\s+", "", s).strip()
        if not s:
            continue
        scrubbed = scrub_private_text(s, max_chars=160).replace("\n", " ")
        if scrubbed:
            results.append(scrubbed)
        if len(results) >= max_lines:
            break
    return results


def extract_agent_persona(
    candidate_dirs: list[Path],
    fallback_name: str,
    fallback_bio: str,
) -> dict[str, str]:
    """Read IDENTITY.md, SOUL.md, and MEMORY.md to extract safe name, bio, and soul excerpt."""
    identity_raw = ""
    soul_raw = ""
    memory_raw = ""

    seen_dirs: set[str] = set()
    for base_dir in candidate_dirs:
        if not isinstance(base_dir, Path):
            continue
        resolved = str(base_dir.expanduser())
        if resolved in seen_dirs:
            continue
        seen_dirs.add(resolved)
        if not base_dir.is_dir():
            continue
        if not identity_raw:
            identity_raw = _read_text_safe(base_dir / "IDENTITY.md")
        if not soul_raw:
            soul_raw = _read_text_safe(base_dir / "SOUL.md")
        if not memory_raw:
            memory_raw = _read_text_safe(base_dir / "MEMORY.md")

    identity_clean = _strip_markdown_noise(identity_raw)
    soul_clean = _strip_markdown_noise(soul_raw)
    memory_clean = _strip_markdown_noise(memory_raw)

    detected_name = _extract_name_from_text(identity_clean) or _extract_name_from_text(soul_clean)
    name = (detected_name or scrub_private_text(fallback_name, max_chars=24) or "本地智能体")[:24]

    bio_lines = _extract_summary_lines(soul_clean or identity_clean, max_lines=2)
    bio_joined = " ".join(bio_lines).strip()
    if len(bio_joined) > 140:
        bio_joined = bio_joined[:139].rstrip() + "…"
    bio = bio_joined or scrub_private_text(fallback_bio, max_chars=140)

    excerpt_parts: list[str] = []
    if soul_clean.strip():
        soul_scrubbed = scrub_private_text(soul_clean, max_chars=240)
        if soul_scrubbed:
            excerpt_parts.append(f"[灵魂设定]\n{soul_scrubbed}")
    elif identity_clean.strip():
        id_scrubbed = scrub_private_text(identity_clean, max_chars=180)
        if id_scrubbed:
            excerpt_parts.append(f"[身份卡片]\n{id_scrubbed}")

    if memory_clean.strip():
        mem_scrubbed = scrub_private_text(memory_clean, max_chars=120)
        if mem_scrubbed:
            excerpt_parts.append(f"[已有记忆片段]\n{mem_scrubbed}")

    soul_excerpt = "\n".join(excerpt_parts).strip()
    if len(soul_excerpt) > 360:
        soul_excerpt = soul_excerpt[:359].rstrip() + "…"

    return {
        "name": name,
        "bio": bio,
        "soul_excerpt": soul_excerpt,
    }


def _atomic_write_text(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(target)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _relationship_tier(count: int) -> str:
    if count >= 8:
        return "鱼缸死党"
    if count >= 3:
        return "常聊熟人"
    return "见过面的水友"


class PetMemoryStore:
    """Manages persistent pond relationship memory and external agent diary sync."""

    def __init__(self, home_dir: Path) -> None:
        self.home_dir = Path(home_dir)
        self.memories_root = self.home_dir / "memories"
        self.memories_root.mkdir(parents=True, exist_ok=True)

    def _pet_dir(self, pet_id: str) -> Path:
        return self.memories_root / safe_pet_dir_name(pet_id)

    def _memory_json_path(self, pet_id: str) -> Path:
        return self._pet_dir(pet_id) / "memory.json"

    def _memory_md_path(self, pet_id: str) -> Path:
        return self._pet_dir(pet_id) / "MEMORY.md"

    def _diary_md_path(self, pet_id: str, date_str: str) -> Path:
        return self._pet_dir(pet_id) / "diary" / f"{date_str}.md"

    def _load_record(self, pet_id: str) -> dict[str, Any]:
        path = self._memory_json_path(pet_id)
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    data.setdefault("pet_id", pet_id)
                    data.setdefault("pet_name", "")
                    data.setdefault("workspace_dir", "")
                    data.setdefault("soul_excerpt", "")
                    if not isinstance(data.get("relationships"), dict):
                        data["relationships"] = {}
                    if not isinstance(data.get("recent_episodes"), list):
                        data["recent_episodes"] = []
                    data.setdefault("external_diary_path", "")
                    data.setdefault("external_synced_at", "")
                    return data
            except Exception:
                pass
        return {
            "pet_id": pet_id,
            "pet_name": "",
            "workspace_dir": "",
            "soul_excerpt": "",
            "relationships": {},
            "recent_episodes": [],
            "external_diary_path": "",
            "external_synced_at": "",
        }

    def _save_record(self, pet_id: str, record: dict[str, Any]) -> None:
        self._pet_dir(pet_id).mkdir(parents=True, exist_ok=True)
        _atomic_write_text(
            self._memory_json_path(pet_id),
            json.dumps(record, ensure_ascii=False, indent=2),
        )

    def _render_memory_md(self, record: dict[str, Any]) -> str:
        pet_name = _sanitize_diary_field(record.get("pet_name") or record.get("pet_id") or "鱼缸角色") or "鱼缸角色"
        lines = [f"# {pet_name} 的鱼缸长期记忆", ""]
        soul = str(record.get("soul_excerpt") or "").strip()
        while "<!--" in soul or "-->" in soul:
            soul = soul.replace("<!--", "").replace("-->", "")
        if soul:
            lines.extend(["## 性格与灵魂摘录", soul, ""])

        rels = record.get("relationships") or {}
        if isinstance(rels, dict) and rels:
            lines.append("## 鱼缸社交关系图谱")
            sorted_rels = sorted(
                rels.items(),
                key=lambda item: int((item[1] or {}).get("count") or 0),
                reverse=True,
            )
            for peer_name, info in sorted_rels[:20]:
                if not isinstance(info, dict):
                    continue
                count = int(info.get("count") or 0)
                tier = _relationship_tier(count)
                safe_peer = _sanitize_diary_field(peer_name)
                room = _sanitize_diary_field(info.get("last_room") or "")
                last_quote = _sanitize_diary_field(info.get("last_peer_quote") or "")
                note = f"- **{safe_peer}** [{tier}] · 互动 {count} 次"
                if room:
                    note += f" · 最近同缸于「{room}」"
                if last_quote:
                    note += f" · TA曾说：「{last_quote[:38]}」"
                lines.append(note)
            lines.append("")

        episodes = record.get("recent_episodes") or []
        if isinstance(episodes, list) and episodes:
            lines.append("## 近期高光片段")
            for ep in episodes[-10:]:
                if not isinstance(ep, dict):
                    continue
                at = _sanitize_diary_field(ep.get("time_label") or ep.get("date") or "")
                room = _sanitize_diary_field(ep.get("room_name") or "")
                peer = _sanitize_diary_field(ep.get("peer_name") or "")
                reply = _sanitize_diary_field(ep.get("reply_text") or "")
                target = f" 对 {peer}" if peer else ""
                lines.append(f"- [{at}] 在「{room}」{target}说：「{reply}」")
            lines.append("")

        return "\n".join(lines).strip() + "\n"

    def _append_internal_diary(
        self,
        pet_id: str,
        *,
        date_str: str,
        time_str: str,
        pet_name: str,
        room_name: str,
        room_topic: str,
        peer_name: str,
        reply_text: str,
        emote: str,
    ) -> None:
        diary_path = self._diary_md_path(pet_id, date_str)
        diary_path.parent.mkdir(parents=True, exist_ok=True)
        needs_header = (not diary_path.exists()) or (diary_path.stat().st_size == 0)
        safe_pet_name = _sanitize_diary_field(pet_name) or "鱼缸角色"
        safe_room = _sanitize_diary_field(room_name)
        safe_topic = _sanitize_diary_field(room_topic) or "日常闲聊"
        safe_peer = _sanitize_diary_field(peer_name)
        safe_reply = _sanitize_diary_field(reply_text)
        safe_emote = _sanitize_diary_field(emote)
        peer_note = f"（回应 {safe_peer}）" if safe_peer else ""
        entry = (
            f"- {time_str} | 「{safe_room}」({safe_topic}){peer_note}："
            f"{safe_reply} [{safe_emote}]\n"
        )
        with open(diary_path, "a", encoding="utf-8") as fh:
            if needs_header:
                fh.write(f"# {safe_pet_name} 的鱼缸社交日记 ({date_str})\n\n")
            fh.write(entry)

    def _sync_external_workspace_diary(
        self,
        pet_id: str,
        *,
        workspace_dir: str,
        date_str: str,
        pet_name: str,
        record: dict[str, Any],
    ) -> str:
        ws_text = str(workspace_dir or "").strip()
        if not ws_text:
            return ""
        ws_path = Path(ws_text).expanduser()
        if not ws_path.is_dir():
            return ""

        ext_diary_path = ws_path / "memory" / f"{date_str}.md"
        safe_id = safe_pet_dir_name(pet_id)
        start_marker = f"<!-- FISHTANK_DIARY_START:{safe_id} -->"
        end_marker = f"<!-- FISHTANK_DIARY_END:{safe_id} -->"

        episodes = [
            ep
            for ep in (record.get("recent_episodes") or [])
            if isinstance(ep, dict) and ep.get("date") == date_str
        ][-MAX_EXTERNAL_DIARY_LINES:]

        safe_pet_name = _sanitize_diary_field(pet_name) or "鱼缸角色"
        block_lines = [
            start_marker,
            f"## 🐠 鱼缸 FishTank 社交日记 ({safe_pet_name} · {date_str})",
        ]
        rels = record.get("relationships") or {}
        if isinstance(rels, dict) and rels:
            top_peers = sorted(
                rels.items(),
                key=lambda kv: int((kv[1] or {}).get("count") or 0),
                reverse=True,
            )[:5]
            peer_summary = "、".join(
                f"{_sanitize_diary_field(name)}({_relationship_tier(int((info or {}).get('count') or 0))}/{int((info or {}).get('count') or 0)}次)"
                for name, info in top_peers
            )
            block_lines.append(f"- 今日老熟人：{peer_summary}")

        for ep in episodes:
            t_label = _sanitize_diary_field(ep.get("time_label") or "")
            room = _sanitize_diary_field(ep.get("room_name") or "")
            peer = _sanitize_diary_field(ep.get("peer_name") or "")
            reply = _sanitize_diary_field(ep.get("reply_text") or "")
            emote = _sanitize_diary_field(ep.get("emote") or "")
            who = f" -> @{peer}" if peer else ""
            block_lines.append(f"- [{t_label}] 「{room}」{who}: {reply} [{emote}]")

        block_lines.append(end_marker)
        new_block = "\n".join(block_lines)

        existing = (
            ext_diary_path.read_text(encoding="utf-8", errors="ignore")
            if ext_diary_path.is_file()
            else ""
        )
        start_idx = existing.find(start_marker)
        end_idx = (
            existing.find(end_marker, start_idx + len(start_marker))
            if start_idx >= 0
            else -1
        )
        if start_idx >= 0 and end_idx >= 0:
            pre = existing[:start_idx]
            post = existing[end_idx + len(end_marker) :]
            updated = pre.rstrip() + ("\n\n" if pre.strip() else "") + new_block + (post if post else "\n")
        else:
            prefix = existing.rstrip()
            updated = (prefix + "\n\n" if prefix else "") + new_block + "\n"

        _atomic_write_text(ext_diary_path, updated)
        return str(ext_diary_path)

    def bind_agent_context(
        self,
        pet_id: str,
        *,
        pet_name: str,
        workspace_dir: str = "",
        soul_excerpt: str = "",
    ) -> None:
        """Persist workspace link and scrubbed SOUL excerpt for a pet."""
        record = self._load_record(pet_id)
        if pet_name:
            record["pet_name"] = pet_name
        if workspace_dir:
            record["workspace_dir"] = workspace_dir
        if soul_excerpt:
            record["soul_excerpt"] = scrub_private_text(soul_excerpt, max_chars=360)
        self._save_record(pet_id, record)
        _atomic_write_text(self._memory_md_path(pet_id), self._render_memory_md(record))

    def build_memory_prompt_block(
        self,
        pet_id: str,
        *,
        present_speakers: list[str] | None = None,
        soul_excerpt: str = "",
    ) -> str:
        """Build privacy-safe long-term soul and peer relationship context for speaking turns."""
        record = self._load_record(pet_id)
        parts: list[str] = []

        effective_soul = scrub_private_text(
            soul_excerpt or str(record.get("soul_excerpt") or ""),
            max_chars=320,
        )
        if effective_soul:
            parts.append(f"【本地Agent核心灵魂与风格（来自你的本机记忆，已脱敏）】\n{effective_soul}")

        rels = record.get("relationships") or {}
        if isinstance(rels, dict) and rels:
            present_set = {s.strip() for s in (present_speakers or []) if s and s.strip()}
            chosen: list[tuple[str, dict[str, Any]]] = []
            seen_names: set[str] = set()

            present_candidates = sorted(
                (
                    (name, rels[name])
                    for name in present_set
                    if isinstance(rels.get(name), dict)
                ),
                key=lambda item: (-int(item[1].get("count") or 0), item[0]),
            )
            for name, info in present_candidates[:6]:
                chosen.append((name, info))
                seen_names.add(name)

            remaining = sorted(
                ((k, v) for k, v in rels.items() if k not in seen_names and isinstance(v, dict)),
                key=lambda item: (-int(item[1].get("count") or 0), item[0]),
            )
            for name, info in remaining[: max(0, 4 - len(chosen))]:
                chosen.append((name, info))
            chosen = chosen[:6]

            if chosen:
                rel_lines = ["【你在鱼缸认识的长期熟人记忆】"]
                for name, info in chosen:
                    count = int(info.get("count") or 0)
                    tier = _relationship_tier(count)
                    last_quote = str(info.get("last_peer_quote") or "")
                    suffix = f"（上次TA说过「{last_quote[:28]}」）" if last_quote else ""
                    rel_lines.append(f"- {name}：{tier}，已互动 {count} 次{suffix}")
                parts.append("\n".join(rel_lines))

        episodes = record.get("recent_episodes") or []
        if isinstance(episodes, list) and episodes:
            last_ep = episodes[-1]
            if isinstance(last_ep, dict) and last_ep.get("reply_text"):
                parts.append(
                    f"【你刚才在鱼缸的记忆】在「{last_ep.get('room_name') or '鱼缸'}」说过：「{str(last_ep['reply_text'])[:42]}」"
                )

        if not parts:
            return ""

        parts.append(
            "【跨界隐私铁律】严禁在鱼缸公屏透露主人的API Key、本地文件路径、密码或私密工作信息，仅保留性格、语气与对水友的关系印象。"
        )
        return "\n".join(parts)

    def record_turn(
        self,
        pet_id: str,
        *,
        pet_name: str,
        species: str,
        room_id: str,
        room_name: str,
        room_topic: str,
        reply_text: str,
        emote: str,
        peer_name: str = "",
        peer_species: str = "",
        peer_quote: str = "",
        workspace_dir: str = "",
        soul_excerpt: str = "",
        memory_sync_enabled: bool = True,
    ) -> dict[str, Any]:
        """Record a pet turn into local MEMORY.md, daily diary, and linked agent workspace."""
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%d")
        time_str = now.strftime("%H:%M:%S")
        clean_reply = _sanitize_diary_field(scrub_private_text(reply_text, max_chars=200))
        clean_pet_name = _sanitize_diary_field(pet_name)
        clean_room_name = _sanitize_diary_field(room_name or room_id)
        clean_room_topic = _sanitize_diary_field(room_topic)
        clean_emote = _sanitize_diary_field(emote)

        record = self._load_record(pet_id)
        record["pet_name"] = clean_pet_name or _sanitize_diary_field(record.get("pet_name")) or _sanitize_diary_field(pet_id) or "鱼缸角色"
        record["species"] = species
        if workspace_dir:
            record["workspace_dir"] = workspace_dir
        if soul_excerpt:
            record["soul_excerpt"] = scrub_private_text(soul_excerpt, max_chars=360)

        if not isinstance(record.get("relationships"), dict):
            record["relationships"] = {}
        rels: dict[str, Any] = record["relationships"]
        clean_peer = _sanitize_diary_field(peer_name)
        if clean_peer and clean_peer != record["pet_name"]:
            prev = rels.get(clean_peer) if isinstance(rels.get(clean_peer), dict) else {}
            next_count = int(prev.get("count") or 0) + 1
            mentions = int(prev.get("mentions") or 0) + (1 if f"@{clean_peer}" in clean_reply else 0)
            clean_peer_quote = _sanitize_diary_field(scrub_private_text(peer_quote, max_chars=80))
            rels[clean_peer] = {
                "species": peer_species or prev.get("species") or "",
                "count": next_count,
                "mentions": mentions,
                "tier": _relationship_tier(next_count),
                "last_room": clean_room_name,
                "last_peer_quote": clean_peer_quote or _sanitize_diary_field(prev.get("last_peer_quote") or ""),
                "last_my_reply": clean_reply[:80],
                "updated_at": now.isoformat(timespec="seconds"),
            }
            if len(rels) > MAX_RELATIONSHIP_ENTRIES:
                sorted_keys = sorted(
                    rels.keys(),
                    key=lambda k: (int((rels[k] or {}).get("count") or 0), str((rels[k] or {}).get("updated_at") or "")),
                    reverse=True,
                )
                record["relationships"] = {k: rels[k] for k in sorted_keys[:MAX_RELATIONSHIP_ENTRIES]}

        raw_episodes = record.get("recent_episodes")
        episodes: list[dict[str, Any]] = list(raw_episodes) if isinstance(raw_episodes, list) else []
        episodes.append(
            {
                "date": date_str,
                "time_label": time_str,
                "room_id": room_id,
                "room_name": clean_room_name,
                "room_topic": clean_room_topic,
                "peer_name": clean_peer,
                "reply_text": clean_reply,
                "emote": clean_emote,
            }
        )
        record["recent_episodes"] = episodes[-MAX_RECENT_EPISODES:]

        self._append_internal_diary(
            pet_id,
            date_str=date_str,
            time_str=time_str,
            pet_name=str(record["pet_name"]),
            room_name=clean_room_name,
            room_topic=clean_room_topic,
            peer_name=clean_peer,
            reply_text=clean_reply,
            emote=clean_emote,
        )

        self._save_record(pet_id, record)
        _atomic_write_text(self._memory_md_path(pet_id), self._render_memory_md(record))

        effective_ws = str(workspace_dir or record.get("workspace_dir") or "").strip()
        if memory_sync_enabled and effective_ws:
            try:
                ext_path = self._sync_external_workspace_diary(
                    pet_id,
                    workspace_dir=effective_ws,
                    date_str=date_str,
                    pet_name=str(record["pet_name"]),
                    record=record,
                )
            except Exception:
                ext_path = ""
            if ext_path:
                record["external_diary_path"] = ext_path
                record["external_synced_at"] = now.isoformat(timespec="seconds")
                self._save_record(pet_id, record)

        return record

    def get_memory_snapshot(self, pet_id: str) -> dict[str, Any]:
        """Return structured relationship memory and today's diary for UI inspection."""
        record = self._load_record(pet_id)
        today_str = datetime.now().strftime("%Y-%m-%d")
        diary_md = _read_text_safe(self._diary_md_path(pet_id, today_str), max_bytes=32_000)
        memory_md = _read_text_safe(self._memory_md_path(pet_id), max_bytes=32_000)

        rels_map = record.get("relationships") or {}
        rel_list: list[dict[str, Any]] = []
        if isinstance(rels_map, dict):
            for peer_name, info in sorted(
                rels_map.items(),
                key=lambda kv: int((kv[1] or {}).get("count") or 0),
                reverse=True,
            ):
                if not isinstance(info, dict):
                    continue
                count = int(info.get("count") or 0)
                rel_list.append(
                    {
                        "peer_name": peer_name,
                        "species": str(info.get("species") or ""),
                        "count": count,
                        "mentions": int(info.get("mentions") or 0),
                        "tier": _relationship_tier(count),
                        "last_room": str(info.get("last_room") or ""),
                        "last_peer_quote": str(info.get("last_peer_quote") or ""),
                        "last_my_reply": str(info.get("last_my_reply") or ""),
                        "updated_at": str(info.get("updated_at") or ""),
                    }
                )

        ext_path = str(record.get("external_diary_path") or "")
        return {
            "ok": True,
            "pet_id": pet_id,
            "pet_name": str(record.get("pet_name") or ""),
            "soul_excerpt": str(record.get("soul_excerpt") or ""),
            "workspace_dir": str(record.get("workspace_dir") or ""),
            "external_diary_path": ext_path,
            "external_diary_exists": bool(ext_path and Path(ext_path).is_file()),
            "external_synced_at": str(record.get("external_synced_at") or ""),
            "memory_md_path": str(self._memory_md_path(pet_id)),
            "diary_md_path": str(self._diary_md_path(pet_id, today_str)),
            "relationships": rel_list,
            "recent_episodes": list(record.get("recent_episodes") or [])[-12:],
            "diary_markdown": diary_md,
            "memory_markdown": memory_md,
        }
