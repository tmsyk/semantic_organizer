"""
organizer.py – AI-powered multi-class image classification and auto-tag suggestion.
"""
from __future__ import annotations
import logging
import numpy as np
from typing import List, Optional, Tuple

from backend.vectorizer import CLIPVectorizer

logger = logging.getLogger(__name__)

# Curated list of common categories in Japanese.
MASTER_CATEGORIES = [
    "風景", "街並み", "海", "山", "森", "空", "夕焼け", "夜景",
    "ポートレート", "集合写真", "自撮り", "赤ちゃん", "子供",
    "猫", "犬", "鳥", "動物", "生き物",
    "料理", "飲み物", "スイーツ", "カフェ",
    "書類", "手書きメモ", "スクリーンショット", "領収書", "名刺",
    "イラスト", "アニメ", "絵画", "グラフィックデザイン",
    "インテリア", "家具", "部屋の様子", "建物", "庭",
    "ファッション", "靴", "アクセサリー", "時計",
    "車", "電車", "航空機", "自転車",
    "パソコン", "スマートフォン", "家電", "ガジェット",
    "花", "植物", "マクロ撮影", "抽象的"
]


class SortingAssistant:
    def __init__(self, vectorizer: CLIPVectorizer):
        self.vectorizer = vectorizer
        self.tag_vectors: Optional[np.ndarray] = None
        self.tags: List[str] = []

    def prepare_tags(self, tags: List[str]):
        """Embed a list of text tags into normalized vectors."""
        if not tags:
            self.tag_vectors = None
            self.tags = []
            return

        self.tags = [t.strip() for t in tags if t.strip()]
        if not self.tags:
            self.tag_vectors = None
            return

        vectors = []
        for tag in self.tags:
            vec = self.vectorizer.embed_text(tag)
            if vec is not None:
                vectors.append(vec.reshape(1, -1))  # ensure (1, 512)

        if vectors:
            self.tag_vectors = np.vstack(vectors)
            logger.info(f"Prepared {len(self.tags)} sorting tags.")
        else:
            self.tag_vectors = None

    def suggest_tag(self, image_vector: np.ndarray) -> Tuple[Optional[str], float]:
        """Suggest the best matching tag for a given image vector."""
        if self.tag_vectors is None or len(self.tags) == 0:
            return None, 0.0

        iv = image_vector.flatten()
        similarities = np.dot(self.tag_vectors, iv)  # (N,)
        best_idx = int(np.argmax(similarities))
        best_tag = self.tags[best_idx]
        score = float(similarities[best_idx])

        return best_tag, score

    def discover_categories(
        self,
        image_vectors: List[np.ndarray],
        threshold: float = 0.22,
        on_progress=None,
    ) -> List[str]:
        """
        Analyze all images and discover which MASTER_CATEGORIES are present.
        Returns a list of suggested tags sorted by frequency.
        on_progress: optional callback(current, total, message)
        """
        if not image_vectors:
            return []

        total_cats = len(MASTER_CATEGORIES)
        # 1. Embed master categories one by one (with progress)
        master_vecs = []
        for i, cat in enumerate(MASTER_CATEGORIES):
            if on_progress:
                on_progress(i, total_cats, f"カテゴリ分析中… ({i+1}/{total_cats}) 「{cat}」")
            vec = self.vectorizer.embed_text(cat)
            if vec is not None:
                master_vecs.append(vec.reshape(1, -1))
            else:
                master_vecs.append(np.zeros((1, 512), dtype=np.float32))

        master_matrix = np.vstack(master_vecs)  # (M, 512)

        # 2. Stack image vectors
        img_list = []
        for v in image_vectors:
            img_list.append(v.flatten().reshape(1, -1))
        images_matrix = np.vstack(img_list)  # (I, 512)

        if on_progress:
            on_progress(total_cats, total_cats, f"類似度を計算中… ({len(img_list)}枚)")

        # 3. Similarity matrix: (I, M)
        sim_matrix = np.dot(images_matrix, master_matrix.T)

        # 4. For each image, find the best matching category
        best_indices = np.argmax(sim_matrix, axis=1)
        best_scores = np.max(sim_matrix, axis=1)

        counts: dict[str, int] = {}
        for idx, score in zip(best_indices, best_scores):
            if score >= threshold:
                tag = MASTER_CATEGORIES[int(idx)]
                counts[tag] = counts.get(tag, 0) + 1

        # Sort by count descending, return top 10
        suggested = [
            f"{tag}({count}枚)"
            for tag, count in sorted(counts.items(), key=lambda x: x[1], reverse=True)
        ]
        # Return clean tags (without count) for the tag field
        clean_tags = [
            tag for tag, _ in sorted(counts.items(), key=lambda x: x[1], reverse=True)
        ]

        logger.info(f"Discovered categories: {suggested}")
        return clean_tags[:10]
