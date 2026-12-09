#!/bin/sh
# Linux and macOS: run to start the GUI (T3 Code with the live 3D view of Blender).
cd "$(dirname "$0")/.." || exit 1
python3 gui/t3code.py run "$@"
