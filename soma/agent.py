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
        self.last_skill_distilled = None
        self.last_consolidated_episode = None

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

        # ==================== MEMORIA: recall antes de generar ====================
        # Solo en el primer intento — si falla la verificación y hay
        # reintentos, build_retry_prompt() toma la posta con el user_input
        # original (no se re-consulta memoria en el retry loop: sería una
        # segunda variable a medir y no corresponde a R2-N1, ver DESIGN.md).
        recall_results = memory_recall.search(user_input)
        if memory_recall.has_results(recall_results):
            prompt_for_llm = memory_inject.build_context(user_input, recall_results)
        else:
            prompt_for_llm = user_input

        # ==================== CONTEXTO INMEDIATO (memoria de corto plazo) ====================
        # Distinto de recall/inject (que busca en memoria consolidada
        # de sesiones pasadas): esto es SOLO el turno anterior de esta
        # misma sesión, sin pasar por recall.search(). Es lo que le
        # falta al LLM para resolver pronombres ("borralo", "eso").
        #
        # Encontrado en producción: "borralo, ya no lo necesito"
        # (referido a un archivo puntual) generó "rm -r WORKSPACE/*"
        # dos veces en corridas reales — sin ninguna pista de a qué
        # archivo se refería "lo", el modelo optó por un wildcard que
        # "seguro" cubre lo que sea.
        #
        # SOLO se inyecta si el pedido tiene pinta de referirse a algo
        # anterior (pronombre) — inyectarlo SIEMPRE metía contexto
        # irrelevante en pedidos simples sin pronombre (ej. "lista los
        # archivos de blog"), y una corrida real mostró justo ese
        # pedido fallando con CANNOT_DO_THIS después de agregar esto
        # sin acotar. Ojo con "los"/"las" sueltos: en español son
        # artículo casi siempre ("los archivos"), no pronombre — un
        # primer intento de regex los incluía como disparador y
        # metía contexto irrelevante en cualquier pedido con un
        # plural. Acá solo dispara con demostrativos inequívocos
        # (eso/esto/ese/esa) o verbo+pronombre pegado (borralo,
        # eliminala) — construcción que en español nunca es artículo.
        pronombre_referencial = re.search(
            r"\b(?:borr|elimin|sac|quit|edit|modific|copi|mov|renombr)\w*(?:lo|la)\b"
            r"|\b(?:esto|eso|aquello|ese|esa|esos|esas)\b",
            user_input.lower(),
        )
        if pronombre_referencial and self.historial:
            ultimo = self.historial[-1]
            tocados = ultimo.get("files_created", []) + ultimo.get("files_modified", [])
            if tocados:
                nombres = ", ".join(os.path.basename(p) for p in tocados)
                prompt_for_llm = f"(El comando anterior tocó: {nombres}.) {prompt_for_llm}"

        # Se resetean acá (no al final) para que si algo de abajo
        # lanza una excepción, la UI no muestre memoria de un turno
        # anterior como si fuera de este.
        self.last_recall_results = recall_results
        self.last_injected = memory_recall.has_results(recall_results)
        self.last_skill_distilled = None
        self.last_consolidated_episode = None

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

            logger.info(
                f"📝 Intento {attempt}/{max_attempts} | "
                f"Pedido: {user_input!r} → LLM: {command!r}"
            )

            # Validaciones tempranas (no reintentar, son errores del LLM)
            if command.startswith("ERROR"):
                return f"❌ {command}", 1, ""

            if command == "CANNOT_DO_THIS":
                return (
                    "🤔 No entendí ese pedido, o todavía no tengo esa capacidad. "
                    "Probá con algo más específico (ej: 'crea archivo.txt', 'borra carpeta').",
                    1, ""
                )

            if not command.strip():
                return "❌ El LLM devolvió una respuesta vacía (no se ejecutó nada).", 1, ""

            # 2. Ejecutar comando (con validación de seguridad, Etapa 1)
            output, exit_code = executor.run_command(command)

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

        # Interpretar resultado en lenguaje natural
        respuesta = llm.explain_result(user_input, command, exit_code, output)

        # Si usó más de 1 intento, agregar esa info a la respuesta
        if attempt > 1:
            respuesta += f" (resuelto en {attempt} intentos)"

        # Se guarda en la entry (no solo se devuelve) — el dashboard
        # necesita poder reconstruir la conversación completa a partir
        # de self.historial al recargar la página, no solo mostrar la
        # respuesta del último turno.
        entry["respuesta"] = respuesta

        return respuesta, exit_code, output

    # ==================== MEMORIA ====================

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