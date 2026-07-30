"""
soma/agent.py — Clase ImprovedAgent (orquestador).

Coordina los módulos (llm, executor, filesystem, undo, validators,
stats) sin contener lógica propia. Cada responsabilidad vive en su
módulo correspondiente.
"""

import os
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

logger = logging.getLogger(__name__)


class ImprovedAgent:
    """Agente con historial, undo y operaciones avanzadas."""

    def __init__(self):
        self.historial = []
        self.backups = {}
        self.workspace = config.WORKSPACE
        self._last_known_state = {}  # Para diffs entre comandos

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
        import re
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
        prompt_for_llm = user_input

        # Variables que sobreviven al loop (resultado final)
        command = ""
        output = ""
        exit_code = 1
        verification = {"verified": False, "confidence": 0}

        # Guardar backup ANTES de ejecutar (para que undo pueda
        # restaurar archivos borrados o modificados)
        pre_state = filesystem.get_state()
        undo_module.save_backup(len(self.historial) + 1, pre_state)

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

        # Registrar en historial
        attempts_used = len(previous_attempts) + (1 if verification["verified"] else 0)
        entry = {
            "timestamp": datetime.now().isoformat(),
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
        self.backups[len(self.historial)] = {
            "before": before_state,
            "after": after_state,
            "entry": entry
        }

        # Interpretar resultado en lenguaje natural
        respuesta = llm.explain_result(user_input, command, exit_code, output)

        # Si usó más de 1 intento, agregar esa info a la respuesta
        if attempt > 1:
            respuesta += f" (resuelto en {attempt} intentos)"

        return respuesta, exit_code, output

    # ==================== DELEGACIONES ====================

    def undo_last(self) -> str:
        return undo_module.undo_last(self.historial, self.backups)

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