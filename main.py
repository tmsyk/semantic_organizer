#!/usr/bin/env python3
"""
main.py – Entry point for Semantic Organizer (Flet 0.81 compatible).

Usage:
    python3 main.py
"""

from __future__ import annotations

import logging
import sys

import flet as ft

from ui.app import SemanticOrganizerApp

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


def main() -> None:
    app = SemanticOrganizerApp()
    # port > 0 forces TCP transport (avoids Unix socket permission errors on macOS)
    ft.run(app.main, view=ft.AppView.FLET_APP, port=8550)


if __name__ == "__main__":
    main()
