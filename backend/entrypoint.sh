#!/bin/sh
set -e

mkdir -p /data/backend /data/ai
chown -R 1000:1000 /data

exec gosu 1000:1000 "$@"
