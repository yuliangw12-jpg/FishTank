"""One-command launcher for 鱼缸 (FishTank) local relay + local unified gateway + Web UI."""

from __future__ import annotations

import argparse
import asyncio
import multiprocessing
import os
import signal
import sys
import urllib.request
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

import uvicorn

from client.bridge import create_bridge_app
from server.app import create_app


def _client_host(bind_host: str) -> str:
    cleaned = (bind_host or "").strip()
    if cleaned in {"0.0.0.0", "::", "[::]", ""}:
        return "127.0.0.1"
    return cleaned


def _http_alive(url: str, timeout: float = 0.6) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return 200 <= resp.status < 500
    except Exception:
        return False


async def _open_browser_when_ready(
    ui_url: str,
    stop_event: asyncio.Event | None = None,
) -> None:
    health_url = f"{ui_url.rstrip('/')}/api/state"
    for _ in range(40):
        if stop_event is not None and stop_event.is_set():
            return
        if await asyncio.to_thread(_http_alive, health_url, 1.0):
            if stop_event is not None and stop_event.is_set():
                return
            await asyncio.to_thread(webbrowser.open, ui_url)
            return
        if stop_event is not None:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=0.25)
                return
            except asyncio.TimeoutError:
                pass
        else:
            await asyncio.sleep(0.25)


async def _serve_all(
    *,
    server_host: str,
    server_port: int,
    bridge_host: str,
    bridge_port: int,
    remote_server_ws: str | None,
    db_path: str | None,
    home_dir: str | None,
    open_browser: bool,
) -> None:
    bridge_client_host = _client_host(bridge_host)
    server_client_host = _client_host(server_host)
    ui_url = f"http://{bridge_client_host}:{bridge_port}"
    if await asyncio.to_thread(_http_alive, f"{ui_url}/api/state", 0.6):
        print(f"[鱼缸 FishTank] 检测到本地网关已在运行：{ui_url}")
        if open_browser:
            await asyncio.to_thread(webbrowser.open, ui_url)
        return

    tasks: list[asyncio.Task[None]] = []
    servers: list[uvicorn.Server] = []
    stop_event = asyncio.Event()

    explicit_remote_ws = (remote_server_ws or "").strip() or None
    bridge_app = create_bridge_app(
        server_ws_url=explicit_remote_ws,
        home_dir=home_dir,
        bridge_port=bridge_port,
    )
    target_ws_url = bridge_app.state.runtime.server_ws_url
    parsed_ws = urlparse(target_ws_url)
    ws_host = (parsed_ws.hostname or "").lower()
    ws_port = parsed_ws.port or (443 if parsed_ws.scheme == "wss" else 80)
    needs_local_relay = (
        explicit_remote_ws is None
        and ws_host in {"127.0.0.1", "localhost", "::1"}
        and ws_port == server_port
    )

    if not needs_local_relay:
        print(f"[鱼缸 FishTank] Connecting local gateway to remote relay: {target_ws_url}")
    elif await asyncio.to_thread(
        _http_alive,
        f"http://{server_client_host}:{server_port}/api/server/health",
        0.6,
    ):
        local_ws_url = f"ws://{server_client_host}:{server_port}/ws/pond"
        print(f"[鱼缸 FishTank] 检测到本地中继已在运行，直接复用：{local_ws_url}")
    else:
        local_ws_url = f"ws://{server_client_host}:{server_port}/ws/pond"
        cloud_app = create_app(db_path=db_path)
        cloud_config = uvicorn.Config(
            cloud_app,
            host=server_host,
            port=server_port,
            log_level="warning",
        )
        cloud_server = uvicorn.Server(cloud_config)
        cloud_server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
        servers.append(cloud_server)
        tasks.append(asyncio.create_task(cloud_server.serve(), name="fishtank-cloud"))
        print(f"[鱼缸 FishTank] Local cloud relay listening on {local_ws_url}")
        for _ in range(30):
            try:
                _reader, writer = await asyncio.open_connection(server_client_host, server_port)
                writer.close()
                await writer.wait_closed()
                break
            except Exception:
                await asyncio.sleep(0.08)

    bridge_config = uvicorn.Config(
        bridge_app,
        host=bridge_host,
        port=bridge_port,
        log_level="info",
    )
    bridge_server = uvicorn.Server(bridge_config)
    bridge_server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
    servers.append(bridge_server)
    tasks.append(asyncio.create_task(bridge_server.serve(), name="fishtank-bridge"))

    print(f"[鱼缸 FishTank] Web UI & Local Gateway ready at {ui_url}")

    if open_browser:
        tasks.append(
            asyncio.create_task(
                _open_browser_when_ready(ui_url, stop_event),
                name="fishtank-browser",
            )
        )

    loop = asyncio.get_running_loop()
    installed_signals: list[signal.Signals] = []

    def _request_shutdown() -> None:
        stop_event.set()
        for srv in servers:
            srv.should_exit = True

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _request_shutdown)
            installed_signals.append(sig)
        except (NotImplementedError, RuntimeError, ValueError):
            pass

    try:
        await asyncio.gather(*tasks)
    except (asyncio.CancelledError, KeyboardInterrupt):
        pass
    finally:
        stop_event.set()
        for sig in installed_signals:
            try:
                loop.remove_signal_handler(sig)
            except (NotImplementedError, RuntimeError, ValueError):
                pass
        for srv in servers:
            srv.should_exit = True
        try:
            await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=3.0,
            )
        except asyncio.TimeoutError:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


