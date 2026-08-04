"""
soma/filesystem.py — Tracking del estado del filesystem.

Responsabilidad: fotografiar el estado del workspace (archivos,
carpetas, hashes) y calcular diffs entre dos estados.
"""

import os
import hashlib
from typing import Dict, List

from soma import config


def hash_file(path: str) -> str:
    """Calcular hash MD5 de un archivo."""
    try:
        return hashlib.md5(open(path, 'rb').read()).hexdigest()
    except Exception:
        return ""


def get_state() -> Dict:
    """
    Estado actual del filesystem (archivos Y carpetas).
    Cada entrada es un dict con 'type' ('file'|'dir') y metadatos.
    """
    state = {}
    try:
        for root, dirs, files in os.walk(config.WORKSPACE):
            # Excluir el directorio interno de backups de undo.py — no queremos trackearlo.
            dirs[:] = [d for d in dirs if d != ".soma_backups"]

            for d in dirs:
                path = os.path.join(root, d)
                state[path] = {"type": "dir"}
            for file in files:
                path = os.path.join(root, file)
                try:
                    state[path] = {
                        "type": "file",
                        "size": os.path.getsize(path),
                        "mtime": os.path.getmtime(path),
                        "hash": hash_file(path)
                    }
                except Exception:
                    pass
    except Exception:
        pass
    return state


def diff_created(before: Dict, after: Dict) -> List[str]:
    """Paths que existen en after pero no en before."""
    return [f for f in after if f not in before]


def diff_modified(before: Dict, after: Dict) -> List[str]:
    """Archivos cuyo hash cambió (carpetas no aplican)."""
    return [
        f for f in after
        if f in before
        and after[f].get("type") == "file"
        and after[f].get("hash") != before[f].get("hash")
    ]


def diff_deleted(before: Dict, after: Dict) -> List[str]:
    """Paths que existían en before pero no en after."""
    return [f for f in before if f not in after]