#!/usr/bin/env python3
"""
POST RUN - Se ejecuta automáticamente al terminar cada training
"""

import os
import shutil
from pathlib import Path

# Directorios
SRC_BASELINE = "/tmp/soma_baseline.json"
SRC_EXPERIMENTS = "/tmp/experiments_results.json"
SRC_TICKS = "/app/ticks.jsonl"

DST_DATA = Path("/app/data")

def copy_if_exists(src, dst_dir):
    """Copiar archivo si existe"""
    if os.path.exists(src):
        try:
            filename = os.path.basename(src)
            dst = dst_dir / filename
            shutil.copy(src, dst)
            print(f"✅ {filename} copiado a {dst_dir}")
            return True
        except Exception as e:
            print(f"⚠️  Error copiando {src}: {e}")
            return False
    return False

# Crear destino
DST_DATA.mkdir(exist_ok=True)

# Copiar archivos
print("📋 Copiando datos...")
copy_if_exists(SRC_BASELINE, DST_DATA)
copy_if_exists(SRC_EXPERIMENTS, DST_DATA)
copy_if_exists(SRC_TICKS, DST_DATA)

print("\n📊 Análisis:")
os.system("python /app/tools/analyze_logs.py")

print("\n✅ Post-run completado")