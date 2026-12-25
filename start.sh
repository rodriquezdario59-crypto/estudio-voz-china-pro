#!/usr/bin/env bash
set -e

echo "=== Preparando Estudio de Voz China Pro ==="

if ! command -v ffmpeg &> /dev/null; then
    echo "Instalando FFmpeg..."
    sudo apt-get update && sudo apt-get install -y ffmpeg
fi

pip install --quiet -r requirements.txt

mkdir -p salidas subidas modelos

echo "Iniciando servidor en el puerto 8000..."
uvicorn backend.app:app --host 0.0.0.0 --port 8000
