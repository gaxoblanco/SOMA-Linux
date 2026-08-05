"""
soma/agent.py — Clase ImprovedAgent (orquestador).

Coordina los módulos (llm, executor, filesystem, undo, validators,
stats) sin contener lógica propia. Cada responsabilidad vive en su
módulo correspondiente.
"""

import os
import re
import logging
from datetime import datetime
from typing import Tuple

from soma import config
from soma import llm
from soma import executor
from soma import filesystem
from soma import verifier
from soma import undo as undo_module
from soma import validators
from soma import stats
from soma.memory import buffer as memory_buffer
from soma.memory import consolidate as memory_consolidate
from soma.memory import store as memory_store
from soma.memory import recall as memory_recall
from soma.memory import inject as memory_inject
from soma.memory import content as memory_content

logger = logging.getLogger(__name__)


class ImprovedAgent:
    """Agente con historial, undo y operaciones avanzadas."""

    def __init__(self):
        self.historial = []
        self.workspace = config.WORKSPACE
        self._last_known_state = {}  # Para diffs entre comandos
        self.carpeta_activa = None  # última carpeta de primer nivel creada — ver DESIGN.md

        # Identificador de sesión para el buffer de memoria (Capa 1).
        # Una sesión = una vida del proceso; se cierra si el proceso
        # muere sin consolidar, el buffer sobrevive en disco para la
        # próxima consolidación (no se pierde, solo queda pendiente).
        self.session_id = datetime.now().strftime("session_%Y%m%d_%H%M%S")

        # Última actividad de memoria — se pisa en cada execute_command,
        # existe para que la UI (app.py) pueda mostrar en vivo qué
        # recordó/aprendió el agente sin tener que leer disco por turno.
        self.last_recall_results = {}
        self.last_injected = False
        self.last_window_injected = False
        self.last_skill_distilled = None
        self.last_consolidated_episode = None
        self.last_facts_extracted = []
        self.last_reportes_detectados = []

        os.makedirs(self.workspace, exist_ok=True)
        config.log_config()

    # ==================== COMMAND EXECUTION ====================

    def execute_command(self, user_input: str) -> Tuple[str, int, str]:
        """
        Flujo principal con iteración (Etapa 3 del Plan A).

        Si la verificación determinista falla y quedan reintentos,
        el agente vuelve a pedirle al LLM un comando distinto,
        inyectando el error anterior como contexto. Inspirado en
        core/linux_agent.py (mitigación A7), adaptado al chatbot.

        Returns:
            (respuesta_natural, exit_code, output_crudo)
        """
        from soma.prompts import build_retry_prompt

        # Detectar pedidos de deshacer en lenguaje natural.
        # Usamos regex con \b (word boundary) para evitar falsos positivos
        # como "mundo" matcheando "undo" o "recuperación" matcheando "recupera".
        undo_patterns = [
            r"\bdeshacer\b", r"\bdeshace\b", r"\bdeshacé\b",
            r"\bundo\b",
            r"\brevertir\b", r"\brevertí\b",
            r"\brecupera\b", r"\brestaurá\b", r"\brestaura\b",
            r"\bdevuelve\b", r"\bdevolvé\b",
        ]
        text_lower = user_input.lower()
        is_undo = any(re.search(p, text_lower) for p in undo_patterns)
        if is_undo:
            try:
                msg = self.undo_last()
            except Exception as e:
                msg = f"❌ Error al deshacer: {e}"
            return msg, 0, ""

        max_attempts = config.MAX_RETRIES
        previous_attempts = []

        # ==================== REPORTES DE INCONSISTENCIA (chequeo temprano) ====================
        # Se chequea ACÁ, ANTES de que corra nada más — es crítico que
        # sea temprano: el mecanismo de diffs de este turno (antes/
        # después del comando, más abajo) recalcula antes_state/
        # after_state comparando el filesystem COMPLETO, y si una
        # edición externa pasó entre el turno anterior y este, ese
        # diff la "legitima" silenciosamente como si fuera parte del
        # comando de ESTE turno — actualizando el hash de content.py
        # a la nueva realidad antes de que cualquier chequeo tardío
        # llegue a comparar. Bug real encontrado testeando: un chequeo
        # después del comando nunca encontraba nada, aunque hubiera
        # una edición externa real entre medio.
        #
        # Solo mira "mencionado en el pedido" acá (el comando todavía
        # no existe) — es la heurística que de verdad importa: si el
        # usuario está por trabajar con un archivo, es porque lo
        # nombra en el pedido. Ver DESIGN.md, "Reportes de
        # inconsistencia".
        self.last_reportes_detectados = self._check_reportes_mencionados(user_input)

        # ==================== MEMORIA: recall antes de generar ====================
        # Solo en el primer intento — si falla la verificación y hay
        # reintentos, build_retry_prompt() toma la posta con el user_input
        # original (no se re-consulta memoria en el retry loop: sería una
        # segunda variable a medir y no corresponde a R2-N1, ver DESIGN.md).
        #
        # La QUERY de búsqueda combina el pedido actual con la ventana
        # de turnos recientes (no solo el pedido solo) — si el pedido
        # es corto/ambiguo ("agregale un poco más"), las palabras de
        # los turnos previos (ej. "landing_svg") ayudan a que
        # recall.search() encuentre memoria relevante que el pedido
        # solo no alcanzaría a matchear. Sin gate (a diferencia de la
        # ventana de abajo): ampliar la búsqueda no arriesga confundir
        # al modelo — el resultado pasa por inject.py, que ya lo
        # formatea con un rótulo claro separado del pedido real.
        recall_query = self._build_recall_query(user_input, config.CONTEXT_WINDOW_TURNS)
        recall_results = memory_recall.search(recall_query)

        # ==================== ARMADO DEL PROMPT — UN SOLO LUGAR ====================
        # BUG real encontrado en producción con Ollama: antes,
        # inject.build_context() ya devolvía un texto terminado en
        # "Solicitud actual: X", y este bloque volvía a envolver ESE
        # resultado dentro de su propio "Pedido actual: ...". Quedaban
        # DOS etiquetas de "esto es lo que se pidió" anidadas, con el
        # pedido real enterrado en el medio de un bloque larguísimo —
        # el modelo terminaba ignorando la directiva de carpeta activa
        # no porque la ventana no funcionara, sino porque el prompt
        # entero quedaba confuso. Ahora se arman todas las piezas de
        # contexto por separado y se pega el pedido LIMPIO una sola
        # vez, al final, sea cual sea la combinación de piezas activas.
        partes_contexto = []

        if memory_recall.has_results(recall_results):
            contexto_memoria = memory_inject.build_context(recall_results)
            if contexto_memoria:
                partes_contexto.append(contexto_memoria)

        # ==================== VENTANA DE CONTEXTO CONVERSACIONAL ====================
        # Reemplaza el "contexto de último turno" (que solo mostraba
        # nombres de archivo de UN turno atrás). Ahora es una
        # mini-transcripción de los últimos N turnos reales — incluye
        # turnos conversacionales, que desde el paso 1 (ver
        # consolidate.py, kind="conversacion") ya no desaparecen sin
        # dejar rastro.
        #
        # Dos motivos para inyectar, encontrados los dos en producción:
        #   1. Pronombre ("borralo, ya no lo necesito") generaba
        #      "rm -r WORKSPACE/*" — sin pista de qué archivo, el
        #      modelo optaba por un wildcard que "seguro" cubre todo.
        #   2. Continuidad sin pronombre ("ahora creá el index.html"
        #      después de crear landing_svg/) — el archivo apareció en
        #      la raíz del workspace, no dentro de la carpeta recién
        #      creada.
        #
        # SOLO se inyecta si el pedido tiene pronombre O es una acción
        # de ESCRITURA (no una consulta) — mismo gate ya probado:
        # inyectar siempre en TODO pedido metía contexto irrelevante en
        # consultas simples y generó una regresión real (CANNOT_DO_THIS
        # en un "lista los archivos de blog" que antes funcionaba).
        pronombre_referencial = re.search(
            r"\b(?:borr|elimin|sac|quit|edit|modific|copi|mov|renombr)\w*(?:lo|la)\b"
            r"|\b(?:esto|eso|aquello|ese|esa|esos|esas)\b",
            user_input.lower(),
        )
        es_consulta = re.match(
            r"^\s*(?:lista|list[aá]|muestr[ao]|mostrame|ver|cat|busc[aá]|encontr[aá]|grep|find)\b",
            user_input.lower(),
        )
        necesita_contexto = pronombre_referencial or not es_consulta

        ventana_texto = ""
        hubo_ventana_o_directiva = False
        if necesita_contexto:
            ventana_texto = self._build_conversation_window(config.CONTEXT_WINDOW_TURNS)
            if ventana_texto:
                partes_contexto.append(ventana_texto)
                hubo_ventana_o_directiva = True

            # Directiva explícita, no solo mención de pasada en la
            # ventana — encontrado en producción: el modelo VEÍA
            # "landing_svg" en la transcripción y lo ignoró igual al
            # crear index.html en la raíz. Mostrar historia no alcanza,
            # hace falta una instrucción imperativa. Se verifica que la
            # carpeta siga existiendo (self-healing si se deshizo el
            # comando que la creó — undo.py no sincroniza carpeta_activa
            # explícitamente, esto lo cubre igual).
            if self.carpeta_activa and os.path.isdir(os.path.join(self.workspace, self.carpeta_activa)):
                partes_contexto.append(
                    f"Carpeta de trabajo activa: '{self.carpeta_activa}/'. Si el pedido "
                    f"no especifica otra ubicación, los archivos y carpetas nuevos van "
                    f"DENTRO de '{self.carpeta_activa}/', no en la raíz del workspace."
                )
                hubo_ventana_o_directiva = True

        if partes_contexto:
            prompt_for_llm = "\n\n".join(partes_contexto) + f"\n\nPedido actual: {user_input}"
        else:
            prompt_for_llm = user_input

        # Se resetean acá (no al final) para que si algo de abajo
        # lanza una excepción, la UI no muestre memoria de un turno
        # anterior como si fuera de este.
        self.last_recall_results = recall_results
        self.last_injected = memory_recall.has_results(recall_results)
        self.last_window_injected = hubo_ventana_o_directiva
        self.last_skill_distilled = None
        self.last_consolidated_episode = None
        self.last_facts_extracted = []

        # Variables que sobreviven al loop (resultado final)
        command = ""
        output = ""
        exit_code = 1
        verification = {"verified": False, "confidence": 0}

        # NOTA: ya no hay backup preventivo del workspace acá. Antes
        # (undo.py viejo) se copiaba TODO antes de cada comando, sin
        # importar si iba a tocar algo. Ahora content.py graba cada
        # versión en el momento en que el diff la detecta, más abajo
        # — undo.py consulta esa cadena en vez de una copia aparte.

        for attempt in range(1, max_attempts + 1):

            # 1. Generar comando con el LLM
            command = llm.call_llm(prompt_for_llm)

            contexto_extra = " [+contexto]" if prompt_for_llm != user_input else ""
            logger.info(
                f"📝 Intento {attempt}/{max_attempts} | "
                f"Pedido: {user_input!r}{contexto_extra} → LLM: {command!r}"
            )
            if attempt == 1 and prompt_for_llm != user_input:
                # Solo en el 1er intento — en reintentos prompt_for_llm
                # pasa a ser build_retry_prompt(), que es otra cosa
                # (no la ventana/contexto de memoria).
                logger.info(f"   📄 Prompt completo enviado al LLM: {prompt_for_llm!r}")

            # Validaciones tempranas (no reintentar, son errores del LLM)
            if command.startswith("ERROR"):
                return f"❌ {command}", 1, ""

            if command == "CANNOT_DO_THIS":
                respuesta_no_entendido = (
                    "🤔 No entendí ese pedido, o todavía no tengo esa capacidad. "
                    "Probá con algo más específico (ej: 'crea archivo.txt', 'borra carpeta')."
                )
                # Entry liviana — sin command/files_*, porque no se
                # ejecutó nada. Antes esta rama cortaba acá sin dejar
                # NINGÚN rastro (ni en self.historial ni en memoria):
                # un turno puramente conversacional desaparecía por
                # completo. Ahora se registra igual que cualquier otro
                # turno, marcado kind="conversacion" — consolidate.py
                # (Capa 2) lo va a preservar aunque no toque archivos.
                entry = {
                    "timestamp": datetime.now().isoformat(),
                    "user_input": user_input,
                    "respuesta": respuesta_no_entendido,
                    "kind": "conversacion",
                    "command": None,
                    "result": "❌",
                    "exit_code": 1,
                    "attempts": attempt,
                    "confidence": 0,
                    "files_created": [],
                    "files_modified": [],
                    "files_deleted": [],
                    "cwd": self.workspace,
                    "output": "",
                }
                self.historial.append(entry)
                memory_buffer.append_entry(self.session_id, entry)
                self.last_consolidated_episode = memory_consolidate.maybe_consolidate(self.session_id)

                # Extracción de facts (paso 4, Opción A determinista) —
                # se evalúa acá también: "mi proyecto se llama X" puede
                # aparecer en un pedido que el LLM no supo convertir en
                # comando.
                for candidato in memory_store.maybe_extract_facts(user_input):
                    memory_store.save_fact(candidato["category"], candidato["key"], candidato["value"])
                    self.last_facts_extracted.append(candidato)

                if self.last_reportes_detectados:
                    avisos = "; ".join(
                        f"`{os.path.basename(r['path'])}` ({r['tipo'].replace('_', ' ')})"
                        for r in self.last_reportes_detectados
                    )
                    respuesta_no_entendido += (
                        f"\n\n⚠️ De paso, encontré una inconsistencia entre lo que la "
                        f"memoria recuerda y el estado real del archivo: {avisos}. "
                        f"{self.last_reportes_detectados[0]['detalle']}"
                    )
                    entry["respuesta"] = respuesta_no_entendido

                return respuesta_no_entendido, 1, ""

            if not command.strip():
                return "❌ El LLM devolvió una respuesta vacía (no se ejecutó nada).", 1, ""

            # 2. Ejecutar comando (con validación de seguridad, Etapa 1)
            output, exit_code, comando_ejecutado = executor.run_command(command, self.carpeta_activa)

            # A partir de acá, "command" pasa a ser el que REALMENTE
            # corrió (post parse_llm_output + resolve_relative_paths),
            # no el texto crudo del LLM — el log de "→ LLM: ..." de
            # arriba ya mostró el crudo, que es lo que corresponde ahí.
            # Sin este reemplazo, self.historial (y por lo tanto
            # episodios/memoria) quedaba con el comando VIEJO aunque
            # el archivo se hubiera creado en el lugar corregido —
            # encontrado al testear resolve_relative_paths.
            command = comando_ejecutado

            logger.info(f"📋 Resultado | exit_code={exit_code} | output={output[:200]!r}")

            # 3. Verificar resultado (Etapa 2)
            verification = verifier.verify(user_input, command)

            # 4. ¿Se completó?
            if exit_code == 0 and verification["verified"]:
                if attempt > 1:
                    logger.info(f"✅ Verificado en intento {attempt}/{max_attempts}")
                break

            # 5. No se completó — preparar reintento
            error_info = {
                "command": command,
                "output": output[:200],
                "error": (
                    f"exit_code={exit_code}"
                    if exit_code != 0
                    else "El comando corrió pero la verificación falló"
                )
            }
            previous_attempts.append(error_info)

            if attempt < max_attempts:
                logger.info(
                    f"🔄 Verificación falló, reintentando "
                    f"({attempt}/{max_attempts})..."
                )
                prompt_for_llm = build_retry_prompt(user_input, previous_attempts)
            else:
                logger.warning(
                    f"⚠️ Máximo de intentos alcanzado ({max_attempts})"
                )

        # --- Después del loop: registrar y responder ---

        # Fotografiar filesystem (para historial y undo)
        after_state = filesystem.get_state()
        before_state = self._last_known_state if hasattr(self, '_last_known_state') else {}

        # Actualizar estado conocido para el próximo comando
        self._last_known_state = after_state

        files_created = filesystem.diff_created(before_state, after_state)
        files_modified = filesystem.diff_modified(before_state, after_state)
        files_deleted = filesystem.diff_deleted(before_state, after_state)

        # ==================== CARPETA DE TRABAJO ACTIVA ====================
        # "El último proyecto que arrancaste, gana" — regla determinista:
        # se actualiza cuando el comando crea una carpeta de PRIMER NIVEL
        # nueva (directamente bajo el workspace, ej. "landing_svg", no
        # "landing_svg/images"). Se usa más abajo para inyectar una
        # instrucción DIRECTIVA, no solo mencionar el nombre de pasada
        # en la ventana de contexto — encontrado en producción: el
        # modelo VEÍA "landing_svg" en la transcripción de turnos
        # previos y lo ignoró igual al crear index.html en la raíz.
        # Mostrar historia no es lo mismo que dar una instrucción.
        for path in files_created:
            if after_state.get(path, {}).get("type") != "dir":
                continue
            rel = os.path.relpath(path, self.workspace)
            if "/" not in rel and "\\" not in rel:
                self.carpeta_activa = rel
                logger.info(f"📁 Carpeta de trabajo activa: {rel}")

        # ==================== CONTENIDO (soma/memory/content.py) ====================
        # Plomería que content.py necesita: leer los bytes reales de
        # cada archivo tocado (no solo el path) y alimentar la cadena
        # de versiones. Se filtra por type=="file" usando
        # before_state/after_state (ya calculados arriba, sin volver
        # a golpear el filesystem) — content.py no trackea
        # directorios, no tienen contenido que guardar.
        #
        # IMPORTANTE: se reutiliza el mismo timestamp para la entry del
        # historial y para los eventos de content.py (no dos llamadas
        # separadas a datetime.now()) — undo.py lo necesita para poder
        # identificar sin ambigüedad "el evento que ESTE comando
        # generó" y revertir exactamente ese, no otro.
        _event_ts = datetime.now().isoformat()

        for path in files_created + files_modified:
            if after_state.get(path, {}).get("type") != "file":
                continue
            try:
                with open(path, "rb") as f:
                    file_bytes = f.read()
            except Exception as e:
                logger.warning(f"No se pudo leer {path} para content.py: {e}")
                continue
            event_type = "created" if path in files_created else "modified"
            memory_content.record_event(path, file_bytes, event_type, _event_ts)

        for path in files_deleted:
            if before_state.get(path, {}).get("type") != "file":
                continue
            memory_content.record_event(path, None, "deleted", _event_ts)

        # Registrar en historial
        attempts_used = len(previous_attempts) + (1 if verification["verified"] else 0)
        entry = {
            "timestamp": _event_ts,
            "user_input": user_input,  # pedido original — sin esto, recall.search_episodes()
                                        # (grep sobre el episodio crudo) solo matchea contra el
                                        # comando bash, nunca contra las palabras del usuario
            "kind": "accion" if (files_created or files_modified or files_deleted) else "consulta",
            "command": command,
            "result": "✅" if exit_code == 0 and verification["verified"] else "❌",
            "exit_code": exit_code,
            "attempts": min(attempt, max_attempts),
            "confidence": verification.get("confidence", 0),
            "files_created": files_created,
            "files_modified": files_modified,
            "files_deleted": files_deleted,
            "cwd": self.workspace,
            "output": output[:config.MAX_OUTPUT_LENGTH]
        }

        self.historial.append(entry)

        # ==================== MEMORIA (Capas 1-2) ====================
        # Se apendea SIEMPRE (éxito o fallo) — es consolidate.py quien
        # decide después qué de esto vale la pena persistir. Ver
        # soma/memory/DESIGN.md.
        memory_buffer.append_entry(self.session_id, entry)
        self.last_consolidated_episode = memory_consolidate.maybe_consolidate(self.session_id)

        # Destilación de skills: regla determinista evaluada por turno,
        # independiente de si el comando sobrevive la consolidación
        # (una consulta que costó reintentos no deja episodio, pero sí
        # puede dejar skill).
        skill_candidate = memory_store.maybe_distill_skill(entry)
        if skill_candidate:
            self.last_skill_distilled = self._distill_skill(user_input, skill_candidate)

        # Extracción de facts (paso 4, Opción A determinista — ver
        # DESIGN.md, "Extracción de facts desde la conversación").
        for candidato in memory_store.maybe_extract_facts(user_input):
            memory_store.save_fact(candidato["category"], candidato["key"], candidato["value"])
            self.last_facts_extracted.append(candidato)

        # Interpretar resultado en lenguaje natural
        respuesta = llm.explain_result(user_input, command, exit_code, output)

        # Si usó más de 1 intento, agregar esa info a la respuesta
        if attempt > 1:
            respuesta += f" (resuelto en {attempt} intentos)"

        # ==================== REPORTES DE INCONSISTENCIA ====================
        # Ya se calculó al principio de execute_command (ver comentario
        # ahí) — acá solo se usa para sumarlo a la respuesta, no se
        # recalcula (recalcularlo acá, después de que el comando ya
        # corrió, sería tarde: el diff de este turno ya podría haber
        # legitimado una edición externa como si fuera de este comando).
        if self.last_reportes_detectados:
            avisos = "; ".join(
                f"`{os.path.basename(r['path'])}` ({r['tipo'].replace('_', ' ')})"
                for r in self.last_reportes_detectados
            )
            respuesta += (
                f"\n\n⚠️ Ojo — encontré una inconsistencia entre lo que la memoria "
                f"recuerda y el estado real del archivo: {avisos}. "
                f"{self.last_reportes_detectados[0]['detalle']} ¿Querés que lo revise o seguimos igual?"
            )

        # Se guarda en la entry (no solo se devuelve) — el dashboard
        # necesita poder reconstruir la conversación completa a partir
        # de self.historial al recargar la página, no solo mostrar la
        # respuesta del último turno.
        entry["respuesta"] = respuesta

        return respuesta, exit_code, output

    # ==================== MEMORIA ====================

    def _check_reportes_mencionados(self, user_input: str) -> list:
        """
        Chequea EN VIVO (llama a reportes.check_path(), no lee
        reportes viejos guardados) los paths trackeados por content.py
        cuyo nombre de archivo aparece mencionado en el PEDIDO — se
        llama al principio de execute_command, antes de que el
        comando exista siquiera.

        Por qué tiene que ser tan temprano: el mecanismo de diffs de
        cada turno (antes/después, comparando el filesystem completo)
        legitima silenciosamente cualquier edición externa que haya
        pasado desde el turno anterior, actualizando el hash de
        content.py a la nueva realidad — si el chequeo corriera
        después del comando, siempre encontraría todo "consistente"
        aunque hubiera habido una edición externa real entre medio.
        Bug real, encontrado testeando esto.

        Heurística, no perfecta: el costo de un falso positivo (avisar
        de una inconsistencia que en realidad no le importa al pedido)
        es bajo — un aviso de más, no una acción rota.

        Args:
            user_input: pedido del usuario, tal cual

        Returns:
            Lista de reportes encontrados, cada uno con "path" + los
            campos de reportes.save_reporte(). Vacía si todo consistente.
        """
        from soma.memory import reports as memory_reportes
        from soma.memory import content as memory_content

        texto = user_input.lower()
        relevantes = []
        for path in memory_content.list_tracked_paths():
            if os.path.basename(path).lower() in texto:
                reporte = memory_reportes.check_path(path)
                if reporte:
                    relevantes.append({"path": path, **reporte})
        return relevantes

    def _build_recall_query(self, user_input: str, n: int) -> str:
        """
        Combina el pedido actual con el texto de los últimos n turnos
        para buscar en memoria — reusa recall.tokenize() internamente
        (dentro de recall.search()), así que alcanza con concatenar
        texto: si el pedido actual es corto ("agregale un poco más"),
        solo no tiene palabras suficientes para que recall.search()
        encuentre algo; las palabras de la ventana (ej. "landing_svg")
        sí pueden.

        A diferencia de _build_conversation_window (gateada por
        pronombre/escritura), esto se llama SIEMPRE — ver comentario
        en el call site.

        Args:
            user_input: pedido actual del usuario
            n: cuántos turnos hacia atrás incluir (config.CONTEXT_WINDOW_TURNS)

        Returns:
            Texto combinado para pasarle a recall.search().
        """
        ventana = self.historial[-n:] if n > 0 else []
        fragmentos = [user_input]
        for h in ventana:
            if h.get("user_input"):
                fragmentos.append(h["user_input"])
            if h.get("respuesta"):
                fragmentos.append(h["respuesta"])
        return " ".join(fragmentos)

    def _build_conversation_window(self, n: int) -> str:
        """
        Arma una mini-transcripción de los últimos n turnos
        (self.historial) — reemplaza el viejo "contexto de último
        turno" (que solo mostraba nombres de archivo) por texto real
        de la conversación. Incluye turnos conversacionales (desde el
        paso 1, kind="conversacion" ya no se pierden).

        self.historial todavía NO tiene la entry del turno actual acá
        (se arma más adelante en execute_command), así que "últimos n"
        naturalmente excluye el turno que se está por generar.

        Args:
            n: cuántos turnos hacia atrás mostrar (config.CONTEXT_WINDOW_TURNS)

        Returns:
            Texto formateado, o "" si no hay historial todavía (primer
            turno de la sesión) o ningún turno tenía user_input.
        """
        ventana = self.historial[-n:] if n > 0 else []
        if not ventana:
            return ""

        lineas = []
        for h in ventana:
            pedido = h.get("user_input", "")
            if not pedido:
                continue
            lineas.append(f"  Usuario: {pedido}")
            respuesta = h.get("respuesta", "")
            if respuesta:
                lineas.append(f"  Vos: {respuesta}")

        if not lineas:
            return ""

        return "Contexto de los últimos turnos:\n" + "\n".join(lineas)

    def _distill_skill(self, user_input: str, candidate: dict) -> str:
        """
        Convierte una candidata detectada por memory_store.maybe_distill_skill
        en un script guardado. El nombre es un slug del pedido original
        del usuario (no del comando bash) porque es lo que recall.py va
        a matchear contra pedidos futuros similares.

        Si ya existe una skill con ese slug, se pisa — mismo tipo de
        pedido, comando más reciente (no versiona, R2-N1 no lo requiere).

        Returns:
            El slug (nombre) de la skill guardada.
        """
        slug = re.sub(r"[^a-z0-9]+", "_", user_input.lower()).strip("_")[:40]
        if not slug:
            slug = "skill_sin_nombre"

        script_content = f"#!/bin/bash\n{candidate['source_command']}\n"

        memory_store.save_skill(
            name=slug,
            script_content=script_content,
            description=user_input,
            source_command=candidate["source_command"],
            distilled_from=candidate.get("distilled_from", ""),
        )
        logger.info(f"🧠 Skill destilada de {user_input!r} → {slug}")
        return slug

    # ==================== DELEGACIONES ====================

    def undo_last(self) -> str:
        # Si el comando deshecho todavía está en el buffer sin
        # consolidar, no debe dejar rastro en memoria — misma regla de
        # "efímero → se descarta" de la Capa 2, aplicada de inmediato.
        # Limitación conocida (ver DESIGN.md): si ya se consolidó, esto
        # no alcanza a limpiar el episodio ya guardado.
        memory_buffer.invalidate_last(self.session_id)
        self.last_recall_results = {}
        self.last_injected = False
        self.last_window_injected = False
        self.last_skill_distilled = None
        self.last_consolidated_episode = None
        return undo_module.undo_last(self.historial)

    def validate_json(self, path: str):
        return validators.validate_json(path)

    def validate_csv(self, path: str):
        return validators.validate_csv(path)

    def get_statistics(self):
        return stats.get_statistics()

    def show_history(self, limit: int = 10):
        """Mostrar historial en consola (modo CLI)."""
        if not self.historial:
            print("No hay historial")
            return

        print(f"\n📋 Últimos {min(limit, len(self.historial))} comandos:")
        print("─" * 80)

        for h in self.historial[-limit:]:
            timestamp = h["timestamp"].split("T")[1][:5]
            print(f"[{timestamp}] {h['command'][:60]:60} {h['result']}")

            for f in h.get("files_created", []):
                print(f"     ✨ Creado: {os.path.basename(f)}")
            for f in h.get("files_deleted", []):
                print(f"     🗑️  Eliminado: {os.path.basename(f)}")

        print("─" * 80)