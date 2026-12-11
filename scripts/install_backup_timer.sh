#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_USER="$(id -un)"
if [[ -x "$ROOT/.venv/bin/flask" ]]; then FLASK_BIN="$ROOT/.venv/bin/flask"
elif [[ -x "$ROOT/venv/bin/flask" ]]; then FLASK_BIN="$ROOT/venv/bin/flask"
else FLASK_BIN="$(command -v flask || true)"; fi
if [[ -z "$FLASK_BIN" ]]; then echo "Could not find Flask. Activate your CVForge virtual environment and retry." >&2; exit 1; fi
SERVICE="/etc/systemd/system/cvforge-db-backup.service"
TIMER="/etc/systemd/system/cvforge-db-backup.timer"
sudo tee "$SERVICE" >/dev/null <<EOF
[Unit]
Description=CVForge database backup
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
User=$APP_USER
WorkingDirectory=$ROOT
Environment=DATABASE_BACKUP_DIR=$ROOT/../cvforge-backups
ExecStart=$FLASK_BIN --app run.py db-backup
ExecStartPost=$FLASK_BIN --app run.py db-backup-prune --keep-days 30
EOF
sudo tee "$TIMER" >/dev/null <<'EOF'
[Unit]
Description=Run CVForge database backup every six hours

[Timer]
OnBootSec=10min
OnUnitActiveSec=6h
Persistent=true

[Install]
WantedBy=timers.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now cvforge-db-backup.timer
sudo systemctl start cvforge-db-backup.service
sudo systemctl --no-pager status cvforge-db-backup.timer
