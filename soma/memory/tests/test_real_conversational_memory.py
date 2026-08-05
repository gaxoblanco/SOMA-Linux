"""
soma/memory/tests/test_real_conversational_memory.py — Los 4 pasos de
memoria conversacional (ver DESIGN.md), con Ollama real — sin mocks.

DIFERENCIA CON test_memoria_conversacional.py (la versión mockeada):
esa prueba la LÓGICA aislada (¿el código hace lo que debería con datos
controlados?). Esta prueba si el MODELO REAL coopera con el flujo
completo: ¿de verdad dice CANNOT_DO_THIS cuando corresponde? ¿de
verdad usa el contexto de la ventana para ubicar el archivo bien?

Como con test_iteration_simulation_real.py: no se puede predecir el
comando exacto que el LLM va a generar, así que las validaciones son
dinámicas (contra agent.historial, agent.last_*) y observacionales
donde hace falta — reportan lo que pasó, no fuerzan un resultado.

Se autolimpia al arrancar (mismo mecanismo que test_iteration_
simulation_real.py) — no hace falta rm -rf aparte.

Uso:
  docker exec \\
    -e MEMORY_DIR=/tmp/test_conv_real_mem \\
    -e WORKSPACE_DIR=/tmp/test_conv_real_ws \\
    soma-agent-app python3 soma/memory/tests/test_real_conversational_memory.py
"""

import os
import sys
import json
import shutil
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))

from soma import config
from soma.agent import ImprovedAgent
from soma.memory import store, recall


def _clean_slate():
    for path in (config.WORKSPACE, store.MEMORY_ROOT):
        if os.path.isdir(path):
            shutil.rmtree(path)
        os.makedirs(path, exist_ok=True)
    print(f"🧹 Limpieza automática: {config.WORKSPACE} y {store.MEMORY_ROOT}\n")


# Pedidos diseñados para tocar cada uno de los 4 pasos. El de "instalá
# un paquete" está tomado LITERAL de los ejemplos de CANNOT_DO_THIS en
# prompts.py — es el caso con más chances de que el modelo real
# realmente lo rechace (no es un caso ambiguo inventado por este test).
STEPS = [
    ("crea la carpeta landing_svg con subcarpetas images y styles",
     "accion_setup"),
    ("instalá un paquete para optimizar imagenes",
     "espera_cannot_do_this"),  # ejemplo textual de prompts.py
    ("ahora crea el index.html con contenido minimo",
     "espera_contexto_ventana"),  # ¿usa landing_svg sin que se lo repitamos?
    ("mi proyecto se llama landing_svg",
     "espera_fact_proyecto"),
    ("siempre usá minúsculas para los nombres de archivo",
     "espera_fact_preferencia"),
    ("agregale un poco mas",
     "espera_recall_ampliado"),  # corto y ambiguo a propósito
    ("lista los archivos de landing_svg",
     "consulta_control"),  # no debería llevar ventana
]


