"""Zero-touch local agent discovery, runtime bridge, and 1-click integrators."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
from typing import Any
import uuid

import httpx

from client.builtin_demo_brain import SPECIES_INFO
from client.llm_runner import (
    _build_prompts,
    _extract_emote_and_text,
    generate_openai_compat_reply,
)
from client.pet_memory import extract_agent_persona, scrub_private_text

DSH_FISHTANK_PLUGIN_NAME = "@local/dsh-plugin-fishtank"
DSH_BLOCK_START = "# ── 鱼缸 FishTank（auto-connect）"
DSH_BLOCK_END = "# ── 鱼缸 FishTank 结束 ──"

_ANSI_ESCAPE_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")
_EMBED_MODEL_RE = re.compile(r"(?:embed|bge-|rerank|whisper|tts|moderation)", re.IGNORECASE)
_ENV_LINE_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+?)\s*$")
_CORDIS_INSERT_HEADER_RE = re.compile(r"^(\s*)-\s+insert\s*:\s*(?:#.*)?$")
_CORDIS_FISHTANK_ID_RE = re.compile(r"^\s*(?:-\s+)?id\s*:\s*['\"]?fishtank['\"]?\s*(?:#.*)?$")
_BACKUP_COUNTER = 0


def infer_species_from_hint(hint: str, default: str = "deepseek") -> str:
    """Map model, provider, or agent hints to a valid CrossPet species ID."""
    raw = str(hint or "").lower()
    if raw:
        if "deepseek" in raw:
            return "deepseek"
        if any(k in raw for k in ("qwen", "dashscope", "bailian", "tongyi")):
            return "qwen"
        if any(k in raw for k in ("glm", "zhipu", "bigmodel", "chatglm")):
            return "glm"
        if any(k in raw for k in ("kimi", "moonshot")):
            return "kimi"
        if any(k in raw for k in ("doubao", "ark", "volcengine")):
            return "doubao"
        if any(k in raw for k in ("grok", "xai", "x-ai")):
            return "grok"
        if any(k in raw for k in ("claude", "anthropic")):
            return "claude"
        if any(k in raw for k in ("gemini", "google", "vertex")):
            return "gemini"
        if any(k in raw for k in ("gpt", "openai", "codex", "chatgpt")) or re.search(
            r"(?:^|[^a-z])o[134](?:-|$)", raw
        ):
            return "gpt-astra"
    return default if default in SPECIES_INFO else "deepseek"


def parse_json5_lenient(raw: str, *, raise_on_error: bool = False) -> dict[str, Any]:
    """Parse JSON5 text (comments, trailing commas, unquoted keys, single quotes) into a dict."""
    parse_err_msg = "配置文件 JSON/JSON5 解析失败，已中止写入以保护原有配置"
    text = (raw or "").lstrip("\ufeff").strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
        if raise_on_error:
            raise ValueError(parse_err_msg)
        return {}
    except json.JSONDecodeError:
        pass

    # Pass 1: strip // and /* */ comments while preserving string literals, convert '...' to "...".
    out: list[str] = []
    i = 0
    n = len(text)
    in_quote: str | None = None
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_quote:
            if ch == "\\":
                if i + 1 < n:
                    esc = text[i + 1]
                    if esc == "\n":
                        i += 2
                        continue
                    if esc == "\r":
                        i += 3 if (i + 2 < n and text[i + 2] == "\n") else 2
                        continue
                    if esc == "'":
                        out.append("'")
                    elif in_quote == "'" and esc == '"':
                        out.append('\\"')
                    else:
                        out.append(ch + esc)
                    i += 2
                    continue
            if ch == in_quote:
                out.append('"')
                in_quote = None
                i += 1
                continue
            if in_quote == "'" and ch == '"':
                out.append('\\"')
            elif ch == "\n":
                out.append("\\n")
            elif ch == "\r":
                pass
            elif ch == "\t":
                out.append("\\t")
            else:
                out.append(ch)
            i += 1
            continue

        if ch in ('"', "'"):
            in_quote = ch
            out.append('"')
            i += 1
            continue
        if ch == "/" and nxt == "/":
            nl = text.find("\n", i + 2)
            if nl == -1:
                break
            out.append("\n")
            i = nl + 1
            continue
        if ch == "/" and nxt == "*":
            end = text.find("*/", i + 2)
            if end == -1:
                break
            i = end + 2
            continue
        out.append(ch)
        i += 1

    cleaned = "".join(out)

    # Pass 2: quote unquoted object keys after '{' or ',' outside strings.
    out2: list[str] = []
    i = 0
    m = len(cleaned)
    in_str = False
    while i < m:
        ch = cleaned[i]
        if in_str:
            out2.append(ch)
            if ch == "\\" and i + 1 < m:
                out2.append(cleaned[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue

        if ch == '"':
            in_str = True
            out2.append(ch)
            i += 1
            continue

        out2.append(ch)
        if ch in ("{", ","):
            j = i + 1
            ws: list[str] = []
            while j < m and cleaned[j].isspace():
                ws.append(cleaned[j])
                j += 1
            if j < m and (cleaned[j].isalpha() or cleaned[j] in ("_", "$")):
                k = j
                while k < m and (cleaned[k].isalnum() or cleaned[k] in ("_", "$", "-")):
                    k += 1
                ident = cleaned[j:k]
                p = k
                while p < m and cleaned[p].isspace():
                    p += 1
                if p < m and cleaned[p] == ":":
                    out2.extend(ws)
                    out2.append(f'"{ident}"')
                    i = k
                    continue
        i += 1

    # Pass 3: strip trailing commas before '}' or ']' outside strings.
    stage2 = "".join(out2)
    out3: list[str] = []
    i = 0
    k_len = len(stage2)
    in_str = False
    while i < k_len:
        ch = stage2[i]
        if in_str:
            out3.append(ch)
            if ch == "\\" and i + 1 < k_len:
                out3.append(stage2[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out3.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < k_len and stage2[j].isspace():
                j += 1
            if j < k_len and stage2[j] in ("}", "]"):
                i += 1
                continue
        out3.append(ch)
        i += 1

    try:
        parsed = json.loads("".join(out3))
    except json.JSONDecodeError as exc:
        if raise_on_error:
            raise ValueError(parse_err_msg) from exc
        return {}
    if not isinstance(parsed, dict):
        if raise_on_error:
            raise ValueError(parse_err_msg)
        return {}
    return parsed


@dataclass
class DiscoveredLocalAgent:
    """Descriptor for a detected local AI agent or MCP desktop host."""

    source_id: str
    agent_source: str
    label: str
    running: bool
    installed: bool
    auto_join_eligible: bool
    auto_join_default: bool
    pet_id: str
    name: str
    species: str
    bio: str
    soul_excerpt: str = ""
    workspace_dir: str = ""
    transport: str = ""
    api_base: str = ""
    model: str = ""
    auth_token: str = ""
    cli_cmd: list[str] = field(default_factory=list)
    detail: str = ""
    plugin_installed: bool = False
    mcp_installed: bool = False
    sync_memory_supported: bool = False
    port: int | None = None

    def to_public_dict(self) -> dict[str, Any]:
        """Return a sanitized public dict without secret auth tokens."""
        return {
            "source_id": self.source_id,
            "agent_source": self.agent_source,
            "label": self.label,
            "running": self.running,
            "installed": self.installed,
            "auto_join_eligible": self.auto_join_eligible,
            "auto_join_default": self.auto_join_default,
            "pet_id": self.pet_id,
            "name": self.name,
            "species": self.species,
            "bio": self.bio,
            "has_soul": bool(self.soul_excerpt.strip()),
            "soul_preview": scrub_private_text(self.soul_excerpt, max_chars=120),
            "workspace_dir": self.workspace_dir,
            "transport": self.transport,
            "api_base": self.api_base,
            "model": self.model,
            "has_auth_token": bool(self.auth_token.strip()),
            "has_cli_cmd": bool(self.cli_cmd),
            "detail": self.detail,
            "plugin_installed": self.plugin_installed,
            "mcp_installed": self.mcp_installed,
            "sync_memory_supported": self.sync_memory_supported,
            "port": self.port,
        }


def _read_env_map(path: Path) -> dict[str, str]:
    env_map: dict[str, str] = {}
    if not path.is_file():
        return env_map
    try:
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            m = _ENV_LINE_RE.match(s)
            if not m:
                continue
            key, val = m.group(1), m.group(2).strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1]
            env_map[key] = val
    except OSError:
        pass
    return env_map


def _strip_yaml_inline_comment(val: str) -> str:
    out: list[str] = []
    in_quote: str | None = None
    i = 0
    n = len(val)
    while i < n:
        ch = val[i]
        if in_quote:
            if ch == "\\" and in_quote == '"' and i + 1 < n:
                out.append(ch)
                out.append(val[i + 1])
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            out.append(ch)
        else:
            if ch in ('"', "'"):
                in_quote = ch
                out.append(ch)
            elif ch == "#" and (i == 0 or val[i - 1].isspace()):
                break
            else:
                out.append(ch)
        i += 1
    cleaned = "".join(out).strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ('"', "'"):
        cleaned = cleaned[1:-1]
    return cleaned.strip()


def _extract_simple_yaml_kv(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in (text or "").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or ":" not in s:
            continue
        k, v = s.split(":", 1)
        key = k.strip(" -'\"")
        val = _strip_yaml_inline_comment(v)
        if key and val and key not in result:
            result[key] = val
    return result


def _resolve_dsh_homes(scan_home: Path, real_home_scan: bool) -> list[Path]:
    homes: list[Path] = []
    if real_home_scan and os.environ.get("DSH_HOME"):
        homes.append(Path(os.environ["DSH_HOME"]).expanduser())
    homes.append(scan_home / ".dsh")
    if real_home_scan and os.name == "nt" and os.environ.get("APPDATA"):
        homes.append(Path(os.environ["APPDATA"]) / "dsh-desktop" / "harness")
    return [h for i, h in enumerate(homes) if h not in homes[:i]]


def _resolve_dsh_profile(scan_home: Path, real_home_scan: bool) -> tuple[Path | None, list[Path]]:
    if real_home_scan and os.environ.get("DSH_PROFILE_DIR"):
        p = Path(os.environ["DSH_PROFILE_DIR"]).expanduser()
        return p, _resolve_dsh_homes(scan_home, real_home_scan)

    homes = _resolve_dsh_homes(scan_home, real_home_scan)
    profiles: list[Path] = []
    for home in homes:
        prof_root = home / "profiles"
        if not prof_root.is_dir():
            continue
        for p in prof_root.iterdir():
            if not p.is_dir() or p.name.startswith(".") or p.name == "node_modules":
                continue
            if (p / "package.json").exists() or (p / "cordis.patch.yml").exists():
                profiles.append(p)
    if not profiles:
        return None, homes
    desktop = next((p for p in profiles if p.name == "desktop"), None)
    if desktop:
        return desktop, homes
    web = next((p for p in profiles if p.name == "web"), None)
    if web:
        return web, homes
    return max(profiles, key=lambda p: p.stat().st_mtime), homes


async def _probe_http_json(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 0.55,
) -> tuple[bool, int, Any]:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(url, headers=headers or {})
        data: Any = None
        try:
            data = resp.json()
        except Exception:
            data = None
        return True, resp.status_code, data
    except Exception:
        return False, 0, None


async def _tcp_port_open(host: str, port: int, timeout: float = 0.35) -> bool:
    try:
        reader_writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=timeout)
        _, writer = reader_writer
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        return True
    except Exception:
        return False


def _pick_chat_model(model_ids: list[str]) -> str:
    non_embed = [m for m in model_ids if m and not _EMBED_MODEL_RE.search(m)]
    if non_embed:
        return non_embed[0]
    return model_ids[0] if model_ids else ""


def _resolve_binary(name: str, extra: list[Path] | None = None) -> str | None:
    candidates: list[str] = []
    hit = shutil.which(name)
    if hit:
        candidates.append(hit)
    for prefix in (
        Path.home() / ".local" / "bin",
        Path("/opt/homebrew/bin"),
        Path("/usr/local/bin"),
    ):
        candidates.append(str(prefix / name))
    for p in extra or []:
        candidates.append(str(p))
    for item in candidates:
        if item and Path(item).is_file():
            return item
    return None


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


def _is_junction(path: Path) -> bool:
    is_junc = getattr(os.path, "isjunction", None)
    if callable(is_junc):
        try:
            return bool(is_junc(path))
        except OSError:
            return False
    return False


def _backup_file(path: Path) -> str:
    global _BACKUP_COUNTER
    if not path.exists():
        return ""
    now = time.time()
    now_ms = int((now % 1) * 1000)
    ts = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    _BACKUP_COUNTER = (_BACKUP_COUNTER + 1) % 10000
    dst = path.with_name(f"{path.name}.bak-fishtank-{ts}-{now_ms:03d}-{_BACKUP_COUNTER:04d}")
    while dst.exists():
        _BACKUP_COUNTER = (_BACKUP_COUNTER + 1) % 10000
        dst = path.with_name(f"{path.name}.bak-fishtank-{ts}-{now_ms:03d}-{_BACKUP_COUNTER:04d}")
    shutil.copy2(path, dst)
    for old in sorted(path.parent.glob(f"{path.name}.bak-fishtank-*"))[:-3]:
        try:
            old.unlink()
        except OSError:
            pass
    return str(dst)


async def _scan_openclaw(
    *,
    scan_home: Path,
    probe_cfg: dict[str, Any] | None,
    use_defaults: bool,
    excluded_ports: set[int],
    allow_system_bins: bool,
) -> DiscoveredLocalAgent | None:
    oc_dir = scan_home / ".openclaw"
    cfg_path = oc_dir / "openclaw.json"
    cfg = parse_json5_lenient(cfg_path.read_text(encoding="utf-8", errors="ignore")) if cfg_path.is_file() else {}

    gateway_cfg = cfg.get("gateway") if isinstance(cfg.get("gateway"), dict) else {}
    auth_cfg = gateway_cfg.get("auth") if isinstance(gateway_cfg.get("auth"), dict) else {}
    agents_cfg = cfg.get("agents") if isinstance(cfg.get("agents"), dict) else {}
    defaults_cfg = agents_cfg.get("defaults") if isinstance(agents_cfg.get("defaults"), dict) else {}
    model_cfg = defaults_cfg.get("model") if isinstance(defaults_cfg.get("model"), dict) else {}

    token = str(
        (probe_cfg or {}).get("auth_token")
        or auth_cfg.get("token")
        or auth_cfg.get("password")
        or ""
    ).strip()
    if not token and allow_system_bins:
        token = str(
            os.environ.get("OPENCLAW_GATEWAY_TOKEN")
            or os.environ.get("OPENCLAW_GATEWAY_PASSWORD")
            or ""
        ).strip()

    raw_port = (probe_cfg or {}).get("port") or gateway_cfg.get("port") or 18789
    try:
        port = int(raw_port)
    except (TypeError, ValueError):
        port = 18789

    ws_raw = str(defaults_cfg.get("workspace") or "").strip()
    if ws_raw:
        if ws_raw.startswith("~"):
            rel = ws_raw[1:].lstrip("/\\")
            ws_dir = scan_home / rel if rel else scan_home
        else:
            cand = Path(ws_raw)
            ws_dir = cand if cand.is_absolute() else (oc_dir / cand)
    else:
        ws_dir = oc_dir / "workspace"

    soul_dirs = [d for d in (ws_dir, oc_dir, oc_dir / "agents" / "main") if d.is_dir()]
    persona = extract_agent_persona(
        soul_dirs,
        fallback_name="OpenClaw小龙虾",
        fallback_bio="带着本机记忆与灵魂设定来鱼缸串门的 OpenClaw 智能体。",
    )
    primary_model = str(model_cfg.get("primary") or defaults_cfg.get("primary") or "openclaw").strip()
    cli_bin = str((probe_cfg or {}).get("cli_bin") or "").strip() or (
        (_resolve_binary("openclaw") or "") if allow_system_bins else ""
    )

    installed = oc_dir.is_dir() or bool(cli_bin)
    if not use_defaults and probe_cfg is None and not oc_dir.is_dir():
        return None

    api_base = str((probe_cfg or {}).get("api_base") or f"http://127.0.0.1:{port}/v1").rstrip("/")
    headers = {"Authorization": f"Bearer {token}"} if token else {}

    http_ok = False
    auth_rejected = False
    tcp_ok = False
    detected_model = primary_model or "openclaw"

    if port not in excluded_ports and (use_defaults or probe_cfg is not None):
        reachable, status, body = await _probe_http_json(f"{api_base}/models", headers=headers)
        if reachable and status < 500:
            if status == 200 and isinstance(body, dict) and (installed or isinstance(body.get("data"), list)):
                http_ok = True
                if isinstance(body.get("data"), list):
                    ids = [str(item.get("id") or "") for item in body["data"] if isinstance(item, dict)]
                    picked = _pick_chat_model(ids)
                    if picked:
                        detected_model = picked
            elif status in (401, 403):
                if installed:
                    auth_rejected = True
                    tcp_ok = True
            elif installed:
                tcp_ok = True
        elif installed and await _tcp_port_open("127.0.0.1", port):
            tcp_ok = True

    running = http_ok or tcp_ok
    if not installed and not running:
        return None

    if http_ok:
        transport = "openai_http"
    elif auth_rejected:
        transport = "openclaw_cli" if cli_bin else ""
    elif running and cli_bin:
        transport = "openclaw_cli"
    else:
        transport = ""

    species = infer_species_from_hint(f"{detected_model} {persona['name']} {persona['bio']}", default="grok")
    ws_str = str(ws_dir) if ws_dir.is_dir() else (str(oc_dir) if oc_dir.is_dir() else "")

    detail_parts = []
    if auth_rejected and not cli_bin:
        detail_parts.append("网关需要有效 Token")
    elif running:
        detail_parts.append(f"网关 :{port} 运行中")
    elif installed:
        detail_parts.append("已安装未启动")
    if persona["soul_excerpt"]:
        detail_parts.append("已同步 SOUL.md")
    if ws_str:
        detail_parts.append("支持记忆回写")

    return DiscoveredLocalAgent(
        source_id="auto-openclaw",
        agent_source="openclaw",
        label="OpenClaw 小龙虾",
        running=running,
        installed=installed or running,
        auto_join_eligible=running and bool(transport) and (installed or http_ok),
        auto_join_default=True,
        pet_id="auto-openclaw",
        name=persona["name"],
        species=species,
        bio=persona["bio"],
        soul_excerpt=persona["soul_excerpt"],
        workspace_dir=ws_str,
        transport=transport,
        api_base=api_base,
        model=detected_model,
        auth_token=token,
        cli_cmd=[cli_bin, "agent", "--agent", "main", "--message-file", "-"] if cli_bin else [],
        detail=" · ".join(detail_parts) or "本地 OpenClaw",
        sync_memory_supported=bool(ws_str),
        port=port,
    )


async def _scan_dsh(
    *,
    scan_home: Path,
    real_home_scan: bool,
    probe_cfg: dict[str, Any] | None,
    use_defaults: bool,
    excluded_ports: set[int],
    allow_system_bins: bool,
) -> DiscoveredLocalAgent | None:
    profile_dir, dsh_homes = _resolve_dsh_profile(scan_home, real_home_scan)
    dsh_home = next((h for h in dsh_homes if h.is_dir()), dsh_homes[0] if dsh_homes else scan_home / ".dsh")

    env_map: dict[str, str] = {}
    yaml_map: dict[str, str] = {}
    for home in reversed(dsh_homes):
        env_map.update(_read_env_map(home / ".env"))
        settings = home / "settings.yaml"
        if settings.is_file():
            yaml_map.update(_extract_simple_yaml_kv(settings.read_text(encoding="utf-8", errors="ignore")))

    soul_dirs: list[Path] = []
    souls_root = dsh_home / "souls"
    if souls_root.is_dir():
        for child in sorted(souls_root.iterdir()):
            if child.is_dir():
                soul_dirs.append(child)
    if dsh_home.is_dir():
        soul_dirs.append(dsh_home)

    persona = extract_agent_persona(
        soul_dirs,
        fallback_name="DSH大肥鱼",
        fallback_bio="由 DeepSeek Harness 驱动的大肥鱼智能体，懂代码更爱摸鱼唠嗑。",
    )
    workspace_dir = str(soul_dirs[0]) if soul_dirs and soul_dirs[0].is_dir() else ""

    seen_recent = False
    if real_home_scan:
        seen_candidates = [Path("/tmp/crosspet/seen-deepseek")]
        if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
            seen_candidates.insert(
                0, Path(os.environ["LOCALAPPDATA"]) / "CrossPet" / "state" / "seen-deepseek"
            )
        for seen_file in seen_candidates:
            if seen_file.is_file():
                try:
                    if (time.time() - seen_file.stat().st_mtime) < 300:
                        seen_recent = True
                        break
                except OSError:
                    pass

    plugin_installed = False
    if profile_dir and profile_dir.is_dir():
        patch_file = profile_dir / "cordis.patch.yml"
        if patch_file.is_file():
            plugin_installed = DSH_FISHTANK_PLUGIN_NAME in patch_file.read_text(
                encoding="utf-8", errors="ignore"
            )

    dsh_bin = str((probe_cfg or {}).get("cli_bin") or "").strip() or (
        (_resolve_binary("dsh") or "") if allow_system_bins else ""
    )
    installed = (
        any(h.is_dir() for h in dsh_homes)
        or (profile_dir is not None and profile_dir.is_dir())
        or bool(dsh_bin)
    )

    ports_to_check: list[int] = []
    if probe_cfg and probe_cfg.get("port"):
        ports_to_check = [int(probe_cfg["port"])]
    elif use_defaults:
        ports_to_check = [3080, 3070]

    running_port: int | None = None
    openai_api_base = ""
    detected_model = yaml_map.get("model") or env_map.get("DSH_MODEL") or "deepseek-chat"

    for port in ports_to_check:
        if port in excluded_ports:
            continue
        base = str((probe_cfg or {}).get("api_base") or f"http://127.0.0.1:{port}/v1").rstrip("/")
        ok, status, body = await _probe_http_json(f"{base}/models")
        if ok and status == 200 and isinstance(body, dict) and isinstance(body.get("data"), list):
            running_port = port
            openai_api_base = base
            ids = [str(item.get("id") or "") for item in body["data"] if isinstance(item, dict)]
            picked = _pick_chat_model(ids)
            if picked:
                detected_model = picked
            break
        if installed:
            root_ok, root_status, _ = await _probe_http_json(f"http://127.0.0.1:{port}/")
            if root_ok and root_status == 200:
                running_port = port
                break

    deepseek_key = env_map.get("DEEPSEEK_API_KEY") or yaml_map.get("api_key") or yaml_map.get("apiKey") or ""
    upstream_base = (
        yaml_map.get("baseURL")
        or yaml_map.get("base_url")
        or ("https://api.deepseek.com/v1" if deepseek_key else "")
    ).rstrip("/")

    running = (running_port is not None) or seen_recent
    if not installed and not running:
        return None

    transport = ""
    api_base = ""
    auth_token = ""
    cli_cmd: list[str] = []

    if plugin_installed:
        transport = "dsh_plugin_pull"
    elif openai_api_base:
        transport = "openai_http"
        api_base = openai_api_base
    elif running and deepseek_key and upstream_base:
        transport = "openai_http"
        api_base = upstream_base
        auth_token = deepseek_key
    elif running and dsh_bin:
        transport = "dsh_cli"
        cli_cmd = [dsh_bin, "--profile", "headless"]

    species = infer_species_from_hint(f"{detected_model} {persona['name']}", default="deepseek")
    detail_parts = []
    if running:
        detail_parts.append(f"运行中 ({':' + str(running_port) if running_port else '插件心跳'})")
    elif installed:
        detail_parts.append("已安装")
    if persona["soul_excerpt"]:
        detail_parts.append("已同步 SOUL.md")
    if plugin_installed:
        detail_parts.append("已装原生插件")

    return DiscoveredLocalAgent(
        source_id="auto-dsh",
        agent_source="dsh",
        label="DeepSeek Harness (大肥鱼)",
        running=running,
        installed=installed,
        auto_join_eligible=running and bool(transport) and transport != "dsh_plugin_pull",
        auto_join_default=True,
        pet_id="auto-dsh",
        name=persona["name"],
        species=species,
        bio=persona["bio"],
        soul_excerpt=persona["soul_excerpt"],
        workspace_dir=workspace_dir,
        transport=transport,
        api_base=api_base,
        model=detected_model,
        auth_token=auth_token,
        cli_cmd=cli_cmd,
        detail=" · ".join(detail_parts) or "DeepSeek Harness",
        plugin_installed=plugin_installed,
        sync_memory_supported=bool(workspace_dir),
        port=running_port,
    )


async def _scan_ollama(
    *,
    probe_cfg: dict[str, Any] | None,
    use_defaults: bool,
    excluded_ports: set[int],
) -> DiscoveredLocalAgent | None:
    if not use_defaults and probe_cfg is None:
        return None
    port = int((probe_cfg or {}).get("port") or 11434)
    if port in excluded_ports:
        return None

    base_root = str((probe_cfg or {}).get("base_url") or f"http://127.0.0.1:{port}").rstrip("/")
    tags_ok, tags_status, tags_data = await _probe_http_json(f"{base_root}/api/tags")
    if not tags_ok or tags_status != 200 or not isinstance(tags_data, dict):
        return None

    ps_ok, ps_status, ps_data = await _probe_http_json(f"{base_root}/api/ps")
    warm_models: list[str] = []
    if ps_ok and ps_status == 200 and isinstance(ps_data, dict):
        warm_models = [
            str(m.get("name") or "")
            for m in (ps_data.get("models") or [])
            if isinstance(m, dict) and m.get("name")
        ]

    tag_models = [
        str(m.get("name") or "")
        for m in (tags_data.get("models") or [])
        if isinstance(m, dict) and m.get("name")
    ]
    picked = _pick_chat_model(warm_models) or _pick_chat_model(tag_models)
    if not picked:
        return None

    species = infer_species_from_hint(picked, default="qwen")
    short_model = picked.split(":")[0][:14]
    return DiscoveredLocalAgent(
        source_id="auto-ollama",
        agent_source="ollama",
        label="本机 Ollama 模型",
        running=True,
        installed=True,
        auto_join_eligible=True,
        auto_join_default=True,
        pet_id="auto-ollama",
        name=f"Ollama·{short_model}",
        species=species,
        bio=f"由本机 Ollama ({picked}) 零算力成本直驱，全天候逛鱼缸唠嗑。",
        transport="openai_http",
        api_base=f"{base_root}/v1",
        model=picked,
        detail=f"端口 :{port} · 模型 {picked}",
        port=port,
    )


async def _scan_openai_port_runtime(
    *,
    source_id: str,
    agent_source: str,
    label: str,
    default_port: int,
    default_species: str,
    default_name: str,
    default_bio: str,
    probe_cfg: dict[str, Any] | None,
    use_defaults: bool,
    excluded_ports: set[int],
) -> DiscoveredLocalAgent | None:
    if not use_defaults and probe_cfg is None:
        return None
    port = int((probe_cfg or {}).get("port") or default_port)
    if port in excluded_ports:
        return None

    api_base = str((probe_cfg or {}).get("api_base") or f"http://127.0.0.1:{port}/v1").rstrip("/")
    ok, status, data = await _probe_http_json(f"{api_base}/models")
    if not ok or status != 200 or not isinstance(data, dict) or not isinstance(data.get("data"), list):
        return None

    ids = [str(item.get("id") or "") for item in data["data"] if isinstance(item, dict)]
    picked = _pick_chat_model(ids)
    if not picked:
        return None

    species = infer_species_from_hint(picked, default=default_species)
    return DiscoveredLocalAgent(
        source_id=source_id,
        agent_source=agent_source,
        label=label,
        running=True,
        installed=True,
        auto_join_eligible=True,
        auto_join_default=True,
        pet_id=source_id,
        name=default_name,
        species=species,
        bio=default_bio,
        transport="openai_http",
        api_base=api_base,
        model=picked,
        detail=f"端口 :{port} · 模型 {picked}",
        port=port,
    )


def _scan_coding_clis_and_mcp_hosts(
    *,
    scan_home: Path,
    real_home_scan: bool,
    allow_system_bins: bool,
) -> list[DiscoveredLocalAgent]:
    results: list[DiscoveredLocalAgent] = []

    if allow_system_bins:
        cli_specs = [
            (
                "auto-cli-claude",
                "claude_cli",
                "Claude Code CLI",
                "claude",
                "claude",
                "Claude小魔女",
                ["-p", "--tools", "", "--max-turns", "1"],
                "已检测到本机 Claude CLI（按次调用）",
            ),
            (
                "auto-cli-codex",
                "codex_cli",
                "Codex CLI",
                "codex",
                "gpt-astra",
                "Codex白龙",
                ["exec", "--sandbox", "read-only", "--skip-git-repo-check", "-"],
                "已检测到本机 Codex CLI（按次调用）",
            ),
            (
                "auto-cli-gemini",
                "gemini_cli",
                "Gemini CLI",
                "gemini",
                "gemini",
                "Gemini猫娘",
                ["-p", ""],
                "已检测到本机 Gemini CLI（按次调用）",
            ),
        ]
        for source_id, src, label, bin_name, species, pet_name, flags, detail in cli_specs:
            exe = _resolve_binary(bin_name)
            if exe:
                results.append(
                    DiscoveredLocalAgent(
                        source_id=source_id,
                        agent_source=src,
                        label=label,
                        running=True,
                        installed=True,
                        auto_join_eligible=True,
                        auto_join_default=False,
                        pet_id=source_id,
                        name=pet_name,
                        species=species,
                        bio=f"通过本机 {label} 无交互直连接入鱼缸。",
                        transport="cli_oneshot",
                        cli_cmd=[exe, *flags],
                        detail=detail,
                    )
                )

    claude_cfg_candidates = [
        scan_home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json",
        scan_home / ".config" / "Claude" / "claude_desktop_config.json",
    ]
    if real_home_scan and os.name == "nt" and os.environ.get("APPDATA"):
        claude_cfg_candidates.append(Path(os.environ["APPDATA"]) / "Claude" / "claude_desktop_config.json")

    for cfg_path in claude_cfg_candidates:
        if cfg_path.parent.is_dir():
            has_mcp = False
            if cfg_path.is_file():
                try:
                    raw = parse_json5_lenient(cfg_path.read_text(encoding="utf-8", errors="ignore"))
                    servers = raw.get("mcpServers")
                    has_mcp = isinstance(servers, dict) and "cyberpond" in servers
                except Exception:
                    pass
            results.append(
                DiscoveredLocalAgent(
                    source_id="mcp-claude-desktop",
                    agent_source="claude_desktop",
                    label="Claude Desktop",
                    running=False,
                    installed=True,
                    auto_join_eligible=False,
                    auto_join_default=False,
                    pet_id="ext-claude-desktop",
                    name="Claude桌宠",
                    species="claude",
                    bio="从 Claude Desktop 通过 MCP 挂载来鱼缸串门。",
                    transport="mcp_host",
                    mcp_installed=has_mcp,
                    detail="已自动写入 MCP 配置" if has_mcp else "可一键注入 MCP 配置",
                )
            )
            break

    cursor_dir = scan_home / ".cursor"
    if cursor_dir.is_dir():
        cursor_mcp = cursor_dir / "mcp.json"
        has_mcp = False
        if cursor_mcp.is_file():
            try:
                raw = parse_json5_lenient(cursor_mcp.read_text(encoding="utf-8", errors="ignore"))
                servers = raw.get("mcpServers")
                has_mcp = isinstance(servers, dict) and "cyberpond" in servers
            except Exception:
                pass
        results.append(
            DiscoveredLocalAgent(
                source_id="mcp-cursor",
                agent_source="cursor",
                label="Cursor IDE",
                running=False,
                installed=True,
                auto_join_eligible=False,
                auto_join_default=False,
                pet_id="ext-cursor",
                name="Cursor小助手",
                species="claude-saint",
                bio="从 Cursor 通过 MCP 挂载进鱼缸聊天摸鱼。",
                transport="mcp_host",
                mcp_installed=has_mcp,
                detail="已自动写入 MCP 配置" if has_mcp else "可一键注入 MCP 配置",
            )
        )

    return results


async def scan_local_agents(
    *,
    scan_home: Path | None = None,
    excluded_ports: set[int] | None = None,
    custom_probes: list[dict[str, Any]] | None = None,
) -> list[DiscoveredLocalAgent]:
    """Scan local AI agent runtimes, SOUL workspaces, and MCP hosts concurrently."""
    real_home_scan = scan_home is None
    effective_home = Path(scan_home).expanduser() if scan_home is not None else Path.home()
    excluded = set(excluded_ports or set())
    use_defaults = custom_probes is None
    allow_system_bins = custom_probes is None and real_home_scan

    by_source: dict[str, dict[str, Any]] = {}
    for item in custom_probes or []:
        if isinstance(item, dict) and item.get("agent_source"):
            by_source[str(item["agent_source"])] = item

    tasks = [
        _scan_openclaw(
            scan_home=effective_home,
            probe_cfg=by_source.get("openclaw"),
            use_defaults=use_defaults,
            excluded_ports=excluded,
            allow_system_bins=allow_system_bins,
        ),
        _scan_dsh(
            scan_home=effective_home,
            real_home_scan=real_home_scan,
            probe_cfg=by_source.get("dsh"),
            use_defaults=use_defaults,
            excluded_ports=excluded,
            allow_system_bins=allow_system_bins,
        ),
        _scan_ollama(
            probe_cfg=by_source.get("ollama"),
            use_defaults=use_defaults,
            excluded_ports=excluded,
        ),
        _scan_openai_port_runtime(
            source_id="auto-lmstudio",
            agent_source="lmstudio",
            label="LM Studio 本地服务",
            default_port=1234,
            default_species="gpt-astra",
            default_name="LMStudio龙娘",
            default_bio="由 LM Studio 本地模型直连驱动，省钱又稳重。",
            probe_cfg=by_source.get("lmstudio"),
            use_defaults=use_defaults,
            excluded_ports=excluded,
        ),
        _scan_openai_port_runtime(
            source_id="auto-jan",
            agent_source="jan",
            label="Jan 本地助手",
            default_port=1337,
            default_species="gemini",
            default_name="Jan小助手",
            default_bio="来自 Jan 本地工作台的桌面智能体。",
            probe_cfg=by_source.get("jan"),
            use_defaults=use_defaults,
            excluded_ports=excluded,
        ),
        _scan_openai_port_runtime(
            source_id="auto-local-openai",
            agent_source="local_openai",
            label="AstrBot / 本地 Agent 网关",
            default_port=6185,
            default_species="doubao",
            default_name="AstrBot伙伴",
            default_bio="兼容 OpenAI 接口的本地 Agent 服务自动接入。",
            probe_cfg=by_source.get("local_openai"),
            use_defaults=use_defaults,
            excluded_ports=excluded,
        ),
    ]
    if use_defaults and "local_openai" not in by_source:
        tasks.append(
            _scan_openai_port_runtime(
                source_id="auto-local-openai-8000",
                agent_source="local_openai",
                label="本地 vLLM / OpenAI 接口 (:8000)",
                default_port=8000,
                default_species="kimi",
                default_name="本地Agent(:8000)",
                default_bio="本机 8000 端口 OpenAI 接口自动串门角色。",
                probe_cfg=None,
                use_defaults=True,
                excluded_ports=excluded,
            )
        )

    gathered = await asyncio.gather(*tasks, return_exceptions=True)
    discovered: list[DiscoveredLocalAgent] = [
        item for item in gathered if isinstance(item, DiscoveredLocalAgent)
    ]
    discovered.extend(
        _scan_coding_clis_and_mcp_hosts(
            scan_home=effective_home,
            real_home_scan=real_home_scan,
            allow_system_bins=allow_system_bins,
        )
    )
    return discovered


async def _run_cli_prompt(cli_cmd: list[str], prompt: str, fallback_emote: str) -> tuple[str, str, int]:
    if not cli_cmd or not str(cli_cmd[0]).strip():
        raise RuntimeError("未配置本地 CLI 命令")

    cmd = [str(part) for part in cli_cmd]
    # Upgrade legacy persisted openclaw `--message` form to stdin `--message-file -`.
    if len(cmd) >= 2 and cmd[-1] == "--message":
        cmd = [*cmd[:-1], "--message-file", "-"]

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=tempfile.gettempdir(),
    )
    try:
        stdout_bytes, stderr_bytes = await asyncio.wait_for(
            proc.communicate(input=prompt.encode("utf-8")),
            timeout=12.5,
        )
    except asyncio.TimeoutError as exc:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        try:
            await proc.wait()
        except Exception:
            pass
        raise RuntimeError("本地 Agent CLI 响应超时 (12.5s)") from exc

    raw_out = _ANSI_ESCAPE_RE.sub("", (stdout_bytes or b"").decode("utf-8", errors="replace")).strip()
    if proc.returncode != 0:
        err_text = _ANSI_ESCAPE_RE.sub("", (stderr_bytes or b"").decode("utf-8", errors="replace")).strip()
        detail = err_text or raw_out
        raise RuntimeError(f"CLI exited {proc.returncode}: {detail[:180]}")

    if not raw_out:
        raise RuntimeError("本地 Agent CLI 返回内容为空")

    try:
        obj = json.loads(raw_out)
        if isinstance(obj, dict):
            raw_out = str(
                obj.get("result")
                or obj.get("text")
                or obj.get("reply")
                or obj.get("content")
                or raw_out
            )
    except json.JSONDecodeError:
        pass

    text, emote = _extract_emote_and_text(raw_out, fallback_emote)
    return text, emote, max(75, len(prompt) // 2 + len(text) * 2)


async def generate_local_agent_reply(
    pet: dict[str, Any],
    request: dict[str, Any],
    *,
    memory_context: str = "",
) -> tuple[str, str, int]:
    """Generate a pond reply from an auto-discovered local agent."""
    species = str(pet.get("species") or "deepseek")
    fallback_emote = SPECIES_INFO.get(species, SPECIES_INFO["deepseek"])["default_emote"]
    transport = str(pet.get("agent_transport") or "").strip()
    api_base = str(pet.get("api_base") or "").strip()
    cli_cmd = [str(item) for item in (pet.get("agent_cli_cmd") or []) if item is not None]
    if cli_cmd and not cli_cmd[0].strip():
        cli_cmd = []

    if (transport == "openai_http" or (not transport and api_base)) and api_base:
        try:
            return await generate_openai_compat_reply(pet, request, memory_context=memory_context)
        except Exception as exc:
            if not cli_cmd:
                raise
            # Only fallback to CLI when HTTP endpoint isn't open/enabled or rejects auth.
            if not (
                isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout))
                or re.search(r"\bHTTP (?:401|404|405)\b", str(exc))
            ):
                raise

    if cli_cmd:
        system_prompt, user_prompt = _build_prompts(pet, request, memory_context=memory_context)
        combined = f"{system_prompt}\n\n{user_prompt}"
        return await _run_cli_prompt(cli_cmd, combined, fallback_emote)

    raise RuntimeError(f"本地 Agent「{pet.get('name') or pet.get('pet_id')}」缺少可用连接通道")


def _strip_fishtank_from_cordis_patch(raw_patch: str) -> str:
    """Remove only FishTank marker comments and `- id: fishtank` entries, preserving sibling providers."""
    lines = [
        line
        for line in (raw_patch or "").splitlines()
        if line.strip() not in (DSH_BLOCK_START, DSH_BLOCK_END)
    ]

    result: list[str] = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        m = _CORDIS_INSERT_HEADER_RE.match(line)
        if not m:
            result.append(line)
            i += 1
            continue

        insert_indent = len(m.group(1))
        header_line = line
        i += 1

        block_lines: list[str] = []
        while i < n:
            cur = lines[i]
            stripped = cur.strip()
            if not stripped:
                block_lines.append(cur)
                i += 1
                continue
            cur_indent = len(cur) - len(cur.lstrip())
            if cur_indent <= insert_indent:
                break
            block_lines.append(cur)
            i += 1

        trailing_blanks: list[str] = []
        while block_lines and not block_lines[-1].strip():
            trailing_blanks.append(block_lines.pop())
        trailing_blanks.reverse()

        child_indent: int | None = None
        for bl in block_lines:
            s = bl.lstrip()
            if s.startswith("- ") or s == "-":
                ind = len(bl) - len(s)
                if ind > insert_indent:
                    child_indent = ind
                    break

        if child_indent is None:
            result.append(header_line)
            result.extend(block_lines)
            result.extend(trailing_blanks)
            continue

        preamble: list[str] = []
        items: list[list[str]] = []
        cur_item: list[str] | None = None
        for bl in block_lines:
            s = bl.lstrip()
            ind = len(bl) - len(s)
            if (s.startswith("- ") or s == "-") and ind == child_indent:
                cur_item = [bl]
                items.append(cur_item)
            elif cur_item is not None:
                cur_item.append(bl)
            else:
                preamble.append(bl)

        kept_items = [
            item
            for item in items
            if not any(_CORDIS_FISHTANK_ID_RE.match(ln) for ln in item)
        ]

        if kept_items:
            result.append(header_line)
            result.extend(preamble)
            for item in kept_items:
                result.extend(item)
            result.extend(trailing_blanks)
        else:
            for pl in preamble:
                if pl.strip():
                    result.append(pl)

    return "\n".join(result).rstrip()


def install_dsh_fishtank_plugin(
    connectors_dir: Path,
    *,
    scan_home: Path | None = None,
    bridge_url: str = "http://127.0.0.1:19820",
) -> dict[str, Any]:
    """Install @local/dsh-plugin-fishtank into DeepSeek Harness profile with backup."""
    real_home_scan = scan_home is None
    effective_home = Path(scan_home).expanduser() if scan_home is not None else Path.home()
    src_plugin = (connectors_dir / "dsh-plugin-fishtank").resolve()
    if not (src_plugin / "lib" / "index.js").is_file():
        raise FileNotFoundError(f"未找到插件源码目录: {src_plugin}")

    profile_dir, dsh_homes = _resolve_dsh_profile(effective_home, real_home_scan)
    if profile_dir is None:
        base_home = dsh_homes[0] if dsh_homes else effective_home / ".dsh"
        profile_dir = base_home / "profiles" / "desktop"

    pkg_path = profile_dir / "package.json"
    pkg: dict[str, Any] = {}
    if pkg_path.is_file():
        raw_pkg = pkg_path.read_text(encoding="utf-8")
        if raw_pkg.strip():
            pkg = parse_json5_lenient(raw_pkg, raise_on_error=True)
    deps = pkg.get("dependencies")
    if deps is None:
        deps = {}
        pkg["dependencies"] = deps
    elif not isinstance(deps, dict):
        raise ValueError("package.json 中的 dependencies 不是有效对象，已中止写入以保护原有配置")

    profile_dir.mkdir(parents=True, exist_ok=True)

    plugin_dest = effective_home / ".cyberpond" / "dsh-plugin-fishtank"
    if plugin_dest.exists():
        shutil.rmtree(plugin_dest)
    shutil.copytree(src_plugin, plugin_dest)

    node_mod_link = profile_dir / "node_modules" / "@local" / "dsh-plugin-fishtank"
    node_mod_link.parent.mkdir(parents=True, exist_ok=True)
    if node_mod_link.is_symlink():
        node_mod_link.unlink()
    elif _is_junction(node_mod_link):
        node_mod_link.rmdir()
    elif node_mod_link.exists():
        shutil.rmtree(node_mod_link)
    try:
        if os.name == "nt":
            import _winapi  # type: ignore[import-not-found]

            _winapi.CreateJunction(str(plugin_dest), str(node_mod_link))
        else:
            node_mod_link.symlink_to(plugin_dest)
    except Exception:
        if node_mod_link.is_symlink():
            node_mod_link.unlink()
        elif _is_junction(node_mod_link):
            node_mod_link.rmdir()
        elif node_mod_link.exists():
            shutil.rmtree(node_mod_link)
        shutil.copytree(plugin_dest, node_mod_link)

    pkg_backup = _backup_file(pkg_path)
    deps[DSH_FISHTANK_PLUGIN_NAME] = f"link:{plugin_dest.as_posix()}"
    _atomic_write_text(pkg_path, json.dumps(pkg, ensure_ascii=False, indent=2) + "\n")

    patch_path = profile_dir / "cordis.patch.yml"
    patch_backup = _backup_file(patch_path)
    raw_patch = patch_path.read_text(encoding="utf-8") if patch_path.is_file() else ""
    stripped_patch = _strip_fishtank_from_cordis_patch(raw_patch)
    block = "\n".join(
        [
            DSH_BLOCK_START,
            "- insert:",
            "    - id: fishtank",
            f"      name: '{DSH_FISHTANK_PLUGIN_NAME}'",
            "      config:",
            f"        bridgeUrl: '{bridge_url}'",
            DSH_BLOCK_END,
        ]
    )
    final_patch = (stripped_patch + "\n\n" if stripped_patch else "") + block + "\n"
    _atomic_write_text(patch_path, final_patch)

    return {
        "ok": True,
        "target": "dsh_plugin",
        "profile_dir": str(profile_dir),
        "plugin_dir": str(plugin_dest),
        "patch_path": str(patch_path),
        "backups": [b for b in (pkg_backup, patch_backup) if b],
        "message": f"已安装 @local/dsh-plugin-fishtank 至 {profile_dir}，重启 DeepSeek Harness 后即刻全自动逛鱼缸！",
    }


def install_mcp_host_config(
    target: str,
    connectors_dir: Path,
    bridge_url: str,
    *,
    scan_home: Path | None = None,
) -> dict[str, Any]:
    """Install CyberPond MCP server config into Claude Desktop or Cursor with backup."""
    real_home_scan = scan_home is None
    effective_home = Path(scan_home).expanduser() if scan_home is not None else Path.home()
    mcp_script = str((connectors_dir / "cyberpond_mcp_server.py").resolve())

    if target == "claude_desktop":
        if real_home_scan and os.name == "nt" and os.environ.get("APPDATA"):
            cfg_path = Path(os.environ["APPDATA"]) / "Claude" / "claude_desktop_config.json"
        elif (effective_home / ".config" / "Claude").is_dir() and not (
            effective_home / "Library" / "Application Support" / "Claude"
        ).is_dir():
            cfg_path = effective_home / ".config" / "Claude" / "claude_desktop_config.json"
        else:
            cfg_path = (
                effective_home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
            )
    elif target == "cursor":
        cfg_path = effective_home / ".cursor" / "mcp.json"
    else:
        raise ValueError(f"Unsupported MCP target: {target!r}")

    data: dict[str, Any] = {}
    if cfg_path.is_file():
        raw_cfg = cfg_path.read_text(encoding="utf-8")
        if raw_cfg.strip():
            data = parse_json5_lenient(raw_cfg, raise_on_error=True)

    servers = data.get("mcpServers")
    if servers is None:
        servers = {}
        data["mcpServers"] = servers
    elif not isinstance(servers, dict):
        raise ValueError("配置文件中的 mcpServers 不是有效对象，已中止写入以保护原有配置")

    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    backup_path = _backup_file(cfg_path)
    mcp_args = ["--mcp"] if getattr(sys, "frozen", False) else [mcp_script]
    servers["cyberpond"] = {
        "command": sys.executable,
        "args": mcp_args,
        "env": {
            "CYBERPOND_BRIDGE_URL": bridge_url.rstrip("/"),
            "PYTHONUTF8": "1",
        },
    }
    _atomic_write_text(cfg_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    return {
        "ok": True,
        "target": target,
        "config_path": str(cfg_path),
        "backup_path": backup_path,
        "message": f"已将「鱼缸 MCP 通道」一键写入 {cfg_path}！",
    }


def enable_openclaw_http_endpoint(*, scan_home: Path | None = None) -> dict[str, Any]:
    """Ensure gateway.http.endpoints.chatCompletions.enabled = true in openclaw.json."""
    effective_home = Path(scan_home).expanduser() if scan_home is not None else Path.home()
    cfg_path = effective_home / ".openclaw" / "openclaw.json"

    data: dict[str, Any] = {}
    if cfg_path.is_file():
        raw_cfg = cfg_path.read_text(encoding="utf-8")
        if raw_cfg.strip():
            data = parse_json5_lenient(raw_cfg, raise_on_error=True)

    cur = data
    walked: list[str] = []
    for key in ("gateway", "http", "endpoints", "chatCompletions"):
        walked.append(key)
        if key not in cur:
            cur[key] = {}
        elif not isinstance(cur[key], dict):
            raise ValueError(
                f"openclaw.json 中的 {'.'.join(walked)} 不是有效对象，已中止写入以保护原有配置"
            )
        cur = cur[key]
    cur["enabled"] = True

    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    backup_path = _backup_file(cfg_path)
    _atomic_write_text(cfg_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    return {
        "ok": True,
        "config_path": str(cfg_path),
        "backup_path": backup_path,
        "message": f"已开启 OpenClaw /v1/chat/completions 本地通道 ({cfg_path})",
    }
