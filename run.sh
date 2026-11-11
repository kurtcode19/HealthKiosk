#!/bin/bash
# Always run from the venv, never system python.
cd "$(dirname "$0")"
exec ./venv/bin/python main.py "$@"
