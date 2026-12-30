#!/bin/sh
# Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
# MCP Maps · instalador para Linux y macOS (lo lanza KASAII; también se puede ejecutar a mano).
#   ./install.sh --home <carpeta> --no-service -y
# No usa sudo, no pregunta nada, no usa apt ni brew. Solo necesita python3 (>= 3.9).
# El resto (osmium, un Python con venv si falta) se descarga en la propia carpeta de instalación.
cd "$(dirname "$0")" || exit 1
PY=""
[ -n "$KASAII_PYTHON" ] && [ -x "$KASAII_PYTHON" ] && PY="$KASAII_PYTHON"
for c in python3 python; do
  [ -n "$PY" ] && break
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  case "${KASAII_LANG:-en}" in
    es*) echo "ERROR: falta Python 3.9 o superior (instala python3 y vuelve a intentarlo)." ;;
    fr*) echo "ERREUR : Python 3.9 ou supérieur est requis (installez python3 puis réessayez)." ;;
    it*) echo "ERRORE: serve Python 3.9 o superiore (installa python3 e riprova)." ;;
    de*) echo "FEHLER: Python 3.9 oder neuer wird benötigt (installieren Sie python3 und versuchen Sie es erneut)." ;;
    *)   echo "ERROR: Python 3.9 or newer is required (install python3 and try again)." ;;
  esac
  exit 1
fi
exec "$PY" -X utf8 install.py "$@"
