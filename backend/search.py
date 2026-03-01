"""
search.py – Natural-language query → cosine similarity image ranking.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

from backend.database import ImageDatabase
from backend.vectorizer import CLIPVectorizer

logger = logging.getLogger(__name__)

DEFAULT_SIMILARITY_THRESHOLD = 0.25


@dataclass
class SearchResult:
    path: Path
    similarity: float
    width: int
    height: int
    file_size: int
    blurriness: float


def search_images(
    query: str,
    db: ImageDatabase,
    vec: CLIPVectorizer,
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
    top_k: Optional[int] = None,
) -> list[SearchResult]:
    """
    Embed *query* with CLIP, then rank all indexed images by cosine similarity.

    Parameters
    ----------
    query     : Natural-language search string (e.g. "夕焼けの海")
    db        : Open ImageDatabase instance
    vec       : CLIPVectorizer instance
    threshold : Minimum cosine similarity to include in results
    top_k     : If set, return at most this many results

    Returns
    -------
    List of SearchResult sorted by similarity descending.
    """
    query_vec = vec.embed_text(query)
    if query_vec is None:
        logger.warning("Could not embed query: %r", query)
        return []

    rows = db.get_all_with_vectors()
    if not rows:
        logger.info("No indexed images in DB.")
        return []

    results: list[SearchResult] = []
    for row in rows:
        img_vec: np.ndarray = row["vector"]
        sim = float(np.dot(query_vec, img_vec))
        if sim >= threshold:
            results.append(
                SearchResult(
                    path=Path(row["path"]),
                    similarity=sim,
                    width=row["width"],
                    height=row["height"],
                    file_size=row["file_size"],
                    blurriness=row["blurriness"],
                )
            )

    results.sort(key=lambda r: r.similarity, reverse=True)
    if top_k is not None:
        results = results[:top_k]

    logger.info("Query %r → %d results (threshold=%.2f)", query, len(results), threshold)
    return results
