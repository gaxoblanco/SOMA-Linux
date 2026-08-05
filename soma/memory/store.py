"""
soma/memory/store.py — Persistencia de la memoria (episodios, skills, facts).

Responsabilidad única: leer y escribir los archivos de memoria en disco.
No busca (eso es recall.py), no decide qué inyectar (eso es inject.py),
no llama al LLM. Son funciones puras sobre el filesystem.

Ver DESIGN.md para el esquema completo y la decisión de arquitectura
(un solo agente, no maestro/usuario) que motiva que las reglas de acá
sean deterministas y no delegadas a un LLM.
"""

import os
import re
import json
import logging
from datetime import datetime
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


# ==================== CONFIGURACIÓN ====================

# Reutiliza el volumen ./data:/app/data que ya existe en docker-compose.yml.
# Separado del workspace (sandbox del usuario) y del código fuente (soma/).
MEMORY_ROOT = os.getenv("MEMORY_DIR", "/app/data/memory")

EPISODES_DIR = os.path.join(MEMORY_ROOT, "episodes")
SKILLS_DIR = os.path.join(MEMORY_ROOT, "skills")
FACTS_DIR = os.path.join(MEMORY_ROOT, "facts")
SKILLS_INDEX_PATH = os.path.join(SKILLS_DIR, "index.json")


def ensure_memory_dirs() -> None:
    """Crea la estructura de carpetas de memoria si no existe."""
    for path in (EPISODES_DIR, SKILLS_DIR, FACTS_DIR):
        os.makedirs(path, exist_ok=True)


# ==================== EPISODIOS ====================