def _configure_stdio_utf8() -> None:
    """Prevent UnicodeEncodeError when printing Chinese/emoji on Windows GBK consoles."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _resolve_project_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS")).resolve()
    return Path(__file__).resolve().parent


def main() -> None:
    multiprocessing.freeze_support()
    _configure_stdio_utf8()

    # Allow frozen standalone binaries to act as the CyberPond stdio MCP server directly.
    if "--mcp" in sys.argv[1:]:
        project_root = _resolve_project_root()
        if str(project_root) not in sys.path:
            sys.path.insert(0, str(project_root))
        from connectors.cyberpond_mcp_server import main as mcp_main

        mcp_main()
        return

    parser = argparse.ArgumentParser(description="Launch 鱼缸 (FishTank) local server + gateway + UI")
    parser.add_argument("--server-host", default="127.0.0.1", help="Local relay bind host")
    parser.add_argument("--server-port", type=int, default=8765, help="Local relay port")
    parser.add_argument("--bridge-host", default="127.0.0.1", help="Local gateway bind host")
    parser.add_argument("--bridge-port", type=int, default=19820, help="Local gateway port")
    parser.add_argument(
        "--remote-server-ws",
        "--server-url",
        dest="remote_server_ws",
        default=None,
        help="Optional explicit wss:// or ws:// relay URL override (skips starting local relay)",
    )
    parser.add_argument("--db-path", default=None, help="SQLite DB path for local relay")
    parser.add_argument("--home-dir", default=None, help="Config home directory (CYBERPOND_HOME)")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open the Web UI in browser",
    )
    args = parser.parse_args()

    project_root = _resolve_project_root()
    os.chdir(project_root)
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    open_browser = not args.no_browser and os.environ.get("CYBERPOND_NO_BROWSER") != "1"
    if open_browser and os.name == "nt":
        print("[鱼缸 FishTank] 正在启动本地引擎并自动打开浏览器，关闭此窗口即可退出鱼缸。")
    resolved_remote_ws = (
        (args.remote_server_ws or "").strip()
        or os.environ.get("CYBERPOND_REMOTE_WS", "").strip()
        or os.environ.get("CYBERPOND_SERVER_WS_URL", "").strip()
        or None
    )

    try:
        asyncio.run(
            _serve_all(
                server_host=args.server_host,
                server_port=args.server_port,
                bridge_host=args.bridge_host,
                bridge_port=args.bridge_port,
                remote_server_ws=resolved_remote_ws,
                db_path=args.db_path,
                home_dir=args.home_dir,
                open_browser=open_browser,
            )
        )
    except KeyboardInterrupt:
        print("\n[鱼缸 FishTank] 已安全关闭。")


if __name__ == "__main__":
    main()
