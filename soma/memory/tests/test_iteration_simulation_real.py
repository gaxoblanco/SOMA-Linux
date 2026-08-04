"""
soma/memory/tests/test_iteration_simulation_real.py — Misma tarea que
test_iteration_simulation.py, pero SIN mocks: el LLM real (Ollama) y
el verifier.py real deciden todo. Esto mide si el agente puede
manejar de verdad la tarea creciente, no solo si la memoria funciona
con datos guionados.

DIFERENCIA CLAVE CON LA VERSIÓN MOCKEADA: acá no se puede asumir qué
comando exacto va a generar el LLM (podría nombrar los archivos
distinto, elegir otra sintaxis, o directamente fallar con
CANNOT_DO_THIS). Por eso las validaciones no comparan contra rutas
fijas — se capturan los diffs reales de cada turno
(agent.historial[-1]["files_created"/"files_modified"/"files_deleted"])
y la memoria se valida CONTRA ESO, sea lo que sea que el agente haya
hecho realmente.

Esto corre en tiempo real (Ollama tarda varios segundos por comando,
más si necesita reintentos) — no es instantáneo como la versión
mockeada, a propósito: acá el tiempo real de Ollama es parte de lo
que se está midiendo.

Uso (dentro del container, con Ollama accesible):

  docker exec \\
    -e MEMORY_DIR=/tmp/sim_real \\
    -e WORKSPACE_DIR=/tmp/sim_real_workspace \\
    -e CONSOLIDATION_EVERY_N_COMMANDS=10 \\
    -e RECOVERY_GRACE_COMMANDS=3 \\
    soma-agent-app sh -c "mkdir -p /tmp/sim_real_workspace && python3 soma/memory/tests/test_iteration_simulation_real.py"
"""

import os
import sys
import json
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))

from soma.agent import ImprovedAgent
from soma.memory import store, content, buffer, sleep


# Mismos 12 pedidos en lenguaje natural que la versión mockeada — acá
# no van comandos guionados, el LLM real decide qué ejecutar.
STEPS = [
    "crea la carpeta blog con subcarpetas posts e imagenes",
    "crea un archivo primer-post.md dentro de blog/posts con el texto Hola Mundo",
    "agregale una linea mas a blog/posts/primer-post.md",
    "crea un archivo temporal.txt para probar algo",
    "borralo, ya no lo necesito",
    "crea un archivo segundo-post.md dentro de blog/posts con el texto Segundo post",
    "crea un archivo logo.txt dentro de blog/imagenes con el texto placeholder logo",
    "crea un archivo tercer-post.md dentro de blog/posts con el texto Tercero",
    "crea una carpeta llamada docs, con subcarpetas guias, api y ejemplos adentro",
    "lista los archivos de blog",
    "lista los archivos de docs",
    "necesito armar otra carpeta como docs, con subcarpetas guias, api y ejemplos",
]


