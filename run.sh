#!/bin/bash
set -eu
cd "$(dirname "$0")"
umask 077
exec .venv/bin/python -u app.py
