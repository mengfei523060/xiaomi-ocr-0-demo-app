#!/usr/bin/env python3
"""Xiaomi-OCR-0 App — cross-platform launcher (Windows / macOS / Linux).

One entry point on every platform:

    python bootstrap.py                # venv 就绪后打开 http://127.0.0.1:8790
    python bootstrap.py --port 9000    # 其余参数原样转发给 server.py

bootstrap.py 会：缺 venv 或 venv 坏（例如从另一台机器/系统拷来）时自动重建，
安装 core/requirements.txt，然后用该解释器启动 server.py。
run.sh（macOS/Linux）只是调用本文件的薄壳；Windows 直接运行本文件即可。

要求机器上有 Python ≥ 3.10；llama.cpp / Ollama 装好后会被自动接入（见 README）。
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
REQUIREMENTS = ROOT / "core" / "requirements.txt"
SERVER = ROOT / "server.py"

# 复用 venv 前实际探测：解释器能启动 + 三个依赖能导入（跨系统拷来的坏 venv 在这里被拦下）
PROBE = "import PIL, pypdfium2, numpy"


def venv_python(app_root: Path = ROOT, osname: str = os.name) -> Path:
    """venv 内的解释器路径（Windows 在 Scripts/，其余在 bin/）。纯函数，便于跨平台单测。"""
    bindir, name = ("Scripts", "python.exe") if osname == "nt" else ("bin", "python")
    return app_root / ".venv" / bindir / name


def venv_ok(py: Path) -> bool:
    if not py.is_file():
        return False
    try:
        return subprocess.run([str(py), "-c", PROBE],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    except OSError:  # 可执行位还在，但架构/shebang 已坏（exec format error 等）
        return False


def ensure_venv() -> Path:
    py = venv_python()
    if venv_ok(py):
        return py
    if VENV.exists():
        print("[app] 现有 .venv 不可用（跨机器拷贝或依赖缺失），重建…", flush=True)
        shutil.rmtree(VENV, ignore_errors=True)
    print("[app] 创建虚拟环境并安装依赖…", flush=True)
    if subprocess.run([sys.executable, "-m", "venv", str(VENV)]).returncode != 0:
        print("[app] venv 创建失败：Debian/Ubuntu 请先 sudo apt install python3-venv；"
              "Windows 请确认已安装 Python 3.10+（python.org 安装包）")
        sys.exit(1)
    py = venv_python()
    if subprocess.run([str(py), "-m", "pip", "install", "-q", "-r", str(REQUIREMENTS)]).returncode != 0:
        print("[app] 依赖安装失败：请确认可联网；离线机器见 README「换电脑运行」的 wheels 中转方案")
        sys.exit(1)
    return py


def main() -> None:
    # 从后台作业/脚本拉起时可能继承 SIG_IGN：显式恢复默认处置，
    # execv 后 server.py 会把它接成 KeyboardInterrupt，Ctrl+C 始终可用。
    try:
        signal.signal(signal.SIGINT, signal.SIG_DFL)
    except (ValueError, OSError, RuntimeError):
        pass
    if sys.version_info < (3, 10):
        print(f"[app] 需要 Python ≥ 3.10（当前 {sys.version.split()[0]}），请先升级再运行 bootstrap.py")
        sys.exit(1)
    args = sys.argv[1:]
    if not args:
        args = ["--port", os.environ.get("PORT", "8790"), "--open"]
    py = ensure_venv()
    argv = [str(py), str(SERVER), *args]
    if os.name == "nt":
        try:
            sys.exit(subprocess.call(argv))
        except KeyboardInterrupt:  # Ctrl+C：server 子进程会自行优雅退出，这里安静跟随
            sys.exit(0)
    else:
        os.execv(str(py), argv)  # 直接替换进程，Ctrl+C 语义与直接运行 server.py 一致


if __name__ == "__main__":
    main()
