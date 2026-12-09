#!/usr/bin/env bash
# Instala lo necesario en macOS o Linux. Uso: ./instalar.sh
set -euo pipefail
cd "$(dirname "$0")"
# el python3 de las Command Line Tools de macOS es 3.9: no sirve
if ! command -v python3 >/dev/null || ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "Falta Python 3.10 o superior. Instalalo desde https://www.python.org/downloads/ y vuelve a correr este script."
  exit 1
fi
python3 -m venv .venv
if ! .venv/bin/pip install --upgrade -r requirements.txt; then
  echo "Fallo la instalacion de las librerias. Revisa la conexion y vuelve a correr este script."
  exit 1
fi
if [ ! -d "/Applications/Google Chrome.app" ] && ! command -v google-chrome >/dev/null; then
  echo "Falta Google Chrome: instalalo desde https://www.google.com/chrome/ antes de usar bb-todo."
  exit 1
fi
echo; echo "Listo. Ahora corre: ./bb-todo.sh"
