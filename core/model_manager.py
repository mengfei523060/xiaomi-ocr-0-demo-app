"""Built-in model detection for the App — Ollama only（与 go/core/internal/model 对齐）.

模型三平台统一走 Ollama（默认 http://127.0.0.1:11434，APP_OLLAMA_URL 可覆盖）。
前置要求（用户侧一次性完成）：安装并启动 Ollama，且已拉取 xiaomi-ocr-0
模型（ollama pull longwayxu/xiaomi-ocr-0）。App 不随包 GGUF、不导入、
不下载——只做探测与对接已装好的模型；Ollama 是共享系统服务，
本 App 不拉起、也不停止它。所有探测请求都用短超时。
"""
from __future__ import annotations

import json
import os
import shutil
import urllib.request

OLLAMA_URL = os.environ.get("APP_OLLAMA_URL", "http://127.0.0.1:11434")

MODEL_DISPLAY = "Xiaomi-OCR-0 0.8B"          # UI 展示名
PULL_HINT = "ollama pull longwayxu/xiaomi-ocr-0"

# 模型名候选（按优先级）：官方库标签 → 裸名标签 → 历史本地导入标签
# （xiaomi-ocr-0:app，老用户无缝沿用）。
_MODEL_NAMES = [
    "longwayxu/xiaomi-ocr-0:latest",
    "longwayxu/xiaomi-ocr-0:bf16",
    "xiaomi-ocr-0:latest",
    "xiaomi-ocr-0:app",
]


def _get_json(url: str, timeout: float = 0.4):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            return json.loads(resp.read())
    except Exception:  # noqa: BLE001
        return None


def _ollama_names() -> list[str]:
    data = _get_json(OLLAMA_URL + "/api/tags")
    return [m.get("name", "") for m in (data or {}).get("models", []) if m.get("name")]


def _ollama_reachable(names: list[str]) -> bool:
    """Ollama 服务是否在线（不论有没有模型）；names 为已取到的列表，避免重复探测。"""
    return bool(names) or _get_json(OLLAMA_URL + "/api/version") is not None


def _match_ollama_model(names: list[str]) -> str | None:
    """已装模型里找 xiaomi-ocr-0：先按候选优先级精确匹配，
    未命中再接受任何包含 "xiaomi-ocr-0" 的标签（自定义 tag 的本地模型）。"""
    for want in _MODEL_NAMES:
        if want in names:
            return want
    return next((n for n in names if "xiaomi-ocr-0" in n), None)


def _config_for(model_name: str) -> dict:
    return {"backend": "ollama", "base_url": OLLAMA_URL, "model": model_name}


def status() -> dict:
    """Cheap, non-mutating overview used by the UI on load."""
    ollama_exe = shutil.which("ollama")
    names = _ollama_names()
    reachable = bool(names) or (ollama_exe is not None and _ollama_reachable(names))
    installed = _match_ollama_model(names)

    preferred = _config_for(installed) if installed else None
    source = "ollama" if installed else ""

    return {
        "installed": bool(installed),
        "model": MODEL_DISPLAY,
        "runtimes": {
            "ollama": {
                "binary": ollama_exe is not None,
                "reachable": reachable,
                "model": installed,
            },
        },
        "preferred": preferred,
        "preferred_source": source,
        "hint": PULL_HINT,
    }


def serve_start() -> dict:
    """对接已装好的模型；找不到时返回带安装指引的错误。幂等。"""
    names = _ollama_names()
    installed = _match_ollama_model(names)
    if installed:
        return {"ok": True, "reused": True, "config": _config_for(installed)}
    if not shutil.which("ollama"):
        return {"ok": False,
                "error": "未安装 ollama：先到 https://ollama.com 安装（三平台），再执行 " + PULL_HINT}
    if not _ollama_reachable(names):
        return {"ok": False, "error": "Ollama 服务未运行：先执行 ollama serve 再试"}
    return {"ok": False,
            "error": "Ollama 中未找到 xiaomi-ocr-0 模型：请先执行 " + PULL_HINT + "（约 1.8 GB）"}
