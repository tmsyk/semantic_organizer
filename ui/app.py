"""
app.py – Main Flet application controller (Flet 0.81 compatible).
Uses page.run_thread() for background tasks and page.update() for all UI refreshes.
Includes folder history persistence.
"""
from __future__ import annotations
import json
import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional, Dict, List

import flet as ft

from backend.database import ImageDatabase
from backend.scanner import ImageMeta, scan_directory
from backend.search import search_images
from backend.trash import TrashDetector, quarantine_image
from backend.vectorizer import vectorizer as clip_vectorizer
from backend.organizer import SortingAssistant
from ui.main_area import MainArea
from ui.sidebar import Sidebar
from ui.statusbar import StatusBar

logger = logging.getLogger(__name__)
_DB_FILENAME = "semantic_organizer.db"
_CONFIG_FILENAME = ".semantic_organizer_config.json"


class SemanticOrganizerApp:
    def __init__(self) -> None:
        self._page: Optional[ft.Page] = None
        self._source_root: Optional[Path] = None
        self._db: Optional[ImageDatabase] = None
        self._trash_detector = TrashDetector(clip_vectorizer)
        self._organizer = SortingAssistant(clip_vectorizer)
        self._clip_threshold: float = 0.22

        self._proposals: Dict[int, Dict] = {}
        self._trash_candidates: Dict[int, str] = {}
        self._recent_folders: List[Path] = []

        self._status_bar: Optional[StatusBar] = None
        self._main_area: Optional[MainArea] = None
        self._sidebar: Optional[Sidebar] = None
        self._file_picker: Optional[ft.FilePicker] = None

    async def main(self, page: ft.Page) -> None:
        self._page = page
        page.title = "Semantic Organizer"
        page.theme_mode = ft.ThemeMode.DARK
        page.bgcolor = ft.Colors.BLUE_GREY_900
        page.padding = 0

        # Use native fallback for Mac as FilePicker has issues in 0.81.0
        self._file_picker = None

        self._status_bar = StatusBar()
        self._status_bar.bind_page(page)

        self._main_area = MainArea(
            on_search=self._handle_search,
            on_confirm_click=self._handle_confirm_click,
            on_select_folder=self._handle_request_folder_picker,
        )
        self._main_area.bind_page(page)

        self._sidebar = Sidebar(
            on_folder_selected=self._handle_folder_selected,
            on_run_trash=self._handle_run_trash,
            on_reindex=self._handle_reindex,
            on_threshold_changed=self._handle_threshold_changed,
            on_generate_proposals=self._handle_generate_proposals,
            on_execute_sorting=self._handle_execute_sorting,
            on_auto_suggest=self._handle_auto_suggest,
            on_drop=self._handle_drop,
            on_history_click=self._handle_folder_selected,
        )
        self._sidebar.bind_page(page)

        page.add(
            ft.Column(
                [
                    ft.Row(
                        [self._sidebar.control, self._main_area.control],
                        expand=True, spacing=0,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    self._status_bar.control,
                ],
                expand=True, spacing=0,
            )
        )

        # Load history and update UI
        self._load_config()
        self._sidebar.update_history(self._recent_folders)

    def _update(self) -> None:
        """Safely flush all pending UI changes."""
        if self._page:
            try:
                self._page.update()
            except Exception:
                pass

    # ------------------------------------------------------------------ #
    # Config / History                                                     #
    # ------------------------------------------------------------------ #

    def _get_config_path(self) -> Path:
        return Path.home() / _CONFIG_FILENAME

    def _load_config(self) -> None:
        cfg_path = self._get_config_path()
        if cfg_path.exists():
            try:
                data = json.loads(cfg_path.read_text(encoding="utf-8"))
                paths = data.get("recent_folders", [])
                self._recent_folders = [Path(p) for p in paths if Path(p).is_dir()]
            except Exception as e:
                logger.error(f"Failed to load config: {e}")

    def _save_config(self) -> None:
        cfg_path = self._get_config_path()
        try:
            data = {
                "recent_folders": [str(p) for p in self._recent_folders]
            }
            cfg_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            logger.error(f"Failed to save config: {e}")

    def _add_to_recent(self, folder: Path) -> None:
        if folder in self._recent_folders:
            self._recent_folders.remove(folder)
        self._recent_folders.insert(0, folder)
        self._recent_folders = self._recent_folders[:3]  # Limit to 3
        self._save_config()
        if self._sidebar:
            self._sidebar.update_history(self._recent_folders)

    # ------------------------------------------------------------------ #
    # Handlers                                                             #
    # ------------------------------------------------------------------ #

    def _handle_request_folder_picker(self) -> None:
        # Run osascript in a thread to prevent blocking the UI
        self._page.run_thread(self._pick_folder_native)

    def _pick_folder_native(self) -> None:
        try:
            # Native folder picker via AppleScript
            cmd = ['osascript', '-e', 'POSIX path of (choose folder with prompt "整理したい画像フォルダを選択してください")']
            result = subprocess.check_output(cmd, stderr=subprocess.STDOUT).decode('utf-8').strip()
            if result:
                folder = Path(result)
                self._handle_folder_selected(folder)
        except subprocess.CalledProcessError:
            # User cancelled or error
            pass
        except Exception as e:
            logger.error(f"Native folder picker error: {e}")

    def _handle_folder_selected(self, folder: Path) -> None:
        if not folder.is_dir():
            self._status_bar.set_status(f"⚠ 指定されたパスはフォルダではありません: {folder}")
            return
            
        self._source_root = folder
        self._add_to_recent(folder)
        
        db_path = folder / _DB_FILENAME
        if self._db:
            self._db.close()
        self._db = ImageDatabase(db_path)
        self._db.open()
        
        self._proposals.clear()
        self._trash_candidates.clear()
        
        if self._sidebar:
            self._sidebar.set_path(folder)
        if self._main_area:
            self._main_area.set_has_folder(True)
            
        self._refresh_status()
        self._show_all_images()
        self._status_bar.set_status(f"✓ フォルダを設定しました: {folder.name}")

    def _handle_reindex(self) -> None:
        if not self._source_root:
            self._status_bar.set_status("⚠ フォルダを選択してください。")
            return
        self._page.run_thread(self._reindex_worker)

    def _handle_run_trash(self) -> None:
        if not self._source_root or not self._db:
            self._status_bar.set_status("⚠ 先にインデックスを作成してください。")
            return
        if self._trash_candidates:
            self._page.run_thread(self._trash_execute_worker)
        else:
            self._page.run_thread(self._trash_preview_worker)

    def _handle_search(self, query: str) -> None:
        if not self._db:
            self._status_bar.set_status("⚠ フォルダを設定してください。")
            return
        self._page.run_thread(self._search_worker, query)

    def _handle_threshold_changed(self, value: float) -> None:
        self._clip_threshold = value
        self._trash_detector.clip_threshold = value

    def _handle_generate_proposals(self, tags: list[str]) -> None:
        if not self._db:
            self._status_bar.set_status("⚠ フォルダを設定してください。")
            return
        self._page.run_thread(self._proposal_worker, tags)

    def _handle_execute_sorting(self) -> None:
        if not self._source_root or not self._proposals:
            self._status_bar.set_status("⚠ 提案がありません。")
            return
        confirmed = [i for i, p in self._proposals.items() if p["confirmed"]]
        if not confirmed:
            self._status_bar.set_status("⚠ 画像カードのラベルをクリックして確定してください。")
            return
        self._page.run_thread(self._sorting_worker)

    def _handle_confirm_click(self, image_id: int, confirmed: bool) -> None:
        if image_id in self._proposals:
            self._proposals[image_id]["confirmed"] = confirmed
            self._show_all_images()

    def _handle_auto_suggest(self) -> None:
        if not self._db or self._db.get_indexed_count() == 0:
            self._status_bar.set_status("⚠ 先にインデックスを作成してください。")
            return
        self._page.run_thread(self._auto_suggest_worker)

    def _handle_drop(self, src_path: str, dest_dir: str) -> None:
        self._page.run_thread(self._move_file_worker, src_path, dest_dir)

    # ------------------------------------------------------------------ #
    # Background workers                                                   #
    # ------------------------------------------------------------------ #

    def _move_file_worker(self, src_path_str: str, dest_dir_str: str) -> None:
        src_path = Path(src_path_str)
        dest_dir = Path(dest_dir_str)
        
        if not src_path.exists():
            self._status_bar.set_status(f"⚠ 移動失敗: 元ファイルが見つかりません {src_path.name}")
            return

        dest_path = dest_dir / src_path.name
        if dest_path.exists():
            import time
            dest_path = dest_dir / f"{src_path.stem}_{int(time.time())}{src_path.suffix}"

        try:
            self._main_area.set_loading(True, f"移動中: {src_path.name}")
            shutil.move(str(src_path), str(dest_path))
            self._status_bar.set_status(f"✓ 移動完了: {src_path.name} → {dest_dir.name}")
            self._show_all_images()
        except Exception as e:
            logger.error(f"Move error: {e}")
            self._status_bar.set_status(f"⚠ 移動エラー: {e}")
        finally:
            self._main_area.set_loading(False)

    def _reindex_worker(self) -> None:
        assert self._source_root and self._db
        self._main_area.set_loading(True, "CLIPモデルを読み込み中…")
        self._status_bar.set_status("CLIPモデルを読み込み中…")
        self._trash_detector.build_anchor_vectors()

        indexed = 0
        for meta in scan_directory(self._source_root):
            img_id = self._db.upsert_image(
                path=meta.path, width=meta.width, height=meta.height,
                file_size=meta.file_size_bytes, blurriness=meta.blurriness,
                error=meta.error,
            )
            if not meta.error:
                self._main_area.set_loading(True, f"インデックス作成中… {indexed+1}枚目: {meta.path.name}")
                vec = clip_vectorizer.embed_image(meta.path)
                if vec is not None:
                    self._db.set_vector(img_id, vec)
                    indexed += 1
            self._status_bar.set_status(f"インデックス作成中… {indexed}枚完了")

        self._refresh_status()
        self._show_all_images()
        self._main_area.set_loading(False)
        self._status_bar.set_status(f"✓ {indexed}枚のインデックスを作成しました。")

    def _trash_preview_worker(self) -> None:
        assert self._source_root and self._db
        self._main_area.set_loading(True, "ゴミ箱候補をスキャン中…")
        self._status_bar.set_status("ゴミ箱候補をスキャン中…")
        self._trash_detector.clip_threshold = self._clip_threshold

        rows = self._db.get_all_with_vectors()
        self._trash_candidates.clear()
        for i, row in enumerate(rows):
            path = Path(row["path"])
            if not path.exists():
                continue
            meta = ImageMeta(
                path=path, width=row["width"], height=row["height"],
                file_size_bytes=row["file_size"], blurriness=row["blurriness"],
            )
            verdict = self._trash_detector.evaluate(meta, row["vector"])
            if verdict.is_trash:
                self._trash_candidates[row["id"]] = verdict.reason
            if (i + 1) % 5 == 0:
                self._main_area.set_loading(True, f"スキャン中… {i+1}/{len(rows)}")

        self._show_all_images()
        self._main_area.set_loading(False)
        count = len(self._trash_candidates)
        if count > 0:
            self._status_bar.set_status(
                f"⚠ {count}枚の削除候補（オレンジ枠）。もう一度「掃除」で移動します。"
            )
        else:
            self._status_bar.set_status("✓ 削除候補はありませんでした。")

    def _trash_execute_worker(self) -> None:
        assert self._source_root and self._db
        quarantine_dir = self._source_root / ".quarantine"
        self._main_area.set_loading(True, "ゴミ箱候補を移動中…")
        self._status_bar.set_status("ゴミ箱候補を移動中…")

        rows = self._db.get_all_rows()
        moved = 0
        for row in rows:
            if row["id"] in self._trash_candidates:
                path = Path(row["path"])
                if path.exists():
                    quarantine_image(path, quarantine_dir)
                    self._db.set_trash_flag(row["id"], True)
                    moved += 1

        self._trash_candidates.clear()
        self._refresh_status()
        self._show_all_images()
        self._main_area.set_loading(False)
        self._status_bar.set_status(f"✓ {moved}件を .quarantine/ に移動しました")

    def _search_worker(self, query: str) -> None:
        assert self._db
        self._main_area.set_loading(True, f"「{query}」を検索中… ")
        self._status_bar.set_status(f"「{query}」を検索中…")

        results = search_images(query=query, db=self._db, vec=clip_vectorizer, threshold=0.25)
        display = []
        for r in results:
            img_id = self._get_id_by_path(r.path)
            prop = self._proposals.get(img_id, {})
            display.append({
                "id": img_id, "path": r.path, "similarity": r.similarity,
                "proposed_tag": prop.get("tag"),
                "is_confirmed": prop.get("confirmed", False),
                "is_trash_candidate": img_id in self._trash_candidates,
            })
        self._main_area.display_results(display)
        self._main_area.set_loading(False)
        self._status_bar.set_status(f"✓ 「{query}」→ {len(results)}件")

    def _proposal_worker(self, tags: list[str]) -> None:
        assert self._db
        self._main_area.set_loading(True, "タグを分析中…")
        self._status_bar.set_status("タグを分析中…")
        self._organizer.prepare_tags(tags)

        rows = self._db.get_all_with_vectors()
        new_proposals = {}
        for i, row in enumerate(rows):
            if row["vector"] is not None:
                tag, score = self._organizer.suggest_tag(row["vector"])
                if tag:
                    new_proposals[row["id"]] = {"tag": tag, "confirmed": False}
            if (i + 1) % 3 == 0:
                self._main_area.set_loading(True, f"画像を分類中… {i+1}/{len(rows)}")

        self._proposals = new_proposals
        self._show_all_images()
        self._main_area.set_loading(False)
        self._status_bar.set_status(f"✓ {len(new_proposals)}枚に振り分け提案を作成しました。")

    def _auto_suggest_worker(self) -> None:
        assert self._db
        self._main_area.set_loading(True, "フォルダの内容をAIが分析中…")
        self._status_bar.set_status("フォルダの内容をAIが分析中…")

        rows = self._db.get_all_with_vectors()
        vectors = [row["vector"] for row in rows if row["vector"] is not None]

        if not vectors:
            self._main_area.set_loading(False)
            self._status_bar.set_status("⚠ ベクトルデータなし。先にインデックスを作成してください。")
            return

        def on_progress(current, total, message):
            self._main_area.set_loading(True, message)
            self._status_bar.set_status(message)

        suggested_tags = self._organizer.discover_categories(
            vectors, threshold=0.22, on_progress=on_progress
        )

        if suggested_tags:
            tags_str = ", ".join(suggested_tags)
            self._sidebar.set_tags(tags_str)
            self._main_area.set_loading(False)
            self._status_bar.set_status(f"✓ {len(suggested_tags)}個のカテゴリを発見: {tags_str}")
        else:
            self._main_area.set_loading(False)
            self._status_bar.set_status("⚠ 適切なカテゴリが見つかりませんでした。")

    def _sorting_worker(self) -> None:
        assert self._source_root and self._db
        self._main_area.set_loading(True, "画像を移動中…")
        self._status_bar.set_status("画像を移動中…")

        confirmed_ids = [i for i, p in self._proposals.items() if p["confirmed"]]
        rows = self._db.get_all_rows()

        moved_count = 0
        for row in rows:
            img_id = row["id"]
            if img_id in confirmed_ids:
                tag = self._proposals[img_id]["tag"]
                src_path = Path(row["path"])
                if not src_path.exists():
                    continue
                target_dir = self._source_root / tag
                target_dir.mkdir(exist_ok=True)
                dest_path = target_dir / src_path.name
                if dest_path.exists():
                    import time
                    dest_path = target_dir / f"{src_path.stem}_{int(time.time())}{src_path.suffix}"
                try:
                    shutil.move(str(src_path), str(dest_path))
                    moved_count += 1
                except Exception as e:
                    logger.error(f"Failed to move {src_path}: {e}")

        self._proposals.clear()
        self._show_all_images()
        self._main_area.set_loading(False)
        self._status_bar.set_status(f"✓ {moved_count}枚の画像を移動しました。")

    # ------------------------------------------------------------------ #
    # Helpers                                                              #
    # ------------------------------------------------------------------ #

    def _refresh_status(self) -> None:
        if not self._db:
            return
        self._status_bar.set_indexed_count(self._db.get_indexed_count())
        self._status_bar.set_trash_count(self._db.get_trash_count())

    def _show_all_images(self) -> None:
        if not self._db:
            return
        rows = self._db.get_all_rows()
        display = []
        for r in rows:
            if r["error"]:
                continue
            img_id = r["id"]
            prop = self._proposals.get(img_id, {})
            display.append({
                "id": img_id, "path": r["path"], "similarity": None,
                "proposed_tag": prop.get("tag"),
                "is_confirmed": prop.get("confirmed", False),
                "is_trash_candidate": img_id in self._trash_candidates,
            })
        self._main_area.display_all(display)

    def _get_id_by_path(self, path: str) -> int:
        if not self._db:
            return -1
        rows = self._db.get_all_rows()
        for r in rows:
            if r["path"] == str(path):
                return r["id"]
        return -1
