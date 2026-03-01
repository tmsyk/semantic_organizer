"""
statusbar.py – ステータスバー (Flet 0.81 対応)
"""
from __future__ import annotations
import flet as ft
from typing import Optional


class StatusBar:
    def __init__(self) -> None:
        self._page: Optional[ft.Page] = None
        self._indexed_label = ft.Text(
            "インデックス: 0枚", size=12,
            color=ft.Colors.GREEN_300, weight=ft.FontWeight.W_500,
        )
        self._trash_label = ft.Text(
            "ゴミ箱候補: 0枚", size=12,
            color=ft.Colors.ORANGE_300, weight=ft.FontWeight.W_500,
        )
        self._status_label = ft.Text(
            "準備完了", size=12, color=ft.Colors.BLUE_GREY_300,
            expand=True, text_align=ft.TextAlign.RIGHT,
        )
        self.control = ft.Container(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.IMAGE_OUTLINED, size=14, color=ft.Colors.GREEN_300),
                    self._indexed_label,
                    ft.VerticalDivider(width=1, color=ft.Colors.BLUE_GREY_700),
                    ft.Icon(ft.Icons.DELETE_OUTLINE, size=14, color=ft.Colors.ORANGE_300),
                    self._trash_label,
                    self._status_label,
                ],
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=ft.Colors.BLUE_GREY_900,
            padding=ft.padding.symmetric(horizontal=16, vertical=6),
            border=ft.border.only(top=ft.BorderSide(1, ft.Colors.BLUE_GREY_700)),
        )

    def bind_page(self, page: ft.Page) -> None:
        self._page = page

    def _safe_update(self) -> None:
        if self._page:
            self._page.update()

    def set_indexed_count(self, n: int) -> None:
        self._indexed_label.value = f"インデックス: {n}枚"
        self._safe_update()

    def set_trash_count(self, n: int) -> None:
        self._trash_label.value = f"ゴミ箱候補: {n}枚"
        self._safe_update()

    def set_status(self, msg: str) -> None:
        self._status_label.value = msg
        self._safe_update()
