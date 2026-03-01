"""
main_area.py – 検索バー＋画像グリッド＋ローディング (Flet 0.81 対応)
"""
from __future__ import annotations
import logging
from pathlib import Path
from typing import Callable, Optional

import flet as ft

logger = logging.getLogger(__name__)
_THUMB_SIZE = 160
_CELL_SPACING = 8


def _card_hover(e: ft.ControlEvent) -> None:
    c = e.control
    c.border = ft.border.all(
        1, ft.Colors.TEAL_300 if e.data == "true" else ft.Colors.BLUE_GREY_700,
    )
    if c.page:
        c.page.update()


def _make_image_card(
    image_path: Path,
    image_id: int,
    similarity: Optional[float] = None,
    proposed_tag: Optional[str] = None,
    is_confirmed: bool = False,
    is_trash_candidate: bool = False,
    on_confirm_click: Optional[Callable] = None,
) -> ft.Control:
    # Similarity badge
    sim_badge = ft.Container(height=0)
    if similarity is not None:
        sim_badge = ft.Container(
            ft.Text(f"類似度: {similarity:.2f}", size=10, color=ft.Colors.WHITE,
                    weight=ft.FontWeight.BOLD),
            bgcolor=ft.Colors.TEAL_700, border_radius=4,
            padding=ft.padding.symmetric(horizontal=4, vertical=2),
        )

    # Proposal label
    proposal_ui = ft.Container(height=0)
    if proposed_tag:
        proposal_ui = ft.Container(
            content=ft.Row(
                [
                    ft.Icon(
                        ft.Icons.CHECK_CIRCLE if is_confirmed else ft.Icons.RADIO_BUTTON_UNCHECKED,
                        size=14,
                        color=ft.Colors.TEAL_300 if is_confirmed else ft.Colors.BLUE_GREY_400,
                    ),
                    ft.Text(
                        proposed_tag,
                        size=10,
                        color=ft.Colors.WHITE if is_confirmed else ft.Colors.BLUE_GREY_200,
                        weight=ft.FontWeight.BOLD if is_confirmed else ft.FontWeight.NORMAL,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        expand=True,
                    ),
                ],
                spacing=4,
            ),
            bgcolor=ft.Colors.TEAL_900 if is_confirmed else ft.Colors.BLUE_GREY_700,
            border_radius=4,
            padding=ft.padding.symmetric(horizontal=6, vertical=4),
            on_click=lambda _: on_confirm_click(image_id, not is_confirmed) if on_confirm_click else None,
        )

    # Trash candidate
    trash_ui = ft.Container(height=0)
    if is_trash_candidate:
        trash_ui = ft.Container(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.WARNING_AMBER, size=14, color=ft.Colors.ORANGE_300),
                    ft.Text("削除候補", size=10, color=ft.Colors.ORANGE_300, weight=ft.FontWeight.BOLD),
                ],
                spacing=4,
            ),
            bgcolor=ft.Colors.with_opacity(0.3, ft.Colors.ORANGE_900),
            border_radius=4,
            padding=ft.padding.symmetric(horizontal=6, vertical=3),
        )

    border_color = ft.Colors.BLUE_GREY_700
    if is_trash_candidate:
        border_color = ft.Colors.ORANGE_700
    elif is_confirmed:
        border_color = ft.Colors.TEAL_700

    # The card itself
    card = ft.Container(
        content=ft.Column(
            [
                ft.Container(
                    content=ft.Image(
                        src=str(image_path), fit=ft.BoxFit.COVER,
                        border_radius=ft.border_radius.only(top_left=8, top_right=8),
                        error_content=ft.Icon(ft.Icons.BROKEN_IMAGE, color=ft.Colors.BLUE_GREY_600),
                    ),
                    width=_THUMB_SIZE, height=_THUMB_SIZE,
                    clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                ),
                ft.Container(
                    content=ft.Column([
                        ft.Text(image_path.name, size=10, color=ft.Colors.BLUE_GREY_200,
                                overflow=ft.TextOverflow.ELLIPSIS, max_lines=1),
                        sim_badge,
                        proposal_ui,
                        trash_ui,
                    ], spacing=2),
                    padding=ft.padding.symmetric(horizontal=6, vertical=4),
                ),
            ],
            spacing=0,
        ),
        bgcolor=ft.Colors.BLUE_GREY_800, border_radius=8, width=_THUMB_SIZE,
        border=ft.border.all(1, border_color),
        shadow=ft.BoxShadow(blur_radius=6, color=ft.Colors.with_opacity(0.3, ft.Colors.BLACK)),
        tooltip=str(image_path),
        on_hover=_card_hover,
    )

    # Wrap in Draggable for manual sorting
    return ft.Draggable(
        group="sort",
        data=str(image_path),  # Pass the path as data
        content=card,
        content_feedback=ft.Container(
            content=ft.Icon(ft.Icons.IMAGE, color=ft.Colors.TEAL_300, size=30),
            padding=10,
            bgcolor=ft.Colors.with_opacity(0.5, ft.Colors.BLUE_GREY_800),
            border_radius=8,
        ),
    )


