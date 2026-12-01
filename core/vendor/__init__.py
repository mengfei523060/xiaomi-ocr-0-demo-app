"""Vendored copies of the repository modules the App depends on.

Provenance (copied 2026-11-27, logic unchanged):
  otsl.py          ← postprocess/otsl.py
  document.py      ← postprocess/document.py      (import adjusted to relative .otsl)
  cropping.py      ← evaluation_pipeline/cropping.py (fit_image only)
  ollama_backend.py← pipeline/ollama_backend.py

2026-11-30: region.py / layout_regions.py 已删除 —— region 版面模式依赖从未
安装的 PaddleX，恒定回退整页；连同 numpy 与 crop_region 多边形分支一并移除。

Keeping these copies lets python/ run as a standalone folder with only
Pillow and pypdfium2 installed — see python/core/requirements.txt.
"""
