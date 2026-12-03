#!/usr/bin/env bash
# Deploy di cookcodechange sul server.
#
# Eseguito dall'utente `miko`, lanciato da GitHub Actions via SSH
# (chiave dedicata, limitata in authorized_keys a questo solo script).
# Si può anche lanciare a mano:  sudo -u miko bash deploy/deploy.sh
set -euo pipefail

# Il `git merge` qui sotto può riscrivere questo stesso file mentre gira:
# per sicurezza lo script viene eseguito da una copia temporanea.
if [ -z "${DEPLOY_FROM_COPY:-}" ]; then
  tmp="$(mktemp)"
  cp "$0" "$tmp"
  DEPLOY_FROM_COPY=1 exec bash "$tmp" "$@"
fi
trap 'rm -f "$0"' EXIT

APP_DIR=/var/www/cookcodechange/cook-code-change-blog
DJANGO_DIR="$APP_DIR/cookcodechange"
VENV=/var/www/cookcodechange/venv
BACKUP_DIR=/var/www/cookcodechange/backups
BRANCH=main

log() { echo "[deploy $(date '+%F %T')] $*"; }

cd "$APP_DIR"

log "Aggiornamento del codice da origin/$BRANCH"
git fetch --quiet origin "$BRANCH"
# --ff-only: se sul server ci sono modifiche locali il deploy si ferma
# invece di sovrascriverle.
git merge --ff-only "origin/$BRANCH"
log "Versione: $(git log -1 --oneline)"

log "Backup del database prima delle migrazioni"
mkdir -p "$BACKUP_DIR"
"$VENV/bin/python" - "$DJANGO_DIR/db.sqlite3" "$BACKUP_DIR/db-$(date +%F-%H%M%S).sqlite3" <<'PY'
import sqlite3, sys
src, dst = sys.argv[1], sys.argv[2]
s = sqlite3.connect(src); d = sqlite3.connect(dst); s.backup(d); d.close(); s.close()
PY
# tiene solo gli ultimi 10 backup
ls -1t "$BACKUP_DIR"/db-*.sqlite3 | tail -n +11 | xargs -r rm --

log "Dipendenze Python"
"$VENV/bin/pip" install --quiet --disable-pip-version-check -r requirements.txt

cd "$DJANGO_DIR"
log "Controlli, migrazioni e file statici"
"$VENV/bin/python" manage.py check
"$VENV/bin/python" manage.py migrate --noinput
"$VENV/bin/python" manage.py collectstatic --noinput --verbosity 0

log "Riavvio di gunicorn"
sudo /usr/bin/systemctl restart gunicorn
sleep 2
systemctl is-active --quiet gunicorn

# Server MCP per Claude: solo se il servizio è installato e attivo
if systemctl is-enabled --quiet cookcodechange-mcp 2>/dev/null; then
  log "Riavvio del server MCP"
  sudo /usr/bin/systemctl restart cookcodechange-mcp
  sleep 2
  systemctl is-active --quiet cookcodechange-mcp
fi
log "Deploy completato"
