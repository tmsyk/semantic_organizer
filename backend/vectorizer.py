"""
vectorizer.py – CLIP-based image embedding using sentence-transformers.

Loads the CLIP model once (lazy singleton) and exposes:
  - embed_image(path)  → np.ndarray of shape (512,)
  - embed_text(text)   → np.ndarray of shape (512,)
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image, UnidentifiedImageError

logger = logging.getLogger(__name__)

_MODEL_NAME = "clip-ViT-B-32"  # sentence-transformers model id


class CLIPVectorizer:
    """Lazy-loaded CLIP model wrapper."""

    def __init__(self, model_name: str = _MODEL_NAME) -> None:
        self.model_name = model_name
        self._model: Optional[object] = None

    # ------------------------------------------------------------------ #
    # Private                                                              #
    # ------------------------------------------------------------------ #

    def _load(self) -> None:
        """Download / load the model on first use."""
        if self._model is not None:
            return
        from sentence_transformers import SentenceTransformer  # type: ignore

        logger.info("Loading CLIP model '%s' …", self.model_name)
        self._model = SentenceTransformer(self.model_name)
        logger.info("CLIP model loaded.")

    def _normalize(self, vec: np.ndarray) -> np.ndarray:
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 0 else vec

    # ------------------------------------------------------------------ #
    # Public API                                                           #
    # ------------------------------------------------------------------ #

    def embed_image(self, path: Path) -> Optional[np.ndarray]:
        """
        Return a normalised 512-d float32 vector, or None on error.
        """
        self._load()
        try:
            img = Image.open(path).convert("RGB")
        except (UnidentifiedImageError, OSError) as exc:
            logger.warning("Cannot open %s for CLIP: %s", path, exc)
            return None

        try:
            vec = self._model.encode(img, convert_to_numpy=True)  # type: ignore[attr-defined]
            return self._normalize(vec.astype(np.float32))
        except Exception as exc:  # pragma: no cover
            logger.error("CLIP encode error for %s: %s", path, exc)
            return None

    def embed_text(self, text: str) -> Optional[np.ndarray]:
        """
        Return a normalised 512-d float32 vector for the given text, or None.
        """
        self._load()
        try:
            vec = self._model.encode(text, convert_to_numpy=True)  # type: ignore[attr-defined]
            return self._normalize(vec.astype(np.float32))
        except Exception as exc:  # pragma: no cover
            logger.error("CLIP text encode error: %s", exc)
            return None


# Module-level singleton – import and reuse across the app
vectorizer = CLIPVectorizer()
