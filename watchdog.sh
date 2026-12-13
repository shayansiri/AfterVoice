#!/bin/bash
set -eu
cd "$(dirname "$0")"
umask 077
[ -f private/settings.json ] || exit 1
flock -n private/lock true || exit 0
exec /bin/bash run.sh >> private/bot.log 2>&1