def run():
    print("=" * 90)
    print("SIMULACIÓN CON OLLAMA REAL — 12 pasos, sin mocks")
    print("=" * 90)
    print(f"CONSOLIDATION_EVERY_N_COMMANDS = {buffer.CONSOLIDATION_EVERY_N_COMMANDS}")
    print(f"RECOVERY_GRACE_COMMANDS        = {content.RECOVERY_GRACE_COMMANDS}")
    print("Sin mocks — cada paso llama a Ollama de verdad, puede tardar.\n")

    agent = ImprovedAgent()
    skills_before = set(store.load_skill_index().keys())

    step_results = []  # guarda diffs reales por paso, para las validaciones dinámicas

    for step_num, user_input in enumerate(STEPS, 1):
        n_historial_antes = len(agent.historial)
        t0 = time.time()
        resp, exit_code, output = agent.execute_command(user_input)
        elapsed = time.time() - t0

        # CANNOT_DO_THIS (o cualquier respuesta temprana) no apendea
        # nada a self.historial — si no creció, esta entry NO es de
        # este paso, es la del paso anterior. Sin este chequeo, el
        # reporte muestra el comando de OTRO turno como si fuera de
        # éste (encontrado corriendo esto mismo en producción).
        hubo_entry_nueva = len(agent.historial) > n_historial_antes
        entry = agent.historial[-1] if hubo_entry_nueva else {}
        step_results.append(entry)

        estado = "✅" if exit_code == 0 else ("🤔 CANNOT_DO_THIS" if "CANNOT_DO_THIS" in resp or entry.get("command", "").startswith("ERROR") else "❌")
        attempts = entry.get("attempts", 1)
        marca = f"🔁x{attempts}" if attempts > 1 else "   "

        print(f"{step_num:2}. {estado} {marca} [{elapsed:5.1f}s] {user_input[:50]:50}")
        if hubo_entry_nueva:
            print(f"       → {entry.get('command', '(sin comando)')[:80]}")
        else:
            print(f"       → (el agente no ejecutó nada este turno — CANNOT_DO_THIS o similar)")
        if entry.get("files_created"):
            print(f"       ✨ creó: {[os.path.basename(p) for p in entry['files_created']]}")
        if entry.get("files_deleted"):
            print(f"       🗑️ borró: {[os.path.basename(p) for p in entry['files_deleted']]}")
        if agent.last_skill_distilled:
            print(f"       🧠 skill destilada: {agent.last_skill_distilled}")
        if agent.last_consolidated_episode:
            print(f"       🌙 consolidación disparada")
        if agent.last_injected:
            rr = agent.last_recall_results
            fuentes = [k for k in ("skills", "facts", "episodes") if rr.get(k)]
            print(f"       🧠 usó memoria: {fuentes}")

    # ==================== VALIDACIONES DINÁMICAS ====================
    # No comparan contra rutas fijas — usan lo que el agente REALMENTE
    # hizo en cada paso (step_results), capturado arriba.

    print()
    print("=" * 90)
    print("VALIDACIONES (contra lo que el agente hizo de verdad, no un guion)")
    print("=" * 90)

    # 1. ¿El paso 4 creó algo, y el paso 5 borró exactamente eso mismo?
    created_step4 = set(step_results[3].get("files_created", []))
    deleted_step5 = set(step_results[4].get("files_deleted", []))
    ephemeral = created_step4 & deleted_step5
    print(f"\n1. Archivo efímero (creado en paso 4, borrado en paso 5):")
    if ephemeral:
        print(f"   ✅ El agente creó y borró el mismo path: {[os.path.basename(p) for p in ephemeral]}")
    else:
        print(f"   ⚠️  No coincide — paso 4 creó {created_step4}, paso 5 borró {deleted_step5}")
        print(f"       (puede ser que el LLM haya nombrado el archivo distinto a lo esperado,")
        print(f"        o que el paso 5 no haya funcionado como se pidió)")

    # 2. ¿El path efímero quedó filtrado del episodio consolidado?
    print(f"\n2. ¿El archivo efímero quedó FUERA de los episodios? (no debería aparecer)")
    if ephemeral:
        aparece = False
        for ep_path in store.list_episodes():
            with open(ep_path) as f:
                ep = json.load(f)
            for t in ep["turns"]:
                if any(p in ephemeral for p in t.get("files_created", []) + t.get("files_deleted", [])):
                    aparece = True
        print(f"   {'❌ apareció en un episodio (no debería)' if aparece else '✅ correctamente filtrado'}")
    else:
        print("   ⏭️  saltado — no se pudo identificar el path efímero (ver punto 1)")

    # 3. ¿El archivo del paso 2 sigue existiendo y el paso 3 lo modificó (no otro)?
    created_step2 = set(step_results[1].get("files_created", []))
    modified_step3 = set(step_results[2].get("files_modified", []))
    print(f"\n3. Archivo persistente (creado en paso 2, editado en paso 3):")
    if created_step2 & modified_step3:
        target = list(created_step2 & modified_step3)[0]
        print(f"   ✅ Mismo archivo en creación y edición: {os.path.basename(target)}")
        print(f"      Cadena de versiones en content.py:")
        for e in content.get_history(target):
            print(f"        {e['event']:10} seq={e['seq']}")
    else:
        print(f"   ⚠️  No coincide — paso 2 creó {created_step2}, paso 3 modificó {modified_step3}")

    # 4. ¿Se destiló alguna skill nueva en algún punto del guion?
    skills_after = set(store.load_skill_index().keys())
    nuevas_skills = skills_after - skills_before
    print(f"\n4. Skills nuevas destiladas durante la corrida: {nuevas_skills or '(ninguna — el LLM no necesitó reintentos)'}")

    # 5. ¿El paso 12 (recall) encontró algo relacionado al paso 9?
    print(f"\n5. Paso 12 — ¿usó memoria del paso 9 (estructura de documentación)?")
    print(f"   {'✅ SÍ' if agent.last_injected else '❌ NO — no encontró nada relevante'}")
    if agent.last_injected and agent.last_recall_results.get("skills"):
        print(f"      Skill encontrada: {agent.last_recall_results['skills'][0]['name']}")

    # ==================== ESTADO COMPLETO + GC ====================

    print()
    print("=" * 90)
    print("ESTADO COMPLETO DE LA MEMORIA")
    print("=" * 90)

    print("\n--- Buffer sin consolidar ---")
    pending = buffer.read_buffer(agent.session_id)
    print(f"{len(pending)} comando(s): {[e['command'][:40] for e in pending]}")

    print("\n--- Skills (todas, no solo las nuevas) ---")
    for name, meta in store.load_skill_index().items():
        print(f"  {name}: \"{meta['description']}\" (usos={meta['times_used']})")

    print("\n--- Episodios ---")
    for ep_path in store.list_episodes():
        with open(ep_path) as f:
            ep = json.load(f)
        print(f"  {os.path.basename(ep_path)}: {len(ep['turns'])} turno(s)")

    print()
    print("=" * 90)
    print("CORRIENDO sleep.run_maintenance() — Capa 3")
    print("=" * 90)
    gc_result = sleep.run_maintenance()
    print(json.dumps(gc_result, indent=2, ensure_ascii=False))

    if ephemeral:
        print(f"\n--- ¿El blob efímero sobrevivió al GC? ---")
        for p in ephemeral:
            h = content.get_history(p)
            if h:
                print(f"  {os.path.basename(p)}: existe_blob={content.blob_exists(h[-1]['hash'])} "
                      f"({'✅ recolectado' if not content.blob_exists(h[-1]['hash']) else '⚠️ todavía vivo'})")

    print()
    print("=" * 90)
    print("FIN — revisá manualmente cualquier ⚠️ o ❌ de arriba")
    print("=" * 90)


if __name__ == "__main__":
    run()