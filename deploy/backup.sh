#!/usr/bin/env bash
# Nightly backup, run by elo-backup.timer as the elo user. Takes a consistent
# copy of the database (safe while the server is running), keeps 14 days of
# them here, and copies them and the photos to BACKUP_REMOTE if it's set.
set -euo pipefail

data=/var/lib/elo
out=$data/backups
stamp=$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$out"

if [ ! -f "$data/elo.db" ]; then
	echo "No database yet, nothing to back up"
	exit 0
fi

python3 - "$data/elo.db" "$out/elo-$stamp.db" <<'PY'
import sqlite3, sys
source, target = sqlite3.connect(sys.argv[1]), sqlite3.connect(sys.argv[2])
source.backup(target)
target.close()
PY
gzip "$out/elo-$stamp.db"
find "$out" -name 'elo-*.db.gz' -mtime +14 -delete

if [ -n "${BACKUP_REMOTE:-}" ]; then
	rclone copy "$out" "$BACKUP_REMOTE/db"
	# sync, not copy: photos deleted on the site are deleted from the backup too.
	rclone sync "$data/photos" "$BACKUP_REMOTE/photos"
fi
echo "Backed up elo-$stamp.db.gz"
