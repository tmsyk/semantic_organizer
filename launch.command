#!/bin/bash
cd "$(dirname "$0")"
echo "=== Semantic Organizer を起動しています ==="
source .venv/bin/activate
python3 main.py
