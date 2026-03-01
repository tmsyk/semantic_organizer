"""
scanner.py – Recursive image scanner with Pillow & OpenCV metadata extraction.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({".jpg", ".jpeg", ".png", ".webp"})


@dataclass
class ImageMeta:
    """All metadata extracted from a single image file."""

    path: Path
    width: int = 0
    height: int = 0
    file_size_bytes: int = 0
    blurriness: float = 0.0  # higher = sharper (Laplacian variance)
    error: str = ""

    @property
    def short_side(self) -> int:
        return min(self.width, self.height)

    @property
    def file_size_kb(self) -> float:
        return self.file_size_bytes / 1024


def _compute_blurriness(path: Path) -> float:
    """
    Compute focus measure using Laplacian variance.
    Returns 0.0 on any OpenCV error.
    """
    try:
        img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            return 0.0
        lap = cv2.Laplacian(img, cv2.CV_64F)
        return float(lap.var())
    except Exception as exc:  # pragma: no cover
        logger.warning("OpenCV error for %s: %s", path, exc)
        return 0.0


def extract_metadata(path: Path) -> ImageMeta:
    """
    Extract resolution and blurriness for a single image.
    Returns an ImageMeta with `error` set if the image is unreadable.
    """
    meta = ImageMeta(path=path, file_size_bytes=path.stat().st_size)
    try:
        with Image.open(path) as img:
            meta.width, meta.height = img.size
    except UnidentifiedImageError as exc:
        meta.error = f"PIL cannot identify image: {exc}"
        logger.warning(meta.error)
        return meta
    except OSError as exc:
        meta.error = f"OS error opening image: {exc}"
        logger.warning(meta.error)
        return meta

    meta.blurriness = _compute_blurriness(path)
    return meta


def scan_directory(root: Path) -> Iterator[ImageMeta]:
    """
    Recursively scan *root* for supported image files and yield ImageMeta.
    Skips the .quarantine directory to avoid re-indexing moved files.
    """
    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")

    for file_path in root.rglob("*"):
        if ".quarantine" in file_path.parts:
            continue
        if file_path.suffix.lower() in SUPPORTED_EXTENSIONS and file_path.is_file():
            yield extract_metadata(file_path)