class MainArea:
    def __init__(
        self,
        on_search: Callable[[str], None],
        on_confirm_click: Callable[[int, bool], None],
        on_select_folder: Optional[Callable[[], None]] = None,
    ) -> None:
        self._page: Optional[ft.Page] = None
        self._on_search = on_search
        self._on_confirm_click = on_confirm_click
        self._on_select_folder = on_select_folder
        self._search_field = ft.TextField(
            hint_text="画像を検索… 例：夕焼けの海",
            hint_style=ft.TextStyle(color=ft.Colors.BLUE_GREY_500),
            border_color=ft.Colors.TEAL_700,
            focused_border_color=ft.Colors.TEAL_300,
            bgcolor=ft.Colors.BLUE_GREY_800,
            color=ft.Colors.WHITE, border_radius=10,
            prefix_icon=ft.Icons.SEARCH,
            on_submit=self._handle_search,
            expand=True,
        )
        self._result_label = ft.Text(
            "フォルダを選択してください", size=12, color=ft.Colors.BLUE_GREY_400)
        self._grid = ft.GridView(
            expand=True, max_extent=_THUMB_SIZE + _CELL_SPACING * 2,
            child_aspect_ratio=0.75, spacing=_CELL_SPACING, run_spacing=_CELL_SPACING,
        )
        self._loading_bar = ft.ProgressBar(color=ft.Colors.TEAL_400, visible=False)
        self._loading_text = ft.Text("", size=12, color=ft.Colors.TEAL_200, visible=False)

        # Initial choice UI
        self._choice_ui = ft.Container(
            expand=True,
            content=ft.Column(
                [
                    ft.Icon(ft.Icons.FOLDER_OPEN, size=100, color=ft.Colors.BLUE_GREY_700),
                    ft.Text("画像フォルダを選択して開始", size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.BLUE_GREY_400),
                    ft.ElevatedButton(
                        "フォルダを選択...",
                        icon=ft.Icons.FILE_OPEN,
                        style=ft.ButtonStyle(
                            bgcolor=ft.Colors.TEAL_700,
                            color=ft.Colors.WHITE,
                            padding=20,
                        ),
                        on_click=lambda _: self._on_select_folder() if self._on_select_folder else None,
                    ),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=20,
            ),
            visible=True,
        )

        self._grid_container = ft.Column(
            [
                ft.Row(
                    [
                        self._search_field,
                        ft.IconButton(
                            icon=ft.Icons.SEARCH, icon_color=ft.Colors.TEAL_300,
                            tooltip="検索",
                            on_click=lambda _: self._handle_search(None),
                        ),
                    ],
                    spacing=8,
                ),
                self._result_label,
                ft.Divider(color=ft.Colors.BLUE_GREY_700, height=8),
                self._grid,
            ],
            spacing=6,
            expand=True,
            visible=False,
        )

        self.control = ft.Container(
            expand=True, bgcolor=ft.Colors.BLUE_GREY_900,
            padding=ft.padding.all(16),
            content=ft.Column(
                [
                    self._loading_bar,
                    self._loading_text,
                    self._choice_ui,
                    self._grid_container,
                ],
                spacing=6, expand=True,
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

    def set_loading(self, loading: bool, message: str = "") -> None:
        self._loading_bar.visible = loading
        self._loading_text.visible = loading and bool(message)
        self._loading_text.value = message
        self._safe_update()

    def set_has_folder(self, has_folder: bool) -> None:
        self._choice_ui.visible = not has_folder
        self._grid_container.visible = has_folder
        self._safe_update()

    def display_results(self, results: list[dict]) -> None:
        self._grid.controls.clear()
        for r in results:
            self._grid.controls.append(
                _make_image_card(
                    image_path=Path(r["path"]),
                    image_id=r.get("id", -1),
                    similarity=r.get("similarity"),
                    proposed_tag=r.get("proposed_tag"),
                    is_confirmed=r.get("is_confirmed", False),
                    is_trash_candidate=r.get("is_trash_candidate", False),
                    on_confirm_click=self._on_confirm_click,
                )
            )
        count = len(results)
        self._result_label.value = (
            f"{count}枚の画像" if count else "画像がありません"
        )
        self._safe_update()

    def display_all(self, rows: list[dict]) -> None:
        self.display_results(rows)

    def _handle_search(self, _: object) -> None:
        query = (self._search_field.value or "").strip()
        if query:
            self._on_search(query)
