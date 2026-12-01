#!/usr/bin/env python3
"""Xiaomi-OCR-0 本地 App 三平台统一启动器（macOS / Windows / Linux）。

用法：
  python run.py                     # 默认 8790 端口 + 自动打开浏览器
  python run.py --port 9000 --open  # 自定义参数原样传给 server.py
  python run.py --stop              # 停止已运行实例（默认 8790，可配 --port）

行为：
  启动 = 检查 Python 版本 → .venv 缺依赖时自动创建/安装（Pillow, pypdfium2）
         → 用 venv 解释器启动 server.py（POSIX execv 替换自身，Ctrl+C 直达服务）；
  停止 = 按端口找监听进程 → 先确认是本应用（/api/env 的 app 标记）再停，
         优雅退出（SIGINT / taskkill），超时逐级升级（TERM → KILL / taskkill /F）。
  模型运行不需要下载：本机 Ollama 须已安装并 pull 模型
  （ollama pull longwayxu/xiaomi-ocr-0）。
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
SERVER = APP_DIR / "core" / "server.py"
REQUIREMENTS = APP_DIR / "core" / "requirements.txt"
MIN_PY = (3, 10)
PROBE = "import PIL, pypdfium2"        # 依赖探针：venv 已就绪则整个 bootstrap 为 no-op
DEFAULT_PORT = int(os.environ.get("PORT", "8790"))
KILL_WAIT_S = 5.0                      # 每级信号的优雅退出等待
APP_MARKER = "xiaomi-ocr-app"          # server.py /api/env 的应用标记，防误杀


def venv_python() -> str:
    return str(APP_DIR / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))


def _venv_usable(vpy: str, code: str) -> bool:
    """跑一段 venv 内 Python；解释器根本不可执行（OSError，如跨系统拷来的坏 venv）
    或非零退出都算不可用。"""
    try:
        return subprocess.call([vpy, "-c", code],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
    except OSError:
        return False


def _create_venv(venv_dir: Path) -> None:
    print("[bootstrap] 创建虚拟环境 .venv ...", flush=True)
    try:
        subprocess.check_call([sys.executable, "-m", "venv", str(venv_dir)])
    except subprocess.CalledProcessError:
        sys.exit("[bootstrap] 创建 .venv 失败：多为系统 Python 缺 ensurepip——"
                 "Debian/Ubuntu 先执行 sudo apt install python3-venv。")


def ensure_venv() -> str:
    """检查宿主 Python 版本，自愈式准备 .venv，返回 venv 解释器路径。"""
    if sys.version_info < MIN_PY:
        sys.exit("需要 Python {}.{} 或更高版本（当前 {}）".format(*MIN_PY, sys.version.split()[0]))
    vpy = venv_python()
    venv_dir = APP_DIR / ".venv"
    # 跨机器/跨系统拷来的坏 .venv：解释器链接悬空（venv 记的是原机器的绝对路径），
    # 或解释器是另一系统的二进制（macOS → Linux 会 Exec format error）。
    # 两种都表现为 OSError，一律整目录删掉重建——往残留目录原地跑 venv 是会崩的。
    if venv_dir.is_dir() and not _venv_usable(vpy, "pass"):
        print("[bootstrap] .venv 不可用（可能是从其他系统拷来的），删除重建 ...", flush=True)
        shutil.rmtree(venv_dir, ignore_errors=True)
    if not venv_dir.is_dir():
        _create_venv(venv_dir)
    if not _venv_usable(vpy, PROBE):
        # 解释器能用但缺依赖。跨 Python 版本拷贝（如 3.14 → 3.12）时旧 site-packages
        # 版本对不上、连 pip 都不见——先用 stdlib 自带的 ensurepip 就地补出 pip。
        if not _venv_usable(vpy, "import pip"):
            try:
                print("[bootstrap] venv 缺 pip（跨 Python 版本拷贝所致），ensurepip 补装 ...", flush=True)
                subprocess.check_call([vpy, "-m", "ensurepip", "--upgrade"],
                                      stdout=subprocess.DEVNULL)
            except (OSError, subprocess.CalledProcessError):
                # 补不出来（宿主 Python 禁用了 ensurepip 等）→ 整目录重建兜底
                print("[bootstrap] ensurepip 不可用，删除 .venv 整体重建 ...", flush=True)
                shutil.rmtree(venv_dir, ignore_errors=True)
                _create_venv(venv_dir)
        print("[bootstrap] 安装依赖（Pillow, pypdfium2）...", flush=True)
        subprocess.check_call([vpy, "-m", "pip", "install", "-q", "-r", str(REQUIREMENTS)])
    return vpy


# ---------------------------------------------------------------- 停止 --

def listening_pids(port: int) -> list[str]:
    """按端口找 LISTEN 进程 pid（跨平台，取不到的实现自动跳过）。"""
    if os.name == "nt":
        return _pids_windows(port)
    for cmd, parse in (
            (["lsof", "-nP", f"-ti", f"tcp:{port}", "-sTCP:LISTEN"], _lines_pids),
            (["ss", "-ltnp", f"sport = :{port}"], _ss_pids),
            (["fuser", f"{port}/tcp"], _lines_pids)):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            pids = parse(out.stdout) if out.returncode == 0 else []
            if pids:
                return pids
        except (OSError, subprocess.TimeoutExpired):
            continue
    return []


def _lines_pids(text: str) -> list[str]:
    return [w for line in text.split() if (w := line.strip().rstrip(":")).isdigit()]


def _ss_pids(text: str) -> list[str]:
    pids = set()
    for token in text.replace(",", " ").split():
        if token.startswith("pid=") and token[4:].isdigit():
            pids.add(token[4:])
    return sorted(pids)


def _pids_windows(port: int) -> list[str]:
    out = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True, timeout=5)
    pids = []
    for line in out.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[0].upper() == "TCP" \
                and parts[1].endswith(f":{port}") and parts[3].upper() == "LISTENING":
            pids.append(parts[4])
    return pids


def is_this_app(port: int) -> bool:
    """端口上跑的是不是本应用：/api/env 带 app 标记才允许停止。"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/env", timeout=1.5) as resp:
            return json.loads(resp.read().decode("utf-8", "replace")).get("app") == APP_MARKER
    except Exception:
        return False


