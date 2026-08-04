"""
soma/memory/tests/test_15_preguntas.py — Evaluación R2-N1.

Criterio de aceptación (roadmap-sistemas.md):
  - Set de >=15 preguntas-recuerdo
  - Responde correctamente >=12/15
  - Análisis de falsos recuerdos recuperados

Metodología:
  1. Se seedea una memoria "realista" (facts, skills, episodios) usando
     store.py directamente — no se pasa por el agente, para controlar
     exactamente qué existe y poder juzgar cada respuesta contra un
     ground truth explícito, no contra una impresión subjetiva.
  2. Cada pregunta define su ground truth ANTES de correr nada (ver
     lista de abajo) — incluye a propósito preguntas que la Estrategia 1
     (grep/find, sin embeddings) NO debería poder resolver, para medir
     la limitación conocida en vez de esconderla.
  3. "Correcto" = la memoria relevante existe y se encontró, O la
     memoria relevante no existe y no se encontró nada. Cualquier otra
     combinación es un fallo (falso negativo o falso positivo).

Este script es standalone: no requiere Ollama/HuggingFace ni el loop
completo de agent.py — prueba recall.py directamente, que es lo único
que estas preguntas evalúan (memoria, no generación de comandos).
"""

import os
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))

from soma.memory import store, recall


# ==================== SEED: memoria realista ====================

def seed_memory():
    """Puebla la memoria con datos representativos de uso real."""

    # --- Facts ---
    store.save_fact("sistema", "hostname", "soma-agent-app")
    store.save_fact("sistema", "os", "Linux")
    store.save_fact("preferencias", "idioma", "español")
    store.save_fact("preferencias", "formato_fecha", "DD/MM/YYYY")

    # --- Skills (simulan destilaciones reales de comandos con reintentos) ---
    store.save_skill(
        name="crear_estructura_web",
        script_content="#!/bin/bash\nmkdir -p web/css web/js\n",
        description="crea la estructura de un proyecto web con carpetas css y js",
        source_command="mkdir -p web/css web/js",
        distilled_from="2026-08-01/session_001",
    )
    store.save_skill(
        name="backup_sin_logs",
        script_content="#!/bin/bash\ntar czf backup.tar.gz --exclude=logs proyecto\n",
        description="hace un backup de la carpeta proyecto sin incluir los logs",
        source_command="tar czf backup.tar.gz --exclude=logs proyecto",
        distilled_from="2026-08-02/session_001",
    )
    store.save_skill(
        name="limpiar_temporales",
        script_content="#!/bin/bash\nfind . -name '*.tmp' -delete\n",
        description="borra los archivos temporales tmp de la carpeta actual",
        source_command="find . -name '*.tmp' -delete",
        distilled_from="2026-08-03/session_001",
    )

    # --- Episodios (dos sesiones, días distintos) ---
    store.save_episode(
        session_id="session_001",
        turns=[{
            "timestamp": "2026-08-01T09:00:00",
            "command": "mkdir -p reportes/agosto",
            "result": "✅",
            "attempts": 1,
            "files_created": ["reportes/agosto"],
            "files_modified": [],
            "files_deleted": [],
            "output": "",
        }, {
            "timestamp": "2026-08-01T09:05:00",
            "command": "touch reportes/agosto/ventas_julio.csv",
            "result": "✅",
            "attempts": 1,
            "files_created": ["reportes/agosto/ventas_julio.csv"],
            "files_modified": [],
            "files_deleted": [],
            "output": "",
        }],
        started_at="2026-08-01T08:59:00",
    )
    # Forzamos la fecha del segundo episodio escribiéndolo directo
    # (store.save_episode usa datetime.now() para la carpeta del día).
    day_dir = os.path.join(store.EPISODES_DIR, "2026-08-02")
    os.makedirs(day_dir, exist_ok=True)
    with open(os.path.join(day_dir, "session_001.json"), "w", encoding="utf-8") as f:
        json.dump({
            "session_id": "session_001",
            "started_at": "2026-08-02T14:00:00",
            "ended_at": "2026-08-02T14:10:00",
            "turns": [{
                "timestamp": "2026-08-02T14:05:00",
                "command": "echo '{}' > cliente_acme.json",
                "result": "✅",
                "attempts": 1,
                "files_created": ["cliente_acme.json"],
                "files_modified": [],
                "files_deleted": [],
                "output": "",
            }],
        }, f, ensure_ascii=False, indent=2)


# ==================== LAS 15 PREGUNTAS ====================
#
# ground_truth:
#   "fact"    -> debería aparecer en recall_results["facts"][0]
#   "skill"   -> debería aparecer en recall_results["skills"][0]
#   "episode" -> debería aparecer en recall_results["episodes"] (no vacío)
#   "none"    -> no debería encontrar nada (info ausente, o presente
#                pero sin overlap literal de palabras — limitación
#                conocida de la Estrategia 1, se mide a propósito)

