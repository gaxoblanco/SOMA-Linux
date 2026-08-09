"""
soma/memory/sleep.py — Capa 3: mantenimiento periódico de la memoria.

Corre ~1 vez por día sobre lo que las Capas 1-2 (buffer.py,
consolidate.py) ya consolidaron, más el almacén de contenido
(content.py). Analogía: si esas capas son la experiencia acumulada
despierto, esta es el sueño — reorganiza, no acumula.

Cuatro tareas, no las cuatro con la misma dificultad — ver DESIGN.md,
sección "Capa 3". Tres siguen en stub (requieren decisión explícita
sobre LLM decidiendo sobre memoria, o un prerequisito en store.py que
todavía no existe). La cuarta (garbage collection de contenido) es
determinista y ya está implementada.

REGLA COMÚN A TODO LO QUE SE IMPLEMENTE ACÁ: esta capa solo PROPONE
cambios (los deja marcados), nunca fusiona ni borra sola — EXCEPTO
la tarea de GC, que sí borra, porque no es una fusión irreversible de
información: el contenido ya pasó su ventana de gracia explícita
(RECOVERY_GRACE_SECONDS/COMMANDS), que es la red de seguridad. Borrar
después de esa ventana es la función de la tarea, no un accidente.
"""

import os
import json
import logging
from datetime import datetime
from typing import Dict, List, Optional

from soma.memory import content, store

logger = logging.getLogger(__name__)


def find_redundant_skills() -> List[Dict]:
    """
    TODO (no implementado): Jaccard sobre tokens de description +
    source_command entre pares de skills en store.load_skill_index()
    (mismo mecanismo que recall.py). Determinista, sin LLM.

    Returns:
        Lista de pares candidatos a fusión, cada uno como
        {"skill_a": ..., "skill_b": ..., "similarity": 0.0-1.0}
        SIN aplicar ninguna fusión — solo detección.
    """
    raise NotImplementedError(
        "Capa 3 — tarea 1 (skills redundantes) todavía no implementada. "
        "Ver DESIGN.md, sección Capa 3."
    )


def find_fact_contradictions() -> List[Dict]:
    """
    TODO (no implementado): requiere que store.save_fact empiece a
    guardar un historial mínimo de cambios por clave (hoy sobreescribe
    sin rastro — cambio de prerequisito antes de poder implementar
    esto). Distingue "cambió una vez, quedó estable" (actualización
    normal) de "cambia todo el tiempo" (dato ruidoso).

    Returns:
        Lista de facts marcados como posiblemente contradictorios,
        SIN resolver la contradicción — solo detección.
    """
    raise NotImplementedError(
        "Capa 3 — tarea 2 (contradicciones en facts) todavía no "
        "implementada, y requiere extender store.save_fact primero. "
        "Ver DESIGN.md, sección Capa 3."
    )


def summarize_old_episodes() -> List[Dict]:
    """
    TODO (fuera de alcance hasta decisión explícita): resumir episodios
    viejos redundantes es un juicio semántico, no una regla de conteo —
    requiere un LLM decidiendo sobre su propia memoria. Ver DESIGN.md
    para las dos opciones (A: stub que solo marca candidatos por
    similitud de tokens, sin resumir con LLM; B: LLM ya, acotado y
    auditable, con el resumen guardado junto al original).

    No implementar sin haber cerrado esa decisión explícitamente.
    """
    raise NotImplementedError(
        "Capa 3 — tarea 3 (resumen de episodios) requiere decisión "
        "explícita sobre si se cruza la frontera a un LLM decidiendo "
        "sobre memoria. Ver DESIGN.md, sección Capa 3."
    )


# ==================== TAREA 4: GC DE CONTENIDO (determinista, implementada) ====================

def gc_content(grace_seconds: int = None, grace_commands: int = None) -> Dict:
    """
    Recorre el manifiesto de content.py y borra los blobs que ya no
    tienen ninguna referencia viva — ni un path activo, ni un path
    borrado todavía dentro de su ventana de gracia.

    Un mismo hash puede tener varias referencias (dedup): si CUALQUIERA
    de ellas sigue viva o en gracia, el blob se conserva. Solo se borra
    cuando TODAS sus referencias conocidas expiraron.

    Args:
        grace_seconds: override de content.RECOVERY_GRACE_SECONDS (testing)
        grace_commands: override de content.RECOVERY_GRACE_COMMANDS (testing)

    Returns:
        {"blobs_eliminados": int, "blobs_preservados_por_gracia": int,
         "paths_revisados": int}
    """
    grace_seconds = content.RECOVERY_GRACE_SECONDS if grace_seconds is None else grace_seconds
    grace_commands = content.RECOVERY_GRACE_COMMANDS if grace_commands is None else grace_commands

    now = datetime.now()
    current_seq = content._current_seq()

    # Prioridad de estados por hash: live > grace > expired. Un hash
    # con AL MENOS una referencia live o en gracia se conserva entero.
    priority = {"expired": 0, "grace": 1, "live": 2}
    hash_status: Dict[str, str] = {}

    tracked_paths = content.list_tracked_paths()

    for path in tracked_paths:
        history = content.get_history(path)
        if not history:
            continue

        last = history[-1]
        h = last["hash"]

        if last["event"] != "deleted":
            status = "live"
        else:
            elapsed_seconds = (now - datetime.fromisoformat(last["timestamp"])).total_seconds()
            elapsed_commands = current_seq - last.get("seq", current_seq)
            expired = elapsed_seconds >= grace_seconds or elapsed_commands >= grace_commands
            status = "expired" if expired else "grace"

        if h not in hash_status or priority[status] > priority[hash_status[h]]:
            hash_status[h] = status

    to_delete = [h for h, s in hash_status.items() if s == "expired"]
    preserved_by_grace = sum(1 for s in hash_status.values() if s == "grace")

    deleted_count = 0
    for h in to_delete:
        blob_path = content._blob_path(h)
        if os.path.isfile(blob_path):
            os.remove(blob_path)
            deleted_count += 1
            logger.info(f"🗑️ GC: blob {h[:12]}… eliminado (ventana de gracia expirada)")

    logger.info(
        f"🌙 GC de contenido: {deleted_count} blobs eliminados, "
        f"{preserved_by_grace} preservados por gracia, "
        f"{len(tracked_paths)} paths revisados"
    )

    return {
        "blobs_eliminados": deleted_count,
        "blobs_preservados_por_gracia": preserved_by_grace,
        "paths_revisados": len(tracked_paths),
    }


# ==================== TAREA 5: INTEGRIDAD MEMORIA vs. FILESYSTEM (determinista, implementada) ====================

def check_integridad_archivos() -> Dict:
    """
    Barrido completo: compara lo que content.py cree sobre cada path
    trackeado contra el estado real del filesystem, y guarda/resuelve
    reportes de inconsistencia (ver soma/memory/reportes.py).

    Wrapper delgado — la lógica real vive en reportes.check_all_tracked(),
    compartida con el chequeo en vivo de agent.py (mismo chequeo,
    distinta frecuencia de uso, ver DESIGN.md).
    """
    from soma.memory import reportes
    return reportes.check_all_tracked()


# ==================== PUNTO DE ENTRADA ====================

def run_maintenance() -> Dict:
    """
    Punto de entrada que un scheduler (cron, o un chequeo de
    'pasó >1 día desde el último run' al arrancar la app) llamaría
    una vez por día. Corre lo que ya está implementado (GC + chequeo
    de integridad) y deja constancia de lo que todavía falta, en vez
    de fallar entero por las tareas en stub.
    """
    results: Dict = {
        "content_gc": gc_content(),
        "integridad_archivos": check_integridad_archivos(),
    }

    for name, fn in [
        ("skills_redundantes", find_redundant_skills),
        ("facts_contradictorios", find_fact_contradictions),
        ("episodios_resumen", summarize_old_episodes),
    ]:
        try:
            results[name] = fn()
        except NotImplementedError as e:
            results[name] = f"pendiente: {e}"

    _marcar_mantenimiento_corrido()
    return results


# ==================== MARCADOR DE ÚLTIMO MANTENIMIENTO ====================
# Usado por soma/services/incidentes.py (Escenario 2 — "incidentes
# desde el último mantenimiento") para saber desde qué timestamp
# filtrar, sin que ese subsistema tenga que conocer nada de CÓMO se
# corre el mantenimiento acá — solo lee este marcador.

ULTIMO_MANTENIMIENTO_PATH = os.path.join(store.MEMORY_ROOT, "ultimo_mantenimiento.json")


def _marcar_mantenimiento_corrido() -> None:
    os.makedirs(os.path.dirname(ULTIMO_MANTENIMIENTO_PATH), exist_ok=True)
    with open(ULTIMO_MANTENIMIENTO_PATH, "w", encoding="utf-8") as f:
        json.dump({"timestamp": datetime.now().isoformat()}, f)


def ultimo_mantenimiento() -> Optional[str]:
    """
    Timestamp ISO de la última vez que corrió run_maintenance(), o
    None si todavía no corrió nunca (en ese caso, quien consulte esto
    debería tratarlo como "desde siempre", no como "nunca hay nada").
    """
    if not os.path.isfile(ULTIMO_MANTENIMIENTO_PATH):
        return None
    with open(ULTIMO_MANTENIMIENTO_PATH, "r", encoding="utf-8") as f:
        return json.load(f).get("timestamp")