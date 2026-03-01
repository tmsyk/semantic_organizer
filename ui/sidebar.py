"""
sidebar.py – サイドバー（フォルダパス入力＋ディレクトリツリー、Flet 0.81 対応）
"""
from __future__ import annotations
import logging
from pathlib import Path
from typing import Callable, Optional

import flet as ft

logger = logging.getLogger(__name__)


class Sidebar:
    def __init__(
        self,
        on_folder_selected: Callable[[Path], None],
        on_run_trash: Callable[[], None],
        on_reindex: Callable[[], None],
        on_threshold_changed: Callable[[float], None],
        on_generate_proposals: Callable[[list[str]], None],
        on_execute_sorting: Callable[[], None],
        on_auto_suggest: Callable[[], None],
        on_drop: Callable[[str, str], None],  # (src_path, dest_dir)
        on_history_click: Optional[Callable[[Path], None]] = None,
    ) -> None:
        self._page: Optional[ft.Page] = None
        self._on_folder_selected = on_folder_selected
        self._on_run_trash = on_run_trash
        self._on_reindex = on_reindex
        self._on_threshold_changed = on_threshold_changed
        self._on_generate_proposals = on_generate_proposals
        self._on_execute_sorting = on_execute_sorting
        self._on_auto_suggest = on_auto_suggest
        self._on_drop = on_drop
        self._on_history_click = on_history_click
        self._root: Optional[Path] = None

        # パス入力フィールド
        self._path_field = ft.TextField(
            hint_text="フォルダパスを貼り付け…",
            hint_style=ft.TextStyle(color=ft.Colors.BLUE_GREY_500),
            bgcolor=ft.Colors.BLUE_GREY_800,
            color=ft.Colors.WHITE,
            border_color=ft.Colors.TEAL_700,
            focused_border_color=ft.Colors.TEAL_300,
            border_radius=6, text_size=11,
            on_submit=self._apply_path,
        )
        self._path_error = ft.Text("", size=11, color=ft.Colors.RED_300, visible=False)

        # 履歴セクション
        self._history_column = ft.Column(spacing=2)
        self._history_container = ft.Container(
            content=self._history_column,
            visible=False,
            margin=ft.padding.only(bottom=10),
        )

        # ツリービュー
        self._tree_column = ft.Column(spacing=0, scroll=ft.ScrollMode.AUTO)
        self._tree_container = ft.Container(
            content=self._tree_column,
            visible=False,
            bgcolor=ft.Colors.BLUE_GREY_800,
            border_radius=6,
            padding=ft.padding.symmetric(vertical=4),
            height=120,
        )

        # 分類タグ入力
        self._tags_field = ft.TextField(
            hint_text="タグ（カンマ区切り）例: 風景, 人物, 猫",
            hint_style=ft.TextStyle(color=ft.Colors.BLUE_GREY_500),
            bgcolor=ft.Colors.BLUE_GREY_800,
            color=ft.Colors.WHITE,
            border_color=ft.Colors.TEAL_700,
            focused_border_color=ft.Colors.TEAL_300,
            border_radius=6, text_size=11,
        )

        # CLIP閾値スライダー
        self._threshold_value_label = ft.Text("0.22", size=11, color=ft.Colors.TEAL_200)
        self._threshold_slider = ft.Slider(
            min=0.10, max=0.50, value=0.22, divisions=40,
            label="{value:.2f}",
            active_color=ft.Colors.TEAL_400, thumb_color=ft.Colors.TEAL_200,
            on_change=self._slider_changed,
            expand=True,
        )

        self.control = ft.Container(
            width=260,
            bgcolor=ft.Colors.BLUE_GREY_900,
            border=ft.border.only(right=ft.BorderSide(1, ft.Colors.BLUE_GREY_700)),
            padding=ft.padding.all(14),
            content=ft.Column(
                [
                    # タイトル
                    ft.Row([
                        ft.Icon(ft.Icons.AUTO_AWESOME, color=ft.Colors.TEAL_300, size=20),
                        ft.Text("Semantic Organizer", size=13,
                                weight=ft.FontWeight.BOLD, color=ft.Colors.TEAL_200),
                    ], spacing=8),
                    ft.Divider(color=ft.Colors.BLUE_GREY_700, height=16),

                    # フォルダ履歴
                    ft.Text("履歴", size=10, color=ft.Colors.BLUE_GREY_500,
                            weight=ft.FontWeight.W_600),
                    self._history_container,

                    # ソースフォルダ
                    ft.Text("ソースフォルダ", size=10, color=ft.Colors.BLUE_GREY_500,
                            weight=ft.FontWeight.W_600),
                    self._path_field,
                    self._path_error,
                    ft.ElevatedButton(
                        "フォルダパスを適用", icon=ft.Icons.CHECK,
                        on_click=self._apply_path,
                        style=ft.ButtonStyle(bgcolor=ft.Colors.BLUE_GREY_700, color=ft.Colors.WHITE),
                        width=230,
                    ),
                    ft.Text("サブフォルダ一覧 (D&D先)", size=10, color=ft.Colors.BLUE_GREY_500,
                            weight=ft.FontWeight.W_600),
                    self._tree_container,

                    ft.Divider(color=ft.Colors.BLUE_GREY_700, height=16),

                    # AI振り分けアシスタント
                    ft.Text("AI振り分けアシスタント", size=10, color=ft.Colors.TEAL_300,
                            weight=ft.FontWeight.W_600),
                    ft.ElevatedButton(
                        "AIにおまかせでタグを提案", icon=ft.Icons.AUTO_FIX_HIGH,
                        on_click=lambda _: self._on_auto_suggest(),
                        style=ft.ButtonStyle(bgcolor=ft.Colors.TEAL_900, color=ft.Colors.WHITE),
                        width=230,
                    ),
                    self._tags_field,
                    ft.Row([
                        ft.ElevatedButton(
                            "振り分け提案", icon=ft.Icons.LIGHTBULB_OUTLINE,
                            on_click=self._handle_generate_proposals,
                            style=ft.ButtonStyle(bgcolor=ft.Colors.TEAL_700, color=ft.Colors.WHITE),
                            expand=True,
                        ),
                        ft.ElevatedButton(
                            "実行", icon=ft.Icons.DRIVE_FILE_MOVE_OUTLINE,
                            on_click=lambda _: self._on_execute_sorting(),
                            style=ft.ButtonStyle(bgcolor=ft.Colors.TEAL_900, color=ft.Colors.WHITE),
                            expand=True,
                        ),
                    ], spacing=4),

                    ft.Divider(color=ft.Colors.BLUE_GREY_700, height=16),

                    # メンテナンス
                    ft.Text("メンテナンス", size=10, color=ft.Colors.BLUE_GREY_500,
                            weight=ft.FontWeight.W_600),
                    ft.Text("ゴミ箱判定CLIP閾値", size=9, color=ft.Colors.BLUE_GREY_600),
                    ft.Row([self._threshold_slider, self._threshold_value_label],
                           vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    ft.Row([
                        ft.ElevatedButton(
                            "再インデックス", icon=ft.Icons.REFRESH,
                            on_click=lambda _: self._on_reindex(),
                            style=ft.ButtonStyle(bgcolor=ft.Colors.BLUE_GREY_700, color=ft.Colors.WHITE),
                            expand=True,
                        ),
                        ft.ElevatedButton(
                            "掃除", icon=ft.Icons.DELETE_SWEEP,
                            on_click=lambda _: self._on_run_trash(),
                            style=ft.ButtonStyle(bgcolor=ft.Colors.DEEP_ORANGE_900, color=ft.Colors.WHITE),
                            expand=True,
                        ),
                    ], spacing=4),
                ],
                spacing=6,
                scroll=ft.ScrollMode.AUTO,
            ),
        )

    def bind_page(self, page: ft.Page) -> None:
        self._page = page

    def _safe_update(self) -> None:
        if self._page:
            try:
                self._page.update()
            except Exception:
                pass

    def set_tags(self, tags_text: str) -> None:
        self._tags_field.value = tags_text
        self._safe_update()

    def update_history(self, history: list[Path]) -> None:
        self._history_column.controls.clear()
        for path in history:
            self._history_column.controls.append(
                ft.TextButton(
                    content=ft.Row(
                        [
                            ft.Icon(ft.Icons.HISTORY, size=14, color=ft.Colors.BLUE_GREY_400),
                            ft.Text(path.name, size=11, color=ft.Colors.BLUE_GREY_200, overflow=ft.TextOverflow.ELLIPSIS, expand=True),
                        ],
                        spacing=4,
                    ),
                    tooltip=str(path),
                    on_click=lambda _, p=path: self._on_history_click(p) if self._on_history_click else None,
                    style=ft.ButtonStyle(
                        padding=ft.padding.symmetric(horizontal=8, vertical=4),
                        shape=ft.RoundedRectangleBorder(radius=4),
                    ),
                )
            )
        self._history_container.visible = len(history) > 0
        self._safe_update()

    def set_path(self, path: Path) -> None:
        self._path_field.value = str(path)
        self._root = path
        self._build_tree(path)
        self._safe_update()

    # ------------------------------------------------------------------ #

    def _apply_path(self, _: object) -> None:
        raw = (self._path_field.value or "").strip()
        folder = Path(raw).expanduser().resolve()
        if not folder.is_dir():
            self._path_error.value = "有効なフォルダではありません"
            self._path_error.visible = True
            self._safe_update()
            return
        self._path_error.visible = False
        self._root = folder
        self._build_tree(folder)
        self._safe_update()
        self._on_folder_selected(folder)

    def _build_tree(self, root: Path) -> None:
        self._tree_column.controls.clear()
        self._tree_column.controls.append(self._tree_item(root, indent=0, is_root=True))
        self._add_children(root, indent=1)
        self._tree_container.visible = True

    def _add_children(self, parent: Path, indent: int) -> None:
        if indent > 10:
            return
        try:
            subdirs = sorted(
                [d for d in parent.iterdir() if d.is_dir() and not d.name.startswith(".")],
                key=lambda d: d.name.lower(),
            )
        except PermissionError:
            return
        for d in subdirs:
            self._tree_column.controls.append(self._tree_item(d, indent=indent))
            self._add_children(d, indent + 1)

    def _tree_item(self, path: Path, indent: int, is_root: bool = False) -> ft.Control:
        label = f"{'  ' * indent}{'📂 ' if is_root else '📁 '}{path.name}"
        
        # Folder item container
        item_content = ft.Container(
            content=ft.Text(label, size=11, color=ft.Colors.BLUE_GREY_200,
                            overflow=ft.TextOverflow.ELLIPSIS),
            padding=ft.padding.symmetric(horizontal=8, vertical=3),
            border_radius=4,
            on_click=lambda _, p=path: self._select_tree_folder(p),
            on_hover=self._tree_hover,
            data=str(path),
        )

        # Wrap in DragTarget
        return ft.DragTarget(
            group="sort",
            content=item_content,
            on_will_accept=lambda e: self._on_will_accept(e),
            on_accept=lambda e, p=path: self._handle_drop(e, p),
            on_leave=lambda e: self._on_leave(e),
        )

    def _on_will_accept(self, e: ft.DragWillAcceptEvent) -> None:
        e.control.content.bgcolor = ft.Colors.TEAL_900
        e.control.update()

    def _on_leave(self, e: ft.DragTargetEvent) -> None:
        e.control.content.bgcolor = None
        e.control.update()

    def _handle_drop(self, e: ft.DragTargetEvent, dest_path: Path) -> None:
        e.control.content.bgcolor = None
        e.control.update()
        src_path = e.src_data  # This is the string path we set in main_area.py
        if src_path:
            self._on_drop(src_path, str(dest_path))

    def _tree_hover(self, e: ft.ControlEvent) -> None:
        e.control.bgcolor = ft.Colors.BLUE_GREY_700 if e.data == "true" else None
        if self._page:
            self._page.update()

    def _select_tree_folder(self, folder: Path) -> None:
        self._path_field.value = str(folder)
        self._safe_update()
        self._on_folder_selected(folder)

    def _slider_changed(self, e: ft.ControlEvent) -> None:
        val = round(float(e.control.value), 2)
        self._threshold_value_label.value = f"{val:.2f}"
        self._safe_update()
        self._on_threshold_changed(val)

    def _handle_generate_proposals(self, _: ft.ControlEvent) -> None:
        raw_tags = (self._tags_field.value or "").strip()
        if not raw_tags:
            return
        tags = [t.strip() for t in raw_tags.split(",") if t.strip()]
        self._on_generate_proposals(tags)