def save_episode(session_id: str, turns: List[Dict], started_at: str) -> str:
    """
    Guarda una sesión completa como episodio.

    Se llama UNA vez al cerrar sesión (no por cada comando) — el
    historial ya se acumula en memoria durante la sesión (agent.py lo
    hace hoy), acá solo se serializa al final.

    Args:
        session_id: identificador de la sesión, ej. "session_001"
        turns: lista de entries tal como las arma agent.execute_command
               (mismo formato que self.historial, sin transformar)
        started_at: timestamp ISO de inicio de sesión

    Returns:
        Path del archivo escrito.
    """
    ensure_memory_dirs()

    fecha = datetime.now().strftime("%Y-%m-%d")
    day_dir = os.path.join(EPISODES_DIR, fecha)
    os.makedirs(day_dir, exist_ok=True)

    episode = {
        "session_id": session_id,
        "started_at": started_at,
        "ended_at": datetime.now().isoformat(),
        "turns": turns,
    }

    path = os.path.join(day_dir, f"{session_id}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(episode, f, ensure_ascii=False, indent=2)

    logger.info(f"💾 Episodio guardado: {path} ({len(turns)} turnos)")
    return path


def load_episode(fecha: str, session_id: str) -> Optional[Dict]:
    """Carga un episodio puntual. None si no existe."""
    path = os.path.join(EPISODES_DIR, fecha, f"{session_id}.json")
    if not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def list_episodes(fecha: Optional[str] = None) -> List[str]:
    """
    Lista paths de episodios disponibles.

    Args:
        fecha: si se da (formato "YYYY-MM-DD"), filtra solo esa fecha.
               Si es None, lista todos los episodios de todas las fechas.
    """
    ensure_memory_dirs()
    result = []

    fechas = [fecha] if fecha else sorted(os.listdir(EPISODES_DIR))
    for f in fechas:
        day_dir = os.path.join(EPISODES_DIR, f)
        if not os.path.isdir(day_dir):
            continue
        for fname in sorted(os.listdir(day_dir)):
            if fname.endswith(".json"):
                result.append(os.path.join(day_dir, fname))

    return result


# ==================== SKILLS ====================

def maybe_distill_skill(entry: Dict) -> Optional[Dict]:
    """
    Regla determinista: ¿esta entrada del historial amerita destilarse
    a skill?

    Regla actual (R2-N1): tardó más de 1 intento Y terminó en éxito.
    Es una función PURA a propósito — en el Nivel 2 (memoria agéntica)
    un agente-maestro podría reemplazar este criterio por su propio
    juicio, invocando save_skill() con su propia decisión en vez de
    esta regla fija. Ver DESIGN.md.

    Args:
        entry: una entrada de self.historial (formato de agent.py)

    Returns:
        dict con los datos de la skill candidata, o None si no aplica.
    """
    if entry.get("attempts", 1) > 1 and entry.get("result") == "✅":
        return {
            "source_command": entry["command"],
            "distilled_from": entry.get("timestamp", ""),
        }
    return None


def save_skill(name: str, script_content: str, description: str,
               source_command: str, distilled_from: str = "") -> str:
    """
    Guarda una skill nueva: el script .sh y su entrada en el índice.

    Args:
        name: nombre único de la skill (sin extensión), ej.
              "crear_estructura_web"
        script_content: contenido del script bash
        description: descripción en lenguaje natural para el recall
        source_command: comando original del que se destiló
        distilled_from: referencia al episodio de origen (opcional)

    Returns:
        Path del script .sh escrito.
    """
    ensure_memory_dirs()

    script_path = os.path.join(SKILLS_DIR, f"{name}.sh")
    with open(script_path, "w", encoding="utf-8") as f:
        f.write(script_content)
    os.chmod(script_path, 0o755)

    index = load_skill_index()
    index[name] = {
        "file": f"{name}.sh",
        "description": description,
        "source_command": source_command,
        "distilled_from": distilled_from,
        "times_used": index.get(name, {}).get("times_used", 0),
    }
    _save_skill_index(index)

    logger.info(f"💾 Skill guardada: {name}")
    return script_path


def load_skill_index() -> Dict:
    """Carga el índice de skills. Dict vacío si todavía no existe."""
    if not os.path.isfile(SKILLS_INDEX_PATH):
        return {}
    with open(SKILLS_INDEX_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_skill_index(index: Dict) -> None:
    ensure_memory_dirs()
    with open(SKILLS_INDEX_PATH, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)


def increment_skill_usage(name: str) -> None:
    """Incrementa el contador de uso de una skill (llamar al recuperarla y usarla)."""
    index = load_skill_index()
    if name in index:
        index[name]["times_used"] = index[name].get("times_used", 0) + 1
        _save_skill_index(index)


# ==================== FACTS ====================

def save_fact(category: str, key: str, value) -> str:
    """
    Guarda (o actualiza) un hecho dentro de una categoría.

    Args:
        category: nombre del archivo sin extensión, ej. "sistema"
        key: clave del hecho, ej. "hostname"
        value: valor (cualquier tipo serializable a JSON)

    Returns:
        Path del archivo de facts actualizado.
    """
    ensure_memory_dirs()
    path = os.path.join(FACTS_DIR, f"{category}.json")

    facts = load_facts(category)
    facts[key] = value

    with open(path, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=2)

    return path


def load_facts(category: str) -> Dict:
    """Carga todos los facts de una categoría. Dict vacío si no existe."""
    path = os.path.join(FACTS_DIR, f"{category}.json")
    if not os.path.isfile(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def maybe_extract_facts(user_input: str) -> List[Dict]:
    """
    Detecta patrones deterministas de "esto es un hecho que vale la
    pena recordar" en el pedido del usuario — Opción A del plan (ver
    DESIGN.md, "Extracción de facts desde la conversación"). Mismo
    mecanismo que ya usa agent.py para detectar "deshacer": regex
    explícito, sin LLM, cobertura acotada pero 100% predecible.

    Una Opción B (LLM decidiendo qué vale la pena recordar) cruzaría
    la misma frontera que la tarea 3 de sleep.py (resumen semántico)
    — queda anotada para cuando se decida cruzar esa frontera en
    general, no implementada acá.

    NO guarda nada — devuelve candidatos, el caller (agent.py) decide
    si los guarda vía save_fact().

    Args:
        user_input: pedido del usuario, tal cual (sin normalizar —
            los patrones son case-insensitive por su cuenta)

    Returns:
        Lista de dicts {"category", "key", "value"} — puede estar
        vacía si no matcheó ningún patrón.
    """
    text_lower = user_input.lower()
    candidatos = []

    # Nombre de proyecto: "mi proyecto se llama X" / "el proyecto se
    # llama X" / "esta carpeta se llama X"
    m = re.search(
        r"(?:mi proyecto|el proyecto|este proyecto|esta carpeta)\s+se llama\s+([\w./\-]+)",
        text_lower,
    )
    if m:
        candidatos.append({"category": "proyecto", "key": "nombre", "value": m.group(1)})

    # Preferencia general: "siempre X" / "de ahora en más X" / "a
    # partir de ahora X" / "en adelante X" — se guarda el texto crudo
    # de la instrucción bajo una clave derivada de ese mismo texto
    # (mismo mecanismo de slug que ya usa _distill_skill en agent.py).
    m = re.search(
        r"(?:siempre|de ahora en (?:m[aá]s|adelante)|a partir de ahora|en adelante)\s+(.+)",
        text_lower,
    )
    if m:
        instruccion = m.group(1).strip().rstrip(".!")
        if instruccion:
            slug = re.sub(r"[^a-z0-9]+", "_", instruccion).strip("_")[:40] or "preferencia"
            candidatos.append({"category": "preferencias", "key": slug, "value": instruccion})

    return candidatos


def list_fact_categories() -> List[str]:
    """Lista los nombres de categorías de facts disponibles."""
    ensure_memory_dirs()
    return [
        f[:-5] for f in os.listdir(FACTS_DIR)
        if f.endswith(".json")
    ]