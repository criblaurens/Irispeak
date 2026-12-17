#!/usr/bin/env bash
cd "$(dirname "$0")"
exec .venv/bin/python voice/app.py "$@"
