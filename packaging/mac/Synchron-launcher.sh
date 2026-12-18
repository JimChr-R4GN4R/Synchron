#!/bin/bash
# Synchron launcher: everything it needs is inside this app bundle.
R="$(cd "$(dirname "$0")/../Resources" && pwd)"
export PATH="$R/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PYTHONNOUSERSITE=1
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH PYTHONHOME
LOG="$HOME/Library/Logs/Synchron-launcher.log"
mkdir -p "$HOME/Library/Logs"
cd "$R/app" || exit 1
exec "$R/python/bin/python3.14" -s -E launch.py 2>>"$LOG"
