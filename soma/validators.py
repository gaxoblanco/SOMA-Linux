"""
soma/validators.py — Validadores de archivos (JSON, CSV).
"""

import os
import json
import csv
from typing import Tuple

from soma import config


def validate_json(file_path: str) -> Tuple[bool, str]:
    """Valida que un archivo sea JSON válido."""
    try:
        filepath = file_path if file_path.startswith("/") else os.path.join(config.WORKSPACE, file_path)
        with open(filepath) as f:
            json.load(f)
        return True, "✅ JSON válido"
    except FileNotFoundError:
        return False, f"❌ Archivo no encontrado: {file_path}"
    except json.JSONDecodeError as e:
        return False, f"❌ JSON inválido: {e}"
    except Exception as e:
        return False, f"❌ Error: {e}"


def validate_csv(file_path: str) -> Tuple[bool, str]:
    """Valida que un archivo sea CSV válido."""
    try:
        filepath = file_path if file_path.startswith("/") else os.path.join(config.WORKSPACE, file_path)
        with open(filepath) as f:
            csv.Sniffer().sniff(f.read(1024))
        return True, "✅ CSV válido"
    except FileNotFoundError:
        return False, f"❌ Archivo no encontrado: {file_path}"
    except Exception as e:
        return False, f"❌ CSV inválido: {e}"
