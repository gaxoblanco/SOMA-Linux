"""
soma/memory/recall.py — Búsqueda en la memoria (Estrategia 1: grep/find).

Responsabilidad única: dado un texto de consulta, devolver qué hay en
la memoria (skills, facts, episodios) que coincide literalmente. Sin
embeddings, sin ChromaDB — ver DESIGN.md para la justificación y la
limitación conocida (no encuentra sinónimos).

No decide qué inyectar en el prompt (eso es inject.py) ni llama al LLM.
"""

import os
import re
import subprocess
import logging
from collections import Counter
from typing import Dict, List

from soma.memory import store

logger = logging.getLogger(__name__)


# Palabras muy comunes en español que no aportan señal de búsqueda.
# Lista mínima a propósito: sacar de más es peor que sacar de menos
# (si una palabra realmente rara queda afuera, el recall pierde precisión).
STOPWORDS = {
    "el", "la", "los", "las", "un", "una", "unos", "unas",
    "de", "del", "que", "y", "a", "en", "por", "para", "con", "al",
    "se", "su", "sus", "lo", "me", "mi",
}


def tokenize(text: str) -> List[str]:
    """
    Convierte una consulta en palabras buscables: minúsculas, sin
    puntuación, sin stopwords, sin palabras de 1-2 letras (ruido).
    """
    words = re.findall(r"\w+", text.lower())
    return [w for w in words if w not in STOPWORDS and len(w) > 2]


def _score(tokens: List[str], haystack: str) -> int:
    """Cuenta cuántos tokens de la consulta aparecen en el texto."""
    haystack_lower = haystack.lower()
    return sum(1 for t in tokens if t in haystack_lower)


# ==================== BÚSQUEDA POR TIPO ====================

def search_skills(query: str) -> List[Dict]:
    """
    Busca en el índice de skills. Coincidencia literal contra nombre,
    descripción y comando de origen.
    """
    tokens = tokenize(query)
    if not tokens:
        return []

    index = store.load_skill_index()
    hits = []
    for name, meta in index.items():
        haystack = f"{name} {meta.get('description', '')} {meta.get('source_command', '')}"
        score = _score(tokens, haystack)
        if score > 0:
            hits.append({"type": "skill", "name": name, "score": score, **meta})

    return sorted(hits, key=lambda h: h["score"], reverse=True)


def search_facts(query: str) -> List[Dict]:
    """Busca en todas las categorías de facts. Coincidencia contra clave y valor."""
    tokens = tokenize(query)
    if not tokens:
        return []

    hits = []
    for category in store.list_fact_categories():
        facts = store.load_facts(category)
        for key, value in facts.items():
            haystack = f"{category} {key} {value}"
            score = _score(tokens, haystack)
            if score > 0:
                hits.append({
                    "type": "fact",
                    "category": category,
                    "key": key,
                    "value": value,
                    "score": score,
                })

    return sorted(hits, key=lambda h: h["score"], reverse=True)


def search_episodes(query: str, max_results: int = 5) -> List[Dict]:
    """
    Busca coincidencias literales en el contenido crudo de los episodios,
    usando grep — el mismo comando que el agente ya sabe ejecutar sobre
    archivos del usuario, aplicado acá a su propia memoria (dogfooding,
    ver plan original).

    No abre ni parsea los JSON: grep -l alcanza para saber en qué
    episodios aparece cada palabra de la consulta.
    """
    tokens = tokenize(query)
    if not tokens or not os.path.isdir(store.EPISODES_DIR):
        return []

    matched_paths = []
    for token in tokens:
        try:
            result = subprocess.run(
                ["grep", "-ril", token, store.EPISODES_DIR],
                capture_output=True, text=True, timeout=5,
            )
            matched_paths.extend(result.stdout.splitlines())
        except Exception as e:
            logger.warning(f"grep falló buscando {token!r}: {e}")

    # Un episodio que matchea varios tokens de la query es más relevante
    # que uno que matchea uno solo — Counter cuenta apariciones por path.
    counts = Counter(matched_paths)
    return [
        {"type": "episode", "path": path, "score": score}
        for path, score in counts.most_common(max_results)
    ]


# ==================== BÚSQUEDA UNIFICADA ====================

def search(query: str, max_results: int = 3) -> Dict[str, List[Dict]]:
    """
    Punto de entrada principal: busca en los tres tipos de memoria.

    Args:
        query: texto del usuario (ej. el user_input de execute_command)
        max_results: máximo de resultados por tipo (no total)

    Returns:
        {"skills": [...], "facts": [...], "episodes": [...]}
        Listas vacías donde no hubo coincidencias — el caller (inject.py)
        decide qué hacer si todo viene vacío.
    """
    return {
        "skills": search_skills(query)[:max_results],
        "facts": search_facts(query)[:max_results],
        "episodes": search_episodes(query, max_results),
    }


def has_results(results: Dict[str, List[Dict]]) -> bool:
    """Atajo para saber si search() encontró algo, sin recorrer las listas a mano."""
    return any(results.get(k) for k in ("skills", "facts", "episodes"))