"""
trash.py – Smart-Trash candidate detection & quarantine logic.

Criteria for a "Trash Candidate":
  a) short side < 256 px
  b) file size < 50 KB
  c) CLIP similarity to low-quality anchor prompts ≥ threshold
"""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

from backend.scanner import ImageMeta
from backend.vectorizer import CLIPVectorizer

logger = logging.getLogger(__name__)

# Anchor phrases used for CLIP-based trash detection
_TRASH_PROMPTS = [
    "thumbnail",
    "low quality image",
    "artifact noise",
    "blurry thumbnail",
    "pixelated image",
]

# Default similarity threshold (cosine)
DEFAULT_CLIP_THRESHOLD = 0.22

# Size thresholds
MIN_SHORT_SIDE_PX = 256
MIN_FILE_SIZE_KB = 50.0


@dataclass
class TrashVerdict:
    is_trash: bool
    reason: str  # human-readable explanation


def _cosine_max(vec: np.ndarray, anchors: list[np.ndarray]) -> float:
    """Return the maximum cosine similarity between vec and a list of anchors."""
    sims = [float(np.dot(vec, a)) for a in anchors]
    return max(sims)


class TrashDetector:
    """
    Encapsulates trash-detection logic.

    Call `build_anchor_vectors()` once (after the CLIP model is loaded)
    and then `evaluate()` per image.
    """

    def __init__(
        self,
        vectorizer: CLIPVectorizer,
        clip_threshold: float = DEFAULT_CLIP_THRESHOLD,
    ) -> None:
        self._vectorizer = vectorizer
        self.clip_threshold = clip_threshold
        self._anchor_vecs: list[np.ndarray] = []

    def build_anchor_vectors(self) -> None:
        """Pre-compute anchor embeddings for trash prompts."""
        self._anchor_vecs = []
        for prompt in _TRASH_PROMPTS:
            vec = self._vectorizer.embed_text(prompt)
            if vec is not None:
                self._anchor_vecs.append(vec)
        logger.info("Built %d trash anchor vectors.", len(self._anchor_vecs))

    def evaluate(
        self, meta: ImageMeta, image_vec: Optional[np.ndarray]
    ) -> TrashVerdict:
        """
        Apply all three checks; return the verdict with the first matched reason.
        """
        # (a) tiny image
        if meta.short_side < MIN_SHORT_SIDE_PX:
            return TrashVerdict(
                True,
                f"Short side {meta.short_side}px < {MIN_SHORT_SIDE_PX}px",
            )

        # (b) tiny file
        if meta.file_size_kb < MIN_FILE_SIZE_KB:
            return TrashVerdict(
                True,
                f"File size {meta.file_size_kb:.1f}KB < {MIN_FILE_SIZE_KB}KB",
            )

        # (c) CLIP similarity to low-quality anchors
        if image_vec is not None and self._anchor_vecs:
            sim = _cosine_max(image_vec, self._anchor_vecs)
            if sim >= self.clip_threshold:
                return TrashVerdict(
                    True,
                    f"CLIP trash similarity {sim:.3f} ≥ {self.clip_threshold}",
                )

        return TrashVerdict(False, "")


def quarantine_image(image_path: Path, quarantine_dir: Path) -> Path:
    """
    Move *image_path* into *quarantine_dir*, preserving the relative structure.
    Returns the new path.
    """
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    dest = quarantine_dir / image_path.name
    # Resolve name collision
    stem, suffix = dest.stem, dest.suffix
    counter = 1
    while dest.exists():
        dest = quarantine_dir / f"{stem}_{counter}{suffix}"
        counter += 1

    shutil.move(str(image_path), str(dest))
    logger.info("Quarantined: %s → %s", image_path, dest)
    return dest