def stop(port: int) -> int:
    pids = listening_pids(port)
    if not pids:
        print(f"[stop] 端口 {port} 上没有正在监听的进程。")
        return 1
    if not is_this_app(port):
        print(f"[stop] 端口 {port} 被进程 {', '.join(pids)} 占用，但它不是 Xiaomi-OCR App，拒绝停止。")
        print("       确认无误后可手动结束：Windows 任务管理器 / kill <pid>，或换端口启动。")
        return 1
    if os.name == "nt":
        _kill_windows(pids)
    else:
        _kill_posix([int(p) for p in pids])
    print(f"[stop] 已停止端口 {port} 上的 App。")
    return 0


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _kill_posix(pids: list[int]) -> None:
    # 与 Go 版 StopServer 同款升级：SIGINT → SIGTERM → SIGKILL，各等 KILL_WAIT_S
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
        alive = [p for p in pids if _alive(p)]
        if not alive:
            return
        for p in alive:
            try:
                os.kill(p, sig)
            except ProcessLookupError:
                pass
        _wait_until(lambda: not any(_alive(p) for p in alive))


def _kill_windows(pids: list[str]) -> None:
    subprocess.run(["taskkill", "/PID", *pids], capture_output=True)
    _wait_until(lambda: not _pids_alive(pids))
    still = [p for p in pids if str(p) in _pids_windows_probe()]
    if still:
        subprocess.run(["taskkill", "/F", "/PID", *still], capture_output=True)


def _pids_alive(pids: list[str]) -> bool:
    return any(str(p) in _pids_windows_probe() for p in pids)


def _pids_windows_probe() -> set[str]:
    # tasklist 比再跑 netstat 便宜，且进程退出后立即可见
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=5)
    return {line.split(",")[1].strip('"') for line in out.stdout.splitlines() if line.count(",") >= 2}


def _wait_until(done) -> None:
    deadline = time.monotonic() + KILL_WAIT_S
    while time.monotonic() < deadline:
        if done():
            return
        time.sleep(0.2)


# ---------------------------------------------------------------- 启动 --

def start(argv: list[str], port: int) -> int:
    vpy = ensure_venv()
    args = argv or ["--port", str(port), "--open"]
    if os.name == "nt":
        # 让 Ctrl+C 直达 server.py（与 run.sh 时代行为一致）
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        return subprocess.call([vpy, str(SERVER), *args])
    os.execv(vpy, [vpy, str(SERVER), *args])  # 不会返回


def parse_port(argv: list[str]) -> int:
    for i, a in enumerate(argv):
        if a == "--port" and i + 1 < len(argv):
            try:
                return int(argv[i + 1])
            except ValueError:
                sys.exit(f"--port 需要数字端口，收到：{argv[i + 1]}")
        elif a.startswith("--port="):
            try:
                return int(a.split("=", 1)[1])
            except ValueError:
                sys.exit(f"--port 需要数字端口，收到：{a}")
    return DEFAULT_PORT


def main() -> int:
    argv = sys.argv[1:]
    port = parse_port(argv)
    if "--stop" in argv:
        return stop(port)
    return start(argv, port)


if __name__ == "__main__":
    sys.exit(main())
