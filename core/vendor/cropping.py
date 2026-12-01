"""Image fitting shared by the App pipeline.

来源 evaluation_pipeline/cropping.py（复制于 2026-11-27，逻辑未变）。
2026-11-30：随 region 版面模式一并移除 crop_region 与 numpy 多边形裁剪分支，
本文件只剩 fit_image，numpy 依赖随之消失。
"""
from PIL import Image

MAX_IMAGE_EDGE = 2048


def fit_image(image, max_edge=MAX_IMAGE_EDGE):
    """Downscale an image to the supported bounds while preserving its aspect ratio."""
    if image.width > max_edge or image.height > max_edge:
        image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    return image
