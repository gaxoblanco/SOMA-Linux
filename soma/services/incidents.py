"""
soma/services/incidents.py — Log de incidentes compartido por todas
las subclases de RecursoCreciente (RamHog, DiscoHog, las que vengan).

Append-only, JSONL (un JSON por línea) — mismo espíritu que
soma/memory/buffer.py: escribir es barato y nunca se pisa nada.

No interpreta ni calcula patrones — ver DESIGN.md, "Log de incidentes:
el dato crudo, sin interpretar". Si en algún momento se le pide al
agente que infiera una frecuencia o un promedio, tiene que hacerlo él
mismo a partir de esta lista.
"""

import os
import json
import logging
from typing import Dict, List, Optional

from soma.services import config

logger = logging.getLogger(__name__)


def _ensure_data_dir() -> None:
    os.makedirs(config.SERVICES_DATA_DIR, exist_ok=True)


def registrar(incidente: Dict) -> None:
    """
    Agrega un incidente al log. No valida el esquema — cada subclase
    de RecursoCreciente decide qué campos manda (ver DESIGN.md, el
    dict que arma _log_incidente).
    """
    _ensure_data_dir()
    with open(config.INCIDENTES_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(incidente, ensure_ascii=False) + "\n")
    logger.info(
        f"📋 Incidente registrado: {incidente.get('tipo', '?')} "
        f"(resuelto_a_tiempo={incidente.get('resuelto_a_tiempo')})"
    )


def listar_incidentes(tipo: Optional[str] = None, desde_timestamp: Optional[str] = None) -> List[Dict]:
    """
    Todos los incidentes registrados, en orden — filtrados opcionalmente
    por tipo ("RamHog"/"DiscoHog") y/o por timestamp ISO (>=).

    Devuelve la lista completa (no solo un conteo) — para que quien
    consulte esto (agente o Escenario 2) tenga los datos crudos para
    razonar, no un número ya resumido.
    """
    if not os.path.isfile(config.INCIDENTES_PATH):
        return []

    incidentes = []
    with open(config.INCIDENTES_PATH, "r", encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if not linea:
                continue
            incidentes.append(json.loads(linea))

    if tipo:
        incidentes = [i for i in incidentes if i.get("tipo") == tipo]
    if desde_timestamp:
        incidentes = [i for i in incidentes if i.get("timestamp", "") >= desde_timestamp]

    return incidentes


def leer_ultimo_incidente(tipo: Optional[str] = None) -> Optional[Dict]:
    """
    El incidente más reciente (opcionalmente filtrado por tipo), o
    None si no hay ninguno todavía. Usado por verifier.py para
    check_recurso_resuelto_a_tiempo().
    """
    incidentes = listar_incidentes(tipo=tipo)
    return incidentes[-1] if incidentes else None


def incidentes_desde_mantenimiento(tipo: Optional[str] = None) -> List[Dict]:
    """
    Escenario 2 — filtra el log de incidentes por timestamp >= el
    último soma.memory.sleep.run_maintenance(). No es un store nuevo:
    reusa listar_incidentes() y un marcador que sleep.py ya escribe
    por su cuenta (ver DESIGN.md, "Incidentes desde el último
    mantenimiento").

    Si el mantenimiento nunca corrió, se trata como "desde siempre" —
    devuelve todos los incidentes, no ninguno (un mantenimiento que
    nunca corrió no debería vaciar la cuenta de incidentes).

    Devuelve la lista completa, no solo el conteo — para que si se le
    pide al agente que infiera un patrón (frecuencia, velocidad
    promedio), tenga los datos crudos a mano.
    """
    try:
        from soma.memory.sleep import ultimo_mantenimiento
        desde = ultimo_mantenimiento()
    except Exception:
        # soma.memory no disponible en este entorno — mismo criterio
        # que "nunca corrió": no vaciar la cuenta por eso.
        desde = None

    return listar_incidentes(tipo=tipo, desde_timestamp=desde)