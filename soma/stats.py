"""
soma/stats.py — Estadísticas del workspace.
"""

import os
import glob
from typing import Dict

from soma import config


def get_statistics() -> Dict:
    """Calcula estadísticas del workspace (archivos, tamaño, tipos)."""
    try:
        files = [
            f for f in glob.glob(f"{config.WORKSPACE}/**/*", recursive=True)
            if os.path.isfile(f)
        ]

        total_size = sum(os.path.getsize(f) for f in files)
        total_lines = 0
        for f in files:
            try:
                total_lines += sum(1 for _ in open(f))
            except Exception:
                pass

        largest_file, largest_size = None, 0
        for f in files:
            size = os.path.getsize(f)
            if size > largest_size:
                largest_size = size
                largest_file = f

        file_types = {}
        for f in files:
            ext = os.path.splitext(f)[1] or "sin_extensión"
            file_types[ext] = file_types.get(ext, 0) + 1

        return {
            "total_files": len(files),
            "total_size": f"{total_size / 1024:.1f}KB",
            "total_lines": total_lines,
            "largest_file": largest_file or "N/A",
            "largest_size": f"{largest_size / 1024:.1f}KB" if largest_file else "N/A",
            "file_types": file_types
        }
    except Exception as e:
        return {"error": str(e)}
