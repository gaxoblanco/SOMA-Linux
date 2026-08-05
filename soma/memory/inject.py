"""
soma/memory/inject.py — Inyección de memoria en el prompt del LLM.

Responsabilidad única: dado lo que recall.search() encontró, decidir
qué mostrarle al LLM y en qué formato. No busca (eso es recall.py), no
guarda nada (eso es store.py/buffer.py), no llama al LLM directamente
— arma el texto que agent.py le pasa a llm.call_llm() en lugar del
user_input crudo.
"""

import logging
from typing import Dict

from soma.memory import store

logger = logging.getLogger(__name__)


def build_context(recall_results: Dict) -> str:
    """
    Arma el BLOQUE de contexto de memoria — ya no incluye el pedido
    del usuario pegado al final. Eso lo arma agent.py, en un único
    lugar, junto con la ventana de conversación y la directiva de
    carpeta activa (si corresponden), terminando SIEMPRE en un solo
    "Pedido actual: {user_input}" limpio.

    ANTES esta función devolvía el bloque + "Solicitud actual: X", y
    agent.py podía volver a envolver ESE resultado dentro de su propio
    "Pedido actual: ..." — quedaban dos etiquetas de "esto es lo que
    se pidió" anidadas, con el pedido real enterrado en el medio. Bug
    real, encontrado en producción con Ollama (ver DESIGN.md).

    Prioridad de lo que se muestra (de más a menos accionable):
      1. skill — ya existe un comando que resolvió algo parecido
      2. fact  — un dato conocido relevante
      3. episodio — solo se avisa que existe, no se abre el JSON
         completo (sería demasiado contexto para un LLM local chico)

    Se usa SOLO el mejor resultado de cada tipo (mayor score), no la
    lista completa — el prompt tiene que seguir siendo corto para no
    degradar la respuesta del modelo local.

    Args:
        recall_results: lo que devuelve recall.search(...)

    Returns:
        El bloque de contexto, o "" si no había nada que inyectar
        (agent.py decide qué hacer con eso, no asume texto de más).
    """
    lines = []

    skills = recall_results.get("skills") or []
    if skills:
        best = skills[0]
        lines.append(
            f'Ya resolviste un pedido parecido ("{best.get("description", "")}") '
            f'con este comando: {best.get("source_command", "")}'
        )
        # Se cuenta como "uso" en el momento en que se inyecta, no
        # cuando se guardó — es la señal de que la memoria sirvió,
        # que Capa 3 va a necesitar más adelante para detectar skills
        # que nunca se usan (candidatas a deprecar).
        store.increment_skill_usage(best["name"])

    facts = recall_results.get("facts") or []
    if facts:
        # Si hay empate en el score (ej. dos facts de la misma categoría,
        # donde la única palabra en común con la consulta es la categoría
        # y no la clave específica — caso real detectado en la evaluación
        # de las 15 preguntas), no hay señal para elegir uno solo. Elegir
        # el primero por orden de inserción sería jugarse por una
        # respuesta arbitraria y potencialmente incorrecta con total
        # confianza — peor que no responder. Se muestran todos los
        # empatados y que el LLM (o el usuario) desambigüe con contexto
        # que la memoria no tiene.
        top_score = facts[0]["score"]
        tied = [f for f in facts if f["score"] == top_score]
        for f in tied:
            lines.append(f'Dato conocido: {f["key"]} = {f["value"]}')

    episodes = recall_results.get("episodes") or []
    if episodes:
        lines.append("Ya hiciste algo relacionado con esto en una sesión anterior.")

    if not lines:
        return ""

    context_block = "\n".join(f"- {l}" for l in lines)
    logger.info(f"🧠 Inyectando contexto de memoria ({len(lines)} ítem/s)")

    return (
        "Contexto de tu memoria (puede ayudarte a elegir el comando, "
        "pero seguí respondiendo SOLO con el comando, nada más):\n"
        f"{context_block}"
    )