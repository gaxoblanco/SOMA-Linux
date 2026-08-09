"""
soma/memory/reportes.py — Inconsistencias entre memoria y filesystem real.

Responsabilidad única: comparar lo que content.py CREE que tiene un
path (su hash actual) contra el estado real del disco, y guardar/
resolver reportes de inconsistencia cuando no coinciden.

No decide qué hacer con la inconsistencia — eso lo decide el usuario
(o quien llame a check_path()). No corrige nada solo, ver DESIGN.md,
sección "Reportes de inconsistencia".
"""

import os
import json
import hashlib
import logging
from datetime import datetime
from typing import Dict, Optional

from soma.memory import store

logger = logging.getLogger(__name__)


# ==================== CONFIGURACIÓN ====================

REPORTS_DIR = os.path.join(store.MEMORY_ROOT, "reportes")
REPORTS_INDEX_PATH = os.path.join(REPORTS_DIR, "index.json")

TIPOS = ("borrado_externo", "aparecio_externo", "contenido_diferente")


def _ensure_reports_dir() -> None:
    os.makedirs(REPORTS_DIR, exist_ok=True)


# ==================== ÍNDICE (bajo nivel) ====================

def _load_index() -> Dict[str, Dict]:
    if not os.path.isfile(REPORTS_INDEX_PATH):
        return {}
    with open(REPORTS_INDEX_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_index(index: Dict[str, Dict]) -> None:
    _ensure_reports_dir()
    with open(REPORTS_INDEX_PATH, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)


def save_reporte(path: str, tipo: str, detalle: str) -> None:
    """Guarda o actualiza el reporte de inconsistencia de un path."""
    assert tipo in TIPOS, f"tipo desconocido: {tipo!r}"
    index = _load_index()
    index[path] = {
        "tipo": tipo,
        "detectado_en": datetime.now().isoformat(),
        "detalle": detalle,
    }
    _save_index(index)
    logger.info(f"⚠️ Reporte de inconsistencia guardado: {path} ({tipo})")


def resolve_reporte(path: str) -> None:
    """
    Borra el reporte de un path — se llama cuando check_path() lo
    re-chequea y ya está consistente. Silencioso si no había reporte
    (no es un error, es el caso común).
    """
    index = _load_index()
    if path in index:
        del index[path]
        _save_index(index)
        logger.info(f"✅ Reporte resuelto (ya no hay inconsistencia): {path}")


def get_reporte(path: str) -> Optional[Dict]:
    """El reporte activo de un path, o None si está consistente."""
    return _load_index().get(path)


def load_reportes() -> Dict[str, Dict]:
    """Todos los reportes activos, indexados por path."""
    return _load_index()


# ==================== CHEQUEO — pieza compartida ====================

def check_path(path: str) -> Optional[Dict]:
    """
    Chequea UN path puntual: lo que content.py cree (su hash actual)
    contra el estado real del disco. Guarda/actualiza el reporte si
    hay inconsistencia; si está consistente y había un reporte viejo,
    lo resuelve (autoresolución).

    Es la pieza que reusan tanto sleep.py (barrido completo, diario)
    como agent.py (chequeo en vivo, solo para los paths relevantes al
    turno actual) — mismo chequeo, distinta frecuencia de uso.

    Args:
        path: path absoluto de un archivo trackeado por content.py

    Returns:
        El reporte si se encontró/actualizó una inconsistencia, o
        None si está todo consistente (y cualquier reporte viejo ya
        se resolvió).
    """
    from soma.memory import content  # import diferido: evita ciclo (content no importa reportes)

    current_hash = content.get_current_hash(path)
    existe_en_disco = os.path.isfile(path)

    if current_hash is None:
        # La memoria cree que este path está borrado.
        if existe_en_disco:
            save_reporte(
                path, "aparecio_externo",
                "La memoria registra este archivo como borrado, pero existe en disco.",
            )
            return get_reporte(path)
        resolve_reporte(path)
        return None

    if not existe_en_disco:
        save_reporte(
            path, "borrado_externo",
            "La memoria registra este archivo como vivo, pero no existe en disco.",
        )
        return get_reporte(path)

    try:
        with open(path, "rb") as f:
            real_hash = hashlib.sha256(f.read()).hexdigest()
    except Exception as e:
        # No se pudo leer (permisos, etc.) — no reportamos nada para
        # evitar falsos positivos por un problema de acceso, no de
        # consistencia real.
        logger.warning(f"No se pudo leer {path} para chequear integridad: {e}")
        return None

    if real_hash != current_hash:
        save_reporte(
            path, "contenido_diferente",
            "El contenido real no coincide con el último registrado por la memoria "
            "(se editó por fuera del agente).",
        )
        return get_reporte(path)

    resolve_reporte(path)
    return None


def check_all_tracked() -> Dict:
    """
    Barrido completo — chequea TODOS los paths que content.py trackea.
    Usado por sleep.py (Capa 3, corrida periódica). Cubre lo que nadie
    tocó ni mencionó recientemente (el chequeo en vivo de agent.py
    solo mira lo relevante a cada turno puntual).

    Returns:
        {"inconsistencias_encontradas": int, "reportes_resueltos": int,
         "paths_revisados": int}
    """
    from soma.memory import content

    tracked = content.list_tracked_paths()
    encontradas = 0
    resueltas = 0

    for path in tracked:
        habia_reporte_antes = get_reporte(path) is not None
        resultado = check_path(path)
        if resultado:
            encontradas += 1
        elif habia_reporte_antes:
            resueltas += 1

    logger.info(
        f"🌙 Chequeo de integridad: {encontradas} inconsistencias, "
        f"{resueltas} resueltas, {len(tracked)} paths revisados"
    )

    return {
        "inconsistencias_encontradas": encontradas,
        "reportes_resueltos": resueltas,
        "paths_revisados": len(tracked),
    }