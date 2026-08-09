"""
soma/suite/run_suite.py — Corre la suite de tareas (tareas.yaml) dos
veces: PASADA 1 con memoria fría (mide qué destila solo), PASADA 2
reusando esa misma memoria pero con el workspace limpio (mide si las
tareas de la misma familia salen más baratas la segunda vez).

Es la evidencia real que pide R2-N3 ("comparación de pasos y costo
con/sin biblioteca sobre la misma suite de tareas") — ANTES de tocar
código nuevo de N2/N3, para que esas decisiones se tomen mirando
trayectorias reales, no casos hipotéticos.

SIN mocks — Ollama real, a propósito: el objetivo explícito es
descubrir cómo el agente improvisa fuera de los casos ya probados a
mano, no confirmar comportamiento ya conocido.

Uso:
  MSYS_NO_PATHCONV=1 docker exec -e MEMORY_DIR=/tmp/suite_mem -e WORKSPACE_DIR=/tmp/suite_ws soma-agent-app python3 soma/suite/run_suite.py
"""

import os
import sys
import json
import time
import shutil
import yaml

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from soma import config
from soma.agent import ImprovedAgent
from soma.memory import store

TAREAS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tareas.yaml")


def _clean_workspace_only():
    """Limpia SOLO el workspace, preserva la memoria — para la pasada 2."""
    if os.path.isdir(config.WORKSPACE):
        shutil.rmtree(config.WORKSPACE)
    os.makedirs(config.WORKSPACE, exist_ok=True)


def _clean_todo():
    """Limpia workspace Y memoria — arranque de la pasada 1, cero contaminación."""
    for path in (config.WORKSPACE, store.MEMORY_ROOT):
        if os.path.isdir(path):
            shutil.rmtree(path)
        os.makedirs(path, exist_ok=True)


def cargar_tareas():
    with open(TAREAS_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def correr_tarea(agent: ImprovedAgent, tarea: dict) -> dict:
    """
    Corre una tarea contra el agente real. Devuelve métricas crudas —
    "verificado" es el flag REAL de éxito (entry["result"] de
    agent.py: exit_code==0 Y verifier.py confirmó), no exit_code
    crudo — un exit_code=0 en el último intento no significa que la
    tarea se haya verificado, si se agotaron los 3 reintentos sin que
    verifier.py confirme nunca.
    """
    t0 = time.time()

    if tarea["modo"] == "scaffold":
        resp, exit_code, output = agent.execute_scaffold_request(tarea["instruccion"])
    else:
        resp, exit_code, output = agent.execute_command(tarea["instruccion"])

    elapsed = time.time() - t0
    entry = agent.historial[-1] if agent.historial else {}

    return {
        "id": tarea["id"],
        "familia": tarea.get("familia", ""),
        "categoria": tarea.get("categoria", ""),
        "instruccion": tarea["instruccion"],
        "elapsed_s": round(elapsed, 1),
        "attempts": entry.get("attempts", 1),
        "exit_code": exit_code,
        "verificado": entry.get("result") == "✅",  # el flag REAL de agent.py
        # (exit_code==0 Y verifier.py confirmó) — distinto de exit_code
        # solo, que puede ser 0 aunque los 3 reintentos se hayan
        # agotado sin verificarse nunca. Bug real encontrado en esta
        # misma sesión: la tabla mostraba ✅ en tareas que agent.py
        # internamente consideraba fallidas, lo cual escondía por qué
        # esas tareas nunca destilaban una skill (maybe_distill_skill
        # usa este mismo flag, no exit_code).
        "kind": entry.get("kind", "?"),
        "command": entry.get("command", ""),
        "uso_skill": bool(agent.last_injected and agent.last_recall_results.get("skills")),
        "skill_destilada": agent.last_skill_distilled,
    }


def correr_pasada(tareas: list, nombre_pasada: str) -> tuple:
    """Corre TODA la suite una vez, en orden, devuelve (agent, resultados)."""
    print(f"\n{'=' * 90}")
    print(f"PASADA: {nombre_pasada}")
    print(f"{'=' * 90}\n")

    agent = ImprovedAgent()
    resultados = []

    for tarea in tareas:
        r = correr_tarea(agent, tarea)
        resultados.append(r)

        marca = "✅" if r["verificado"] else "❌"
        skill_marca = " 🧠" if r["uso_skill"] else ""
        destilada_marca = f" 🆕skill:{r['skill_destilada']}" if r["skill_destilada"] else ""
        print(
            f"{marca} {r['id']:5} [{r['elapsed_s']:5.1f}s] "
            f"intentos={r['attempts']} {r['instruccion'][:55]:55}"
            f"{skill_marca}{destilada_marca}"
        )

    return agent, resultados


def comparar(resultados_1: list, resultados_2: list) -> None:
    """Compara pasada 1 (memoria fría) vs. pasada 2 (memoria ya usada), por tarea."""
    print(f"\n{'=' * 90}")
    print("COMPARACIÓN — Pasada 1 (fría) vs. Pasada 2 (con biblioteca)")
    print(f"{'=' * 90}\n")

    por_id_2 = {r["id"]: r for r in resultados_2}

    mejoras = 0
    iguales = 0
    peores = 0

    print(f"{'ID':6}{'Familia':14}{'Intentos 1':12}{'Intentos 2':12}{'Tiempo 1':10}{'Tiempo 2':10}{'Δ'}")
    print("-" * 90)

    for r1 in resultados_1:
        r2 = por_id_2.get(r1["id"])
        if not r2:
            continue

        delta_intentos = r1["attempts"] - r2["attempts"]
        delta_tiempo = r1["elapsed_s"] - r2["elapsed_s"]

        if delta_intentos > 0 or delta_tiempo > 1.0:
            marca = "⬇️ mejoró"
            mejoras += 1
        elif delta_intentos < 0:
            marca = "⬆️ empeoró"
            peores += 1
        else:
            marca = "="
            iguales += 1

        print(
            f"{r1['id']:6}{r1['familia']:14}{r1['attempts']:<12}{r2['attempts']:<12}"
            f"{r1['elapsed_s']:<10}{r2['elapsed_s']:<10}{marca}"
        )

    print("-" * 90)
    print(f"\nResumen: {mejoras} tareas mejoraron, {iguales} iguales, {peores} empeoraron")
    print(
        "\n(Ojo: 'mejoró' acá es heurístico — menos intentos o notablemente más "
        "rápido. Revisar a mano los casos con familia repetida — landing, docs — "
        "que es donde una skill reusada debería notarse más.)"
    )


def run():
    print("🧹 Limpieza completa (workspace + memoria) — arranque de la pasada 1")
    _clean_todo()

    tareas = cargar_tareas()
    print(f"📋 {len(tareas)} tareas cargadas de {TAREAS_PATH}")

    agent1, resultados_1 = correr_pasada(tareas, "1 — MEMORIA FRÍA")

    print("\n🧹 Limpiando SOLO el workspace — la memoria de la pasada 1 se preserva")
    _clean_workspace_only()

    agent2, resultados_2 = correr_pasada(tareas, "2 — CON BIBLIOTECA (memoria de la pasada 1)")

    comparar(resultados_1, resultados_2)

    # Volcado crudo para análisis posterior — no todo cabe en la tabla resumen
    salida = {
        "pasada_1": resultados_1,
        "pasada_2": resultados_2,
    }
    out_path = os.path.join(config.WORKSPACE, "..", "resultados_suite.json")
    out_path = os.path.abspath(out_path)
    try:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(salida, f, ensure_ascii=False, indent=2)
        print(f"\n💾 Resultados crudos guardados en: {out_path}")
    except Exception as e:
        print(f"\n⚠️ No se pudo guardar el volcado crudo: {e}")

    print(f"\n{'=' * 90}")
    print("ESTADO FINAL DE LA MEMORIA (después de las dos pasadas)")
    print(f"{'=' * 90}")
    print(f"\nSkills destiladas: {len(store.load_skill_index())}")
    for name, meta in store.load_skill_index().items():
        print(f"  {name}: usos={meta['times_used']} — \"{meta['description']}\"")


if __name__ == "__main__":
    run()