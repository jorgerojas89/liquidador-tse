#!/bin/bash
# Abre el Liquidador TSE con una BASE DE PRUEBA, en el puerto 8502.
# No toca almacen/liquidador.db ni el servidor. Para cerrar: Ctrl+C en esta ventana.
cd "$(dirname "$0")" || exit 1
export LIQUIDADOR_BD="$PWD/almacen/prueba/liquidador-prueba.db" LIQUIDADOR_PRUEBA=1 PYTHONDONTWRITEBYTECODE=1
ENTORNO="$HOME/.liquidador-tse-vista-previa"          # fuera de OneDrive
PY=""
for p in "$ENTORNO/bin/python" .venv/bin/python venv/bin/python python3.12 python3.13 python3; do
  if "$p" -c "import streamlit, openpyxl, reportlab, striprtf" 2>/dev/null; then PY="$p"; break; fi
done
if [ -z "$PY" ]; then
  echo "Primera vez: preparando el entorno (unos minutos)…"
  BASE=""
  for p in python3.12 python3.13 python3.11 python3; do
    if "$p" -c "import sys; sys.exit(sys.version_info < (3, 11))" 2>/dev/null; then BASE="$p"; break; fi
  done
  if [ -z "$BASE" ]; then echo "Falta Python 3.12. Instálelo desde python.org y vuelva a abrir este archivo."; read -r -p "Enter para cerrar"; exit 1; fi
  "$BASE" -m venv "$ENTORNO" && "$ENTORNO/bin/python" -m pip install -q -r requirements.txt || { echo "No se pudo instalar."; read -r -p "Enter para cerrar"; exit 1; }
  PY="$ENTORNO/bin/python"
fi
"$PY" -m streamlit run app.py --server.port 8502 --server.runOnSave false