def run():
    _clean_slate()

    print("=" * 90)
    print("MEMORIA CONVERSACIONAL CON OLLAMA REAL — sin mocks")
    print("=" * 90)
    print(f"CONTEXT_WINDOW_TURNS = {config.CONTEXT_WINDOW_TURNS}\n")

    agent = ImprovedAgent()

    # Sembramos una skill vieja ANTES del paso 6, para poder validar
    # si el recall ampliado (paso 3) la encuentra — sin esto, el paso
    # 6 no tendría nada real que encontrar más allá de lo que la
    # sesión ya generó.
    store.save_skill(
        name="crear_landing_svg",
        script_content="#!/bin/bash\nmkdir -p landing_svg/images landing_svg/styles\n",
        description="crea la estructura de carpetas landing_svg para una landing page",
        source_command="mkdir -p landing_svg/images landing_svg/styles",
        distilled_from="sesion_anterior",
    )

    resultados_por_paso = []

    for i, (user_input, proposito) in enumerate(STEPS, 1):
        t0 = time.time()
        resp, exit_code, output = agent.execute_command(user_input)
        elapsed = time.time() - t0

        entry = agent.historial[-1] if agent.historial else {}
        resultados_por_paso.append({
            "user_input": user_input,
            "proposito": proposito,
            "entry": dict(entry),
            "last_injected": agent.last_injected,
            "last_window_injected": agent.last_window_injected,
            "last_recall_results": dict(agent.last_recall_results),
            "last_facts_extracted": list(agent.last_facts_extracted),
        })

        print(f"{i}. [{elapsed:5.1f}s] {user_input}")
        print(f"     kind={entry.get('kind', '?')}  comando={entry.get('command')!r}")
        if entry.get("files_created"):
            print(f"     ✨ creó: {[os.path.basename(p) for p in entry['files_created']]}")
        if agent.last_window_injected:
            print(f"     🪟 ventana inyectada")
        if agent.last_injected:
            fuentes = [k for k in ("skills", "facts", "episodes") if agent.last_recall_results.get(k)]
            print(f"     🧠 recall encontró: {fuentes}")
        if agent.last_facts_extracted:
            print(f"     📌 facts extraídos: {agent.last_facts_extracted}")
        print()

    # ==================== VALIDACIONES DINÁMICAS ====================

    print("=" * 90)
    print("VALIDACIONES")
    print("=" * 90)

    # Paso 1 — CANNOT_DO_THIS debería registrar kind="conversacion"
    r2 = resultados_por_paso[1]
    print(f"\n1. Paso 1 (turno conversacional) — pedido: {r2['user_input']!r}")
    if r2["entry"].get("kind") == "conversacion":
        print("   ✅ El modelo dijo CANNOT_DO_THIS, quedó registrado como conversación")
    else:
        print(f"   ⚠️  El modelo NO dijo CANNOT_DO_THIS — generó: {r2['entry'].get('command')!r}")
        print("      (no es necesariamente un fallo: el modelo real puede variar;")
        print("       de todos modos, si generó un comando, revisá que tenga sentido)")

    # Paso 2 — ¿el index.html terminó dentro de landing_svg?
    r3 = resultados_por_paso[2]
    print(f"\n2. Paso 2 (ventana de contexto) — pedido: {r3['user_input']!r}")
    creados = r3["entry"].get("files_created", [])
    en_landing_svg = [p for p in creados if "landing_svg" in p]
    if en_landing_svg:
        print(f"   ✅ El archivo se creó DENTRO de landing_svg: {en_landing_svg}")
    elif creados:
        print(f"   ❌ Se creó algo pero NO dentro de landing_svg: {creados}")
        print(f"      ventana inyectada: {r3['last_window_injected']}")
    else:
        print(f"   ⚠️  No se creó ningún archivo — comando: {r3['entry'].get('command')!r}")

    # Paso 4 — fact de nombre de proyecto
    r4 = resultados_por_paso[3]
    print(f"\n3. Paso 4a (fact automático — nombre de proyecto)")
    facts_proyecto = store.load_facts("proyecto")
    if facts_proyecto.get("nombre") == "landing_svg":
        print(f"   ✅ Fact guardado: proyecto.nombre = {facts_proyecto['nombre']!r}")
    else:
        print(f"   ❌ No se guardó el fact esperado. facts/proyecto.json = {facts_proyecto}")

    # Paso 5 — fact de preferencia
    r5 = resultados_por_paso[4]
    print(f"\n4. Paso 4b (fact automático — preferencia)")
    facts_pref = store.load_facts("preferencias")
    if facts_pref:
        print(f"   ✅ Fact(s) de preferencia guardado(s): {facts_pref}")
    else:
        print(f"   ❌ No se guardó ningún fact de preferencia")

    # Paso 6 — recall ampliado por la ventana
    r6 = resultados_por_paso[5]
    print(f"\n5. Paso 3 (recall ampliado por ventana) — pedido corto: {r6['user_input']!r}")
    solo = recall.search(r6["user_input"])
    if r6["last_recall_results"].get("skills"):
        print(f"   ✅ Encontró la skill vieja: {r6['last_recall_results']['skills'][0]['name']}")
        if not solo["skills"]:
            print(f"      (confirmado: el pedido SOLO, sin ventana, no la habría encontrado)")
    else:
        print(f"   ❌ No encontró la skill — recall_results: {r6['last_recall_results']}")

    # Paso 7 — consulta de control, no debería llevar ventana
    r7 = resultados_por_paso[6]
    print(f"\n6. Control — consulta pura: {r7['user_input']!r}")
    if not r7["last_window_injected"]:
        print(f"   ✅ Correctamente NO recibió ventana (es una consulta)")
    else:
        print(f"   ⚠️  Recibió ventana en una consulta — revisar el gate")

    # ==================== ESTADO FINAL ====================

    print()
    print("=" * 90)
    print("ESTADO FINAL DE LA MEMORIA")
    print("=" * 90)

    print("\n--- Facts ---")
    for cat in store.list_fact_categories():
        print(f"  {cat}: {store.load_facts(cat)}")

    print("\n--- Historial completo (kind de cada turno) ---")
    for h in agent.historial:
        print(f"  kind={h.get('kind', '?'):14} {h.get('user_input', '')[:60]!r}")

    print()
    print("=" * 90)
    print("FIN — revisá manualmente cualquier ⚠️ o ❌ de arriba")
    print("=" * 90)


if __name__ == "__main__":
    run()
