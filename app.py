#!/usr/bin/env python3
"""
APP.PY - Streamlit App integrada para Hugging Face Spaces

Integra:
  • Agente mejorado (simple_chatbot)
  • Dashboard completo
  • Sin necesidad de backend separado

Uso:
  streamlit run app.py

En HF Spaces:
  - Se abre en puerto 7860
  - No necesita configuración adicional
"""

import streamlit as st
import json
import os
from datetime import datetime
from typing import Dict, List

# set_page_config DEBE ser la primera llamada a Streamlit,
# antes de cualquier st.error, st.session_state, etc.
st.set_page_config(
    page_title="SOMA Agent",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==================== IMPORTS DEL AGENTE ====================

try:
    from simple_chatbot import ImprovedAgent
    AGENT_AVAILABLE = True
except Exception as e:
    AGENT_AVAILABLE = False
    st.error(f"❌ No se pudo cargar el agente: {e}")


# ==================== CONFIGURACIÓN ====================

# CSS personalizado
st.markdown("""
<style>
    .main { padding: 1rem; }
    .stButton>button { width: 100%; }
</style>
""", unsafe_allow_html=True)


# ==================== SESSION STATE ====================

if "agent" not in st.session_state and AGENT_AVAILABLE:
    st.session_state.agent = ImprovedAgent()

if "current_path" not in st.session_state:
    st.session_state.current_path = "/app/workspace"


# ==================== HELPERS DE UI ====================

def render_logs(container, historial: List[Dict], limit: int = 8):
    """
    Dibuja un feed tipo consola con las últimas acciones del agente.
    Se llama siempre (no solo tras un click) para que la fila de logs
    quede poblada al recargar la página.
    """
    with container:
        st.markdown("#### 📋 Logs recientes")
        if not historial:
            st.caption("Sin actividad todavía. Probá una sugerencia o escribí un comando.")
            return

        for h in reversed(historial[-limit:]):
            timestamp = h.get("timestamp", "")
            hora = timestamp.split("T")[1][:8] if "T" in timestamp else "N/A"
            ok = h.get("exit_code", 1) == 0
            icono = "✅" if ok else "❌"
            cmd = h.get("command", "")[:60]

            # Info de intentos y confianza (Etapa 4)
            attempts = h.get("attempts", 1)
            confidence = h.get("confidence", 0)
            extra = ""
            if attempts > 1:
                extra = f" ({attempts} intentos)"
            if confidence > 0:
                extra += f" [{confidence:.0%}]"

            st.text(f"[{hora}] {icono} {cmd}{extra}")

            if h.get("files_created"):
                st.caption(f"   ✨ Creado: {', '.join(h['files_created'])}")
            if h.get("files_deleted"):
                st.caption(f"   🗑️ Eliminado: {', '.join(h['files_deleted'])}")


def render_listing(output: str):
    """
    Muestra el resultado de un 'ls' como una grilla de chips con ícono,
    en vez de un bloque de código plano (más intuitivo, y consistente
    con cómo se ven los archivos en el explorador de la derecha).
    """
    files = [f.strip() for f in output.splitlines() if f.strip()]

    if not files:
        st.caption("📭 La carpeta está vacía")
        return

    cols_per_row = min(4, len(files))
    cols = st.columns(cols_per_row)
    for i, name in enumerate(files):
        with cols[i % cols_per_row]:
            st.markdown(f"📄 `{name}`")


def is_listing_command(command: str) -> bool:
    """Detecta si el comando ejecutado fue un listado tipo 'ls'."""
    if not command:
        return False
    first_word = command.strip().split()[0] if command.strip() else ""
    return first_word == "ls"


# ==================== HEADER ====================

# Título mediano (H2, no el gigante de st.title) + descripción plegada
# para que ocupe poco lugar arriba de todo.
st.markdown("## 🤖 SOMA Agent")

with st.expander("ℹ️ ¿Qué es SOMA Agent?"):
    st.write(
        "SOMA Agent ejecuta comandos Linux en tiempo real a partir de "
        "instrucciones en lenguaje natural. Escribís qué querés hacer "
        "(crear archivos, carpetas, mover cosas, etc.), el agente genera "
        "el comando correspondiente con un LLM y lo corre dentro de "
        "`/app/workspace/`. El resultado y el historial de acciones se "
        "muestran en tiempo real más abajo."
    )

st.markdown("---")

if not AGENT_AVAILABLE:
    st.error("❌ Agente no disponible")
    st.stop()

st.success("✅ Agente conectado y listo")


# ==================== PESTAÑAS ====================

tab1, tab2, tab3, tab4 = st.tabs(["🤖 Agent", "📊 Data Explorer", "🏆 Benchmarks", "🧠 Memoria"])

with tab1:

    # -------- LAYOUT: 2 columnas (prompt | explorador) --------
    col_prompt, col_files = st.columns(2)

    # ---------------------------------------------------------
    # COLUMNA IZQUIERDA: conversación + widgets de comando
    # ---------------------------------------------------------
    with col_prompt:

        # -------- CONVERSACIÓN --------
        # st.chat_message es la primitiva nativa de Streamlit para
        # esto — da el look de chatbot (burbujas alineadas por rol)
        # sin armar HTML a mano. Se arma 100% a partir de
        # agent.historial (que ya tiene user_input Y respuesta guardados
        # por turno) — sin dict separado en session_state: así la
        # respuesta viaja pegada a la entry, y sobrevive intacta a un
        # undo (que hace historial.pop()) sin desincronizarse.
        #
        # Altura fija con scroll propio (no toda la página) — mismo
        # patrón que cualquier chat real, para que el resto de la
        # columna (input, sugerencias) no se mueva de lugar a medida
        # que crece la conversación.
        st.markdown("### 💬 Conversación")

        historial_actual = st.session_state.agent.historial if AGENT_AVAILABLE else []

        with st.container(height=340):
            if not historial_actual:
                st.caption("Sin conversación todavía. Probá una sugerencia o escribí un pedido.")

            for idx, h in enumerate(historial_actual):
                pedido = h.get("user_input", h.get("command", "(sin registro)"))
                with st.chat_message("user"):
                    st.write(pedido)

                with st.chat_message("assistant"):
                    respuesta_turno = h.get(
                        "respuesta",
                        "✅ Listo" if h.get("exit_code") == 0 else "❌ Ocurrió un error",
                    )
                    st.write(respuesta_turno)

                    es_ultimo = idx == len(historial_actual) - 1
                    hay_algo_interesante = bool(es_ultimo and (
                        h.get("exit_code") != 0
                        or getattr(st.session_state.agent, "last_injected", False)
                        or getattr(st.session_state.agent, "last_skill_distilled", None)
                    ))
                    with st.expander("Ver detalle", expanded=hay_algo_interesante):
                        comando = h.get("command", "")
                        salida = h.get("output", "")

                        if h.get("exit_code") == 0 and is_listing_command(comando) and salida:
                            render_listing(salida)
                        else:
                            st.code(comando, language="bash")
                            if salida:
                                st.caption("Output:")
                                st.code(salida[:300], language="bash")

                        if h.get("files_created"):
                            st.caption(f"✨ Creó: {', '.join(h['files_created'])}")
                        if h.get("files_deleted"):
                            st.caption(f"🗑️ Borró: {', '.join(h['files_deleted'])}")

                        # El detalle de memoria (qué recordó/aprendió) solo
                        # existe en vivo para el ÚLTIMO turno — agent.py
                        # guarda last_recall_results/last_skill_distilled
                        # por turno, no por entry histórica.
                        if es_ultimo and getattr(st.session_state.agent, "last_injected", False):
                            rr = st.session_state.agent.last_recall_results
                            if rr.get("skills"):
                                st.info(f"🧠 Usó la skill: {rr['skills'][0]['name']}")
                            for f in rr.get("facts", []):
                                st.info(f"📌 Dato conocido: {f['key']} = {f['value']}")
                            if rr.get("episodes"):
                                st.info(f"📅 Encontró {len(rr['episodes'])} episodio(s) relacionado(s)")
                        if es_ultimo and getattr(st.session_state.agent, "last_skill_distilled", None):
                            st.success(f"🧠 Skill nueva: {st.session_state.agent.last_skill_distilled}")
                        if es_ultimo and getattr(st.session_state.agent, "last_consolidated_episode", None):
                            st.success("🌙 Se disparó la consolidación de memoria")
                        elif not es_ultimo:
                            st.caption("(info de memoria solo disponible para la última respuesta)")

        st.markdown("---")

        pedido_a_ejecutar = None

        # -------- INPUT tipo chat, al final de la columna --------
        chat_prompt = st.chat_input("Escribí un pedido...")
        if chat_prompt:
            pedido_a_ejecutar = chat_prompt

        # -------- SUGERENCIAS: ejecutan directo (quick-reply) --------
        # st.chat_input (más abajo) no admite prefill en esta versión
        # de Streamlit (sin parámetro "value") — a diferencia del
        # text_input viejo, que sí se podía precargar. En vez de eso,
        # las sugerencias mandan el pedido directo, como un quick-reply
        # real de cualquier chat.
        st.caption("💡 Sugerencias (ejecutan directo) — encadenadas: crean un archivo, una carpeta, y después mueven el archivo adentro.")

        SUGGESTIONS = [
            ("📄 Crear archivo", "crea un archivo hola_mundo.txt con contenido hola como estas?"),
            ("📁 Crear carpeta", "crea el arbol de carpetas y sus archivos para una landing page, la carpeta la llamamos landing_svg/"),
            ("➡️ Mover archivo a la carpeta", "mueve hola_mundo.txt a la carpeta carpeta_nueva"),
            ("👁️ Leer archivo de la carpeta", "muestra el contenido de carpeta_nueva/hola_mundo"),
        ]

        sugg_cols = st.columns(2)
        for i, (label, suggested_cmd) in enumerate(SUGGESTIONS):
            with sugg_cols[i % 2]:
                if st.button(label, key=f"sugg_{label}", use_container_width=True):
                    pedido_a_ejecutar = suggested_cmd

        if st.button("↩️ Deshacer último comando", use_container_width=True):
            # Antes mandaba una frase mágica atada a la demo
            # ("devuelve el archivo hola_mundo a su origen"). agent.py
            # ya detecta "deshacer" por regex y lo resuelve directo con
            # undo_module — sin pasar por el LLM, es más rápido y
            # funciona sobre CUALQUIER último comando, no solo el de
            # la demo.
            pedido_a_ejecutar = "deshacer"

    # ---------------------------------------------------------
    # EJECUCIÓN — a propósito ANTES de dibujar el explorador.
    #
    # FIX: antes esto vivía más abajo (en la fila de logs), por lo que
    # la columna derecha se dibujaba con el filesystem VIEJO (de antes
    # del comando) y recién se veía actualizada en el próximo click a
    # otra cosa. Al ejecutar acá, en el mismo rerun que ya sabe si se
    # apretó "Enviar", el explorador de abajo lee el filesystem YA
    # actualizado — reacciona solo, sin recargar la página ni pedir
    # una segunda interacción del usuario.
    # ---------------------------------------------------------
    # Guard contra reejecución: sin esto, el st.rerun() de más abajo
    # puede disparar el mismo pedido de nuevo si el estado de "botón
    # clickeado" no se limpia entre reruns (confirmado con
    # streamlit.testing — loop real, no hipotético: el mismo comando
    # se repitió cientos de veces hasta timeout). Se consume una sola
    # vez: el rerun que sigue a nuestra propia ejecución no vuelve a
    # disparar nada, pero una interacción NUEVA del usuario (otro
    # click, otro mensaje) sí, porque para entonces ya se limpió.
    ya_se_ejecuto_este_ciclo = st.session_state.pop("_pedido_en_curso", False)

    if pedido_a_ejecutar and not ya_se_ejecuto_este_ciclo:
        st.session_state["_pedido_en_curso"] = True
        # st.spinner = feedback de carga real: se muestra mientras la
        # llamada (bloqueante) al LLM + ejecución del comando está en
        # curso, y desaparece sola al terminar.
        with st.spinner("🔄 Ejecutando (reintenta automáticamente si falla)..."):
            st.session_state.agent.execute_command(pedido_a_ejecutar)

        # El rerun redibuja todo (conversación, explorador, logs) con
        # el historial actualizado — el resultado del comando ya quedó
        # en agent.historial, que es lo único que el resto de la
        # columna necesita leer.
        st.rerun()

    # ---------------------------------------------------------
    # COLUMNA DERECHA: explorador de archivos/carpetas
    # (se dibuja DESPUÉS de la ejecución de arriba → ya ve los
    # archivos/carpetas nuevos o movidos en este mismo rerun)
    # ---------------------------------------------------------
    with col_files:
        st.markdown("### 📁 Explorador")

        path_col, back_col = st.columns([4, 1])
        with path_col:
            st.write(f"**Ruta:** `{st.session_state.current_path}`")
        with back_col:
            if st.button("↩️ Atrás"):
                parent = os.path.dirname(st.session_state.current_path)
                if parent != st.session_state.current_path:
                    st.session_state.current_path = parent
                    st.rerun()

        try:
            items = sorted(os.listdir(st.session_state.current_path))
            items = [i for i in items if not i.startswith(".soma_")]

            if not items:
                st.caption("Carpeta vacía")

            for item in items:
                item_path = os.path.join(st.session_state.current_path, item)
                item_col, action_col = st.columns([4, 1])

                with item_col:
                    if os.path.isdir(item_path):
                        st.write(f"📁 **{item}/**")
                    else:
                        size_kb = os.path.getsize(item_path) / 1024
                        st.write(f"📄 `{item}` ({size_kb:.1f}KB)")

                with action_col:
                    if os.path.isdir(item_path):
                        if st.button("📂", key=f"open_{item_path}"):
                            st.session_state.current_path = item_path
                            st.rerun()
                    else:
                        if st.button("👁️", key=f"view_{item_path}"):
                            try:
                                with open(item_path, 'r', encoding='utf-8', errors='ignore') as f:
                                    content = f.read(5000)
                                # Usar un contenedor con scroll vertical y word-wrap
                                # en vez de st.code (que fuerza scroll horizontal
                                # con líneas largas y queda muy angosto en la columna).
                                st.markdown(
                                    f'<div style="background:#1e1e1e; color:#d4d4d4; '
                                    f'padding:12px; border-radius:6px; '
                                    f'max-height:400px; overflow-y:auto; '
                                    f'white-space:pre-wrap; word-wrap:break-word; '
                                    f'font-family:monospace; font-size:13px;">'
                                    f'{content}</div>',
                                    unsafe_allow_html=True
                                )
                            except Exception:
                                st.error("No se pudo leer el archivo")

        except PermissionError:
            st.error("Permiso denegado")
        except Exception as e:
            st.error(f"Error: {e}")

    # ---------------------------------------------------------
    # FILA INFERIOR (ancho completo): logs
    # ---------------------------------------------------------
    st.divider()

    # El feed de logs se dibuja siempre con el historial actual del agente
    # (que ya incluye la acción recién ejecutada, si hubo una en este rerun).
    logs_container = st.container()
    render_logs(logs_container, st.session_state.agent.historial)


# ==================== PESTAÑA 2: DATA EXPLORER ====================

with tab2:
    st.subheader("Data Explorer")

    # Buscar archivos de datos
    data_files = []
    data_exts = ['.json', '.csv', '.jsonl']

    try:
        for root, dirs, files in os.walk("/app/workspace"):
            for file in files:
                if os.path.splitext(file)[1].lower() in data_exts:
                    filepath = os.path.join(root, file)
                    data_files.append({
                        "name": file,
                        "path": filepath,
                        "size": os.path.getsize(filepath),
                        "type": os.path.splitext(file)[1][1:].upper()
                    })
    except Exception:
        pass

    if data_files:
        # Tabla
        files_table = []
        for f in data_files:
            size_kb = f.get("size", 0) / 1024
            files_table.append({
                "Nombre": f["name"],
                "Tipo": f["type"],
                "Tamaño": f"{size_kb:.1f}KB"
            })

        st.dataframe(files_table, use_container_width=True)

        # Selector
        st.write("---")
        st.write("### 🔍 Inspector")

        selected = st.selectbox(
            "Selecciona un archivo:",
            options=[f["name"] for f in data_files]
        )

        if selected:
            file_obj = next(f for f in data_files if f["name"] == selected)

            # Métricas
            col1, col2, col3, col4 = st.columns(4)

            with col1:
                st.metric("Tipo", file_obj["type"])

            with col2:
                st.metric("Tamaño", f"{file_obj['size']/1024:.1f}KB")

            # Contenido
            try:
                with open(file_obj["path"], 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read(2000)

                if file_obj["type"] == "JSON":
                    st.json(json.loads(content[:500] + "}"))
                else:
                    st.code(content, language="text")

            except Exception as e:
                st.error(f"Error: {e}")

    else:
        st.info("No hay archivos de datos (.json, .csv, .jsonl) en /app/workspace/")


# ==================== PESTAÑA 3: BENCHMARKS ====================

with tab3:
    st.subheader("🏆 Benchmark Results")

    # Cargar datos
    RUNS_DIR = os.path.join(os.path.dirname("/app/workspace"), "data", "runs")
    benchmark_runs = []

    if os.path.isdir(RUNS_DIR):
        for fname in sorted(os.listdir(RUNS_DIR)):
            if fname.endswith(".json"):
                try:
                    with open(os.path.join(RUNS_DIR, fname), "r") as f:
                        benchmark_runs.append(json.load(f))
                except Exception:
                    pass

    if not benchmark_runs:
        st.info(
            "No hay corridas de benchmark todavía. "
            "Corré desde consola:\n\n"
            "`docker-compose run soma-agent python -m soma.benchmark run --model qwen2.5:7b`"
        )
    else:
        # Agrupar por modelo
        from collections import defaultdict
        runs_by_model = defaultdict(list)
        for run in benchmark_runs:
            runs_by_model[run.get("model", "unknown")].append(run)

        models = sorted(runs_by_model.keys())
        total_runs = len(benchmark_runs)

        st.caption(f"{total_runs} corridas de {len(models)} modelo(s)")

        # ──── MÉTRICAS PRINCIPALES (cards) ────

        def model_avg(model, key):
            vals = [r.get("summary", {}).get(key, 0) for r in runs_by_model[model]]
            return sum(vals) / len(vals) if vals else 0

        best_model = max(models, key=lambda m: model_avg(m, "pass_rate"))
        best_rate = model_avg(best_model, "pass_rate")

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("🏆 Mejor modelo", best_model)
        c2.metric("✅ Pass Rate", f"{best_rate:.0%}")
        c3.metric("📊 Modelos", len(models))
        c4.metric("🔄 Corridas", total_runs)

        st.markdown("---")

        # ──── TABLA COMPARATIVA ────

        st.markdown("### Comparación entre modelos")

        comparison_data = []
        for model in models:
            runs = runs_by_model[model]
            pass_rates = [r["summary"]["pass_rate"] for r in runs]
            attempts = [r["summary"]["avg_attempts"] for r in runs]
            confidences = [r["summary"]["avg_confidence"] for r in runs]
            times = [r["summary"]["avg_time_per_task"] for r in runs]

            avg_pr = sum(pass_rates) / len(pass_rates)
            std_pr = (sum((x - avg_pr)**2 for x in pass_rates) / len(pass_rates)) ** 0.5 if len(pass_rates) > 1 else 0

            comparison_data.append({
                "Modelo": model,
                "Pass Rate": f"{avg_pr:.0%}",
                "σ": f"±{std_pr:.1%}",
                "Attempts": f"{sum(attempts)/len(attempts):.1f}",
                "Confidence": f"{sum(confidences)/len(confidences):.0%}",
                "Time/Task": f"{sum(times)/len(times):.1f}s",
                "Runs": len(runs),
            })

        st.dataframe(comparison_data, use_container_width=True, hide_index=True)

        # ──── GRÁFICO POR CATEGORÍA ────

        st.markdown("### Por categoría")

        # Recopilar categorías de todas las corridas
        all_categories = set()
        for run in benchmark_runs:
            all_categories.update(run.get("summary", {}).get("by_category", {}).keys())

        cat_data = []
        for cat in sorted(all_categories):
            row = {"Categoría": cat}
            for model in models:
                rates = []
                for run in runs_by_model[model]:
                    cat_info = run.get("summary", {}).get("by_category", {}).get(cat, {})
                    if "pass_rate" in cat_info:
                        rates.append(cat_info["pass_rate"])
                row[model] = f"{sum(rates)/len(rates):.0%}" if rates else "—"
            cat_data.append(row)

        st.dataframe(cat_data, use_container_width=True, hide_index=True)

        # ──── GRÁFICO POR DIFICULTAD ────

        st.markdown("### Por dificultad")

        all_diffs = set()
        for run in benchmark_runs:
            all_diffs.update(run.get("summary", {}).get("by_difficulty", {}).keys())

        diff_data = []
        for diff in ["basic", "intermediate", "advanced"]:
            if diff not in all_diffs:
                continue
            row = {"Dificultad": diff}
            for model in models:
                rates = []
                for run in runs_by_model[model]:
                    diff_info = run.get("summary", {}).get("by_difficulty", {}).get(diff, {})
                    if "pass_rate" in diff_info:
                        rates.append(diff_info["pass_rate"])
                row[model] = f"{sum(rates)/len(rates):.0%}" if rates else "—"
            diff_data.append(row)

        st.dataframe(diff_data, use_container_width=True, hide_index=True)

        # ──── TAREAS QUE MÁS FALLAN ────

        st.markdown("### Tareas que más fallan")

        failure_counts = defaultdict(lambda: {"count": 0, "goal": "", "total": 0})
        for run in benchmark_runs:
            for f in run.get("summary", {}).get("failures", []):
                tid = f["id"]
                failure_counts[tid]["count"] += 1
                failure_counts[tid]["goal"] = f.get("goal", "")
                failure_counts[tid]["total"] = total_runs

        if failure_counts:
            failure_list = sorted(failure_counts.items(), key=lambda x: -x[1]["count"])
            failure_data = []
            for tid, info in failure_list[:10]:
                pct = info["count"] / total_runs * 100
                failure_data.append({
                    "Tarea": tid,
                    "Descripción": info["goal"][:50],
                    "Fallos": f"{info['count']}/{total_runs}",
                    "% Fallo": f"{pct:.0f}%",
                })
            st.dataframe(failure_data, use_container_width=True, hide_index=True)
        else:
            st.success("🎉 Ninguna tarea falló en ninguna corrida")

        # ──── SPECIFICATION GAMING ────

        st.markdown("### 🎭 Specification Gaming")

        gaming_counts = defaultdict(lambda: {"count": 0, "goal": "", "command": ""})
        for run in benchmark_runs:
            for g in run.get("summary", {}).get("gaming_cases", []):
                tid = g["id"]
                gaming_counts[tid]["count"] += 1
                gaming_counts[tid]["goal"] = g.get("goal", "")
                gaming_counts[tid]["command"] = g.get("command", "")

        if gaming_counts:
            st.warning(f"Se detectaron {len(gaming_counts)} tarea(s) donde el agente tomó un atajo")
            gaming_data = []
            for tid, info in sorted(gaming_counts.items(), key=lambda x: -x[1]["count"]):
                gaming_data.append({
                    "Tarea": tid,
                    "Descripción": info["goal"][:50],
                    "Comando usado": info["command"][:50],
                    "Veces detectado": f"{info['count']}/{total_runs}",
                })
            st.dataframe(gaming_data, use_container_width=True, hide_index=True)
        else:
            st.success("🎉 No se detectó specification gaming en ninguna corrida")

        # ──── HISTORIAL DE CORRIDAS ────

        with st.expander("📋 Historial de corridas"):
            for run in reversed(benchmark_runs):
                ts = run.get("timestamp", "?")[:19]
                model = run.get("model", "?")
                s = run.get("summary", {})
                rate = s.get("pass_rate", 0)
                passed = s.get("passed", 0)
                total = s.get("total", 0)
                time_s = s.get("total_time", 0)

                icon = "🏆" if rate >= 0.9 else "✅" if rate >= 0.7 else "⚠️"
                st.text(f"{icon} {ts}  {model:15s}  {rate:.0%} ({passed}/{total})  {time_s:.0f}s")

        # ──── DETALLE DE UNA CORRIDA ────

        with st.expander("🔍 Detalle de una corrida"):
            run_options = [
                f"{r.get('timestamp', '?')[:19]} — {r.get('model', '?')} — {r.get('summary', {}).get('pass_rate', 0):.0%}"
                for r in benchmark_runs
            ]
            selected_idx = st.selectbox("Seleccionar corrida:", range(len(run_options)), format_func=lambda i: run_options[i])

            if selected_idx is not None:
                selected_run = benchmark_runs[selected_idx]

                for task in selected_run.get("tasks", []):
                    icon = "✅" if task["status"] == "pass" else "❌"
                    attempts = task.get("attempts", 1)
                    conf = task.get("confidence", 0)
                    time_t = task.get("time_seconds", 0)
                    extra = f" ({attempts} intentos)" if attempts > 1 else ""

                    st.text(f"{icon} {task['id']} {task['goal'][:45]:45s} {conf:.0%} {time_t:.1f}s{extra}")


# ==================== PESTAÑA 4: MEMORIA ====================
# soma/memory/ — R2-N1. Panel de solo lectura: qué sabe el agente hoy
# (skills destiladas, facts, episodios) y el estado del buffer de la
# sesión actual (Capa 1, todavía sin consolidar).

with tab4:
    st.subheader("🧠 Memoria del agente")

    from soma.memory import store as mem_store
    from soma.memory import buffer as mem_buffer

    st.caption(
        "Todo lo de acá es de solo lectura — se llena solo a medida que "
        "usás el agente en la pestaña 🤖 Agent. No hay nada para tocar acá."
    )

    # -------- Skills --------
    st.markdown("### 🛠️ Skills aprendidas")
    st.caption(
        "Se destilan solas cuando un pedido necesitó más de un intento "
        "y terminó saliendo bien (ver DESIGN.md, maybe_distill_skill)."
    )
    skills_index = mem_store.load_skill_index()
    if skills_index:
        skills_table = [
            {
                "Nombre": name,
                "Descripción": meta.get("description", ""),
                "Comando": meta.get("source_command", ""),
                "Usos": meta.get("times_used", 0),
            }
            for name, meta in skills_index.items()
        ]
        st.dataframe(skills_table, use_container_width=True)
    else:
        st.caption("Todavía no se destiló ninguna skill en esta memoria.")

    st.divider()

    # -------- Facts --------
    st.markdown("### 📌 Datos conocidos (facts)")
    categories = mem_store.list_fact_categories()
    if categories:
        for cat in categories:
            facts = mem_store.load_facts(cat)
            st.write(f"**{cat}**")
            st.json(facts)
    else:
        st.caption("Todavía no hay facts guardados.")

    st.divider()

    # -------- Episodios --------
    st.markdown("### 📅 Episodios guardados")
    st.caption(
        "Cada uno es una sesión ya consolidada (Capa 2) — los archivos "
        "efímeros y las consultas puras ya quedaron filtrados."
    )
    episodios = mem_store.list_episodes()
    st.metric("Total de episodios", len(episodios))
    if episodios:
        with st.expander("Ver lista de episodios"):
            for ep_path in reversed(episodios[-20:]):
                rel = ep_path.replace(mem_store.EPISODES_DIR + os.sep, "")
                st.text(rel)

    st.divider()

    # -------- Buffer de la sesión actual --------
    st.markdown("### 📥 Buffer sin consolidar (sesión actual)")
    pending = mem_buffer.read_buffer(st.session_state.agent.session_id)
    col_a, col_b = st.columns(2)
    with col_a:
        st.metric("Comandos pendientes de consolidar", len(pending))
    with col_b:
        st.metric("Umbral de consolidación", f"{mem_buffer.CONSOLIDATION_EVERY_N_COMMANDS} cmds / {mem_buffer.CONSOLIDATION_EVERY_N_SECONDS}s")
    if pending:
        with st.expander("Ver comandos en el buffer"):
            for e in pending:
                st.text(f"[{e.get('timestamp', '')[11:19]}] {e.get('command', '')}")


# ==================== FOOTER ====================

st.markdown("---")
st.markdown("""
<div style="text-align: center; font-size: 12px; color: gray;">
    🤖 SOMA Agent v1.0 | Streamlit
</div>
""", unsafe_allow_html=True)