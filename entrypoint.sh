#!/bin/bash
set -e

echo "🚀 SOMA Linux Fase 1 - Docker"
echo "========================================"

# Crear directorio workspace si no existe
mkdir -p /app/workspace

# Si no se pasó comando, ejecutar tests
if [ $# -eq 0 ]; then
    echo "📋 Ejecutando tests Fase 1..."
    exec pytest tests/unit/test_sandbox_fase1.py -xvs
else
    # Si se pasó comando, ejecutarlo
    echo "🔧 Ejecutando: $@"
    exec "$@"
fi