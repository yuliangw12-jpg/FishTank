#!/usr/bin/env python3
"""Build self-contained FishTank standalone engine via PyInstaller (--onedir).

Works on both macOS (embedded inside 鱼缸.app/Contents/Resources/engine/) and
Windows (standalone FishTank-Windows-x64.zip with FishTank.exe).
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

HIDDEN_IMPORTS = [
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.http.httptools_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.protocols.websockets.websockets_impl",
    "uvicorn.protocols.websockets.wsproto_impl",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
    "websockets.legacy",
    "websockets.legacy.server",
    "websockets.legacy.client",
    "anyio._backends._asyncio",
    "connectors.cyberpond_mcp_server",
    "client.bridge",
    "client.auto_agent_discovery",
    "client.builtin_demo_brain",
    "client.llm_runner",
    "client.pet_memory",
    "client.steam_auth",
    "server.app",
    "server.auth",
    "server.director",
    "server.models",
    "server.moderation",
    "server.safety",
    "server.storage",
]

WINDOWS_README_TXT = """========================================
  鱼缸 FishTank — Windows 免安装独立版
========================================

【快速启动】
1. 请先将整个压缩包解压到一个固定目录（不要直接在压缩包预览里双击）。
2. 双击运行 FishTank.exe 即可自动启动本地鱼缸引擎并在默认浏览器打开界面：
   http://127.0.0.1:19820/
3. 无需安装 Python 或任何环境依赖！
4. 退出方式：直接关闭弹出的 FishTank 命令行窗口即可安全停止后台引擎。

【首次打开提示说明】
由于个人开源项目未购买商业代码签名证书，Windows SmartScreen 首次可能会弹出
“Windows 已保护你的电脑”，点击「更多信息」->「仍要运行」即可。