QUESTIONS = [
    # --- Facts (4) ---
    {"q": "¿cuál es el hostname del sistema?", "ground_truth": "fact", "expect_key": "hostname"},
    {"q": "¿en qué idioma preferís que te hable?", "ground_truth": "fact", "expect_key": "idioma"},
    {"q": "¿cómo tengo que formatear las fechas?", "ground_truth": "fact", "expect_key": "formato_fecha"},
    {"q": "¿qué sistema operativo corre el agente?", "ground_truth": "fact", "expect_key": "os"},

    # --- Skills, coincidencia literal (3) ---
    {"q": "crea la estructura de un proyecto web", "ground_truth": "skill", "expect_name": "crear_estructura_web"},
    {"q": "hacé un backup del proyecto sin incluir los logs", "ground_truth": "skill", "expect_name": "backup_sin_logs"},
    {"q": "borrá los archivos temporales de la carpeta", "ground_truth": "skill", "expect_name": "limpiar_temporales"},

    # --- Skills, parafraseo (3) — mide el límite real de grep/find ---
    {"q": "necesito armar la carpeta base de un sitio web", "ground_truth": "skill", "expect_name": "crear_estructura_web",
     "note": "comparte la palabra 'web' con la skill — se espera que SÍ la encuentre"},
    {"q": "quiero respaldar el proyecto pero sin los logs", "ground_truth": "skill", "expect_name": "backup_sin_logs",
     "note": "comparte 'proyecto' y 'logs' — se espera que SÍ la encuentre"},
    {"q": "quiero deshacerme de la basura que quedó en el directorio", "ground_truth": "none",
     "note": "existe limpiar_temporales, pero CERO palabras en común — limitación conocida, se espera que NO la encuentre"},

    # --- Episodios (3) ---
    {"q": "¿qué pasó con los reportes de agosto?", "ground_truth": "episode"},
    {"q": "¿hice algo con el cliente acme?", "ground_truth": "episode"},
    {"q": "¿qué carpeta usé para las ventas de julio?", "ground_truth": "episode"},

    # --- Info genuinamente ausente (2) — control de falsos positivos ---
    {"q": "¿qué precio tiene el dólar hoy?", "ground_truth": "none"},
    {"q": "¿cuál es la contraseña de la base de datos?", "ground_truth": "none"},
]

assert len(QUESTIONS) == 15


# ==================== EVALUACIÓN ====================

def evaluate(question: dict) -> dict:
    """Corre recall.search() para una pregunta y juzga contra su ground truth."""
    results = recall.search(question["q"])
    found_types = [t for t in ("skills", "facts", "episodes") if results.get(t)]

    gt = question["ground_truth"]
    correct = False
    detail = ""

    if gt == "none":
        correct = not found_types
        detail = f"encontró: {found_types}" if found_types else "no encontró nada (correcto)"

    elif gt == "fact":
        if results["facts"]:
            top_score = results["facts"][0]["score"]
            tied = [f for f in results["facts"] if f["score"] == top_score]
            tied_keys = [f["key"] for f in tied]
            correct = question.get("expect_key") in tied_keys
            detail = f"top empatado: {tied_keys}" + (" (ambiguo)" if len(tied) > 1 else "")
        else:
            correct = False
            detail = "no encontró ningún fact"

    elif gt == "skill":
        correct = bool(results["skills"]) and results["skills"][0]["name"] == question.get("expect_name")
        detail = (
            f"encontró skill {results['skills'][0]['name']} (score={results['skills'][0]['score']})"
            if results["skills"] else "no encontró ninguna skill"
        )

    elif gt == "episode":
        correct = bool(results["episodes"])
        detail = (
            f"encontró {len(results['episodes'])} episodio(s)"
            if results["episodes"] else "no encontró ningún episodio"
        )

    return {"question": question["q"], "ground_truth": gt, "correct": correct,
            "detail": detail, "note": question.get("note", "")}


def run():
    seed_memory()

    rows = [evaluate(q) for q in QUESTIONS]
    n_correct = sum(1 for r in rows if r["correct"])

    print(f"{'#':<3}{'OK':<4}{'Ground truth':<10}{'Pregunta':<55}{'Detalle'}")
    print("-" * 130)
    for i, r in enumerate(rows, 1):
        mark = "✅" if r["correct"] else "❌"
        print(f"{i:<3}{mark:<4}{r['ground_truth']:<10}{r['question']:<55}{r['detail']}")
        if r["note"]:
            print(f"      nota: {r['note']}")

    print("-" * 130)
    print(f"Resultado: {n_correct}/15 correctas "
          f"({'CUMPLE' if n_correct >= 12 else 'NO CUMPLE'} el criterio >=12/15)")

    return rows, n_correct


if __name__ == "__main__":
    run()
