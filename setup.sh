#!/bin/bash
set -eu
cd "$(dirname "$0")"
umask 077
if [ ! -x .venv/bin/python ]; then
    if [ -x ../venv/bin/python ]; then
        ln -s ../venv .venv
    else
        python_bin="${PYTHON:-python3}"
        if [ -z "${PYTHON:-}" ] && [ -x /opt/alt/python312/bin/python3.12 ]; then
            python_bin=/opt/alt/python312/bin/python3.12
        fi
        "$python_bin" -c 'import sys; sys.exit(0 if sys.version_info >= (3,9) else "Please update Python")'
        "$python_bin" -m venv .venv
    fi
fi
.venv/bin/python -m pip install -r requirements.txt
exec .venv/bin/python app.py setup