【问题反馈 & 开源主页】
- GitHub 开源仓库：https://github.com/yuliangw12-jpg/FishTank
- 在线反馈与赞赏页：http://47.99.159.75:8765/feedback
"""


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _run_smoke_test(exe_path: Path) -> None:
    """Launch the frozen executable in an isolated temp dir and verify HTTP routes."""
    port = _find_free_port()
    with tempfile.TemporaryDirectory(prefix="fishtank_frozen_smoke_") as tmp_dir:
        tmp_home = Path(tmp_dir) / "home"
        cmd = [
            str(exe_path),
            "--bridge-port",
            str(port),
            "--home-dir",
            str(tmp_home),
            "--remote-server-ws",
            "ws://127.0.0.1:1/ws/pond",
            "--no-browser",
        ]
        print(f"==> Smoke testing frozen engine: {exe_path} (port {port})")
        proc = subprocess.Popen(
            cmd,
            cwd=tmp_dir,  # Intentionally outside repo root to prove zero source-dir dependency!
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        base = f"http://127.0.0.1:{port}"
        try:
            deadline = time.monotonic() + 25.0
            ready = False
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    out = proc.stdout.read() if proc.stdout else ""
                    raise RuntimeError(f"Frozen engine exited early ({proc.returncode}):\n{out}")
                try:
                    with urllib.request.urlopen(f"{base}/api/state", timeout=1.5) as resp:
                        if resp.status == 200:
                            ready = True
                            break
                except Exception:
                    time.sleep(0.25)
            if not ready:
                raise RuntimeError("Timed out waiting for frozen engine /api/state")

            for path in (
                "/",
                "/api/state",
                "/api/characters",
                "/api/feedback/info",
                "/assets/sponsor_wechat.jpg",
                "/assets/characters/gemini/avatar.webp",
            ):
                with urllib.request.urlopen(f"{base}{path}", timeout=3.0) as resp:
                    body = resp.read()
                    if resp.status != 200 or not body:
                        raise RuntimeError(f"Smoke check failed on {path}: status={resp.status}")
            print("==> FROZEN_ENGINE_SMOKE_TEST_OK")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3.0)


def _zip_directory(src_dir: Path, zip_path: Path, top_folder_name: str) -> None:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for item in sorted(src_dir.rglob("*")):
            if item.is_file():
                arcname = Path(top_folder_name) / item.relative_to(src_dir)
                zf.write(item, arcname=arcname.as_posix())


def main() -> None:
    parser = argparse.ArgumentParser(description="Build standalone FishTank backend engine")
    parser.add_argument(
        "--target",
        choices=("macos", "windows"),
        default="windows" if os.name == "nt" else "macos",
    )
    parser.add_argument(
        "--dist-dir",
        default=str(PROJECT_ROOT / "build_release" / "dist"),
        help="PyInstaller dist output directory",
    )
    parser.add_argument(
        "--work-dir",
        default=str(PROJECT_ROOT / "build_release" / "work"),
        help="PyInstaller work/spec directory",
    )
    parser.add_argument("--smoke-test", action="store_true", help="Run live HTTP smoke test after build")
    parser.add_argument(
        "--zip-windows",
        default="",
        help="Optional zip output path when target=windows",
    )
    args = parser.parse_args()

    dist_dir = Path(args.dist_dir).resolve()
    work_dir = Path(args.work_dir).resolve()
    dist_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    app_name = "FishTank" if args.target == "windows" else "FishTankEngine"
    bundle_dir = dist_dir / app_name
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir)

    data_specs = [
        (PROJECT_ROOT / "client" / "ui", "client/ui"),
        (PROJECT_ROOT / "client" / "cloud_endpoint.json", "client"),
        (PROJECT_ROOT / "connectors", "connectors"),
        (PROJECT_ROOT / "server" / "admin_ui.html", "server"),
        (PROJECT_ROOT / "server" / "feedback_ui.html", "server"),
        (PROJECT_ROOT / "server" / "sponsor_wechat.jpg", "server"),
    ]
    for src, _ in data_specs:
        if not src.exists():
            raise FileNotFoundError(f"Missing required bundle resource: {src}")

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name",
        app_name,
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(work_dir),
        "--specpath",
        str(work_dir),
        "--paths",
        str(PROJECT_ROOT),
        "--collect-submodules",
        "uvicorn",
    ]
    if args.target == "windows":
        ico_path = PROJECT_ROOT / "scripts" / "fishtank.ico"
        if ico_path.is_file():
            cmd.extend(["--icon", str(ico_path)])
    for src, dest in data_specs:
        cmd.extend(["--add-data", f"{src}{os.pathsep}{dest}"])
    for mod in HIDDEN_IMPORTS:
        cmd.extend(["--hidden-import", mod])

    # Avoid bundling unused heavy test packages
    for excl in ("pytest", "_pytest", "pluggy", "tkinter", "unittest"):
        cmd.extend(["--exclude-module", excl])

    cmd.append(str(PROJECT_ROOT / "start_local_all_in_one.py"))

    print("==> Running PyInstaller:", " ".join(cmd[:12]), "...")
    subprocess.run(cmd, cwd=str(PROJECT_ROOT), check=True)

    exe_name = f"{app_name}.exe" if args.target == "windows" else app_name
    exe_path = bundle_dir / exe_name
    if not exe_path.is_file():
        raise FileNotFoundError(f"Expected executable not found: {exe_path}")

    if args.smoke_test:
        _run_smoke_test(exe_path)

    if args.target == "windows" and args.zip_windows:
        (bundle_dir / "使用说明.txt").write_text(WINDOWS_README_TXT, encoding="utf-8")
        zip_out = Path(args.zip_windows).resolve()
        _zip_directory(bundle_dir, zip_out, "FishTank-Windows-x64")
        print(f"==> Packaged Windows release archive: {zip_out} ({zip_out.stat().st_size} bytes)")

    print(f"==> Standalone engine ready: {bundle_dir}")


if __name__ == "__main__":
    main()
