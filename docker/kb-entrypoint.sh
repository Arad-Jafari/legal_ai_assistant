#!/bin/sh
# Root-only knowledge-base restore, then drop to the application user.
set -eu
python /app/scripts/initialize_knowledge_base.py
if [ "$(id -u)" = "0" ]; then
  chown -R 10001:10001 /app/storage/chroma
  cd /app/backend
  exec runuser -u taxyar -- python entrypoint.py "$@"
fi
cd /app/backend
exec python entrypoint.py "$@"
