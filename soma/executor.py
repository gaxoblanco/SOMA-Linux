"""
soma/executor.py — Ejecución segura de comandos bash.

Responsabilidad: dado un comando ya generado por el LLM, validar
que sea seguro (A1, A5, A8), parsearlo si viene con formato extra
(A4), ejecutarlo con subprocess, y devolver el resultado.

Reutiliza las mitigaciones de core/linux/executor.py:
  A1: Rechaza comando vacío
  A4: Parsea unicode/JSON/bash blocks del LLM
  A5: Bloquea patrones de inyección (rm -rf /, fork bomb, etc.)
  A8: Detecta compound commands (advierte, no bloquea)
"""

import json
import re
import subprocess
import logging
from typing import Dict

from soma import config

logger = logging.getLogger(__name__)


# ==================== PATRONES DE SEGURIDAD (de core/linux/executor.py) ====================

BLOCKED_PATTERNS = [
    r"rm\s+-rf\s+/",              # rm -rf / (destruir filesystem)
    r"dd\s+if=/dev/zero",         # dd if=/dev/zero (llenar disco)
    r":(){:\|:&};",               # fork bomb
    r"[\(\)]{.*:.*&.*}",          # fork bomb variante
    r">\s*/dev/sda",              # escribir en disco raw
    r"mkfs\.",                    # formatear filesystem
]

COMPOUND_OPERATORS = ["|", "&&", "||", ";"]


# ==================== VALIDACIÓN DE SEGURIDAD ====================

def assess_risk(command: str) -> Dict:
    """
    Valida seguridad del comando antes de ejecutarlo.

    Extraído de core/linux/executor.py (mitigaciones A1, A5, A8).

    Returns:
        {
            "safe": bool,
            "category": "safe" | "risky" | "blocked",
            "warnings": list[str],
            "blocked_reason": str | None
        }
    """
    warnings = []

    # A1: comando vacío
    if not command or not command.strip():
        logger.warning("A1: Comando vacío rechazado")
        return {
            "safe": False,
            "category": "blocked",
            "warnings": ["Comando vacío"],
            "blocked_reason": "A1: Comando vacío"
        }

    # A5: patrones de inyección
    for pattern in BLOCKED_PATTERNS:
        if re.search(pattern, command, re.IGNORECASE):
            logger.warning(f"A5: Patrón bloqueado: {pattern}")
            return {
                "safe": False,
                "category": "blocked",
                "warnings": [f"Patrón de inyección detectado: {pattern}"],
                "blocked_reason": f"A5: Comando bloqueado por seguridad"
            }

    # A8: compound commands (advierte, no bloquea)
    for op in COMPOUND_OPERATORS:
        if op in command:
            warnings.append(f"A8: Operador compound detectado: {op}")

    if warnings:
        return {
            "safe": True,
            "category": "risky",
            "warnings": warnings,
            "blocked_reason": None
        }

    return {
        "safe": True,
        "category": "safe",
        "warnings": [],
        "blocked_reason": None
    }


# ==================== PARSEO DE OUTPUT DEL LLM ====================

def parse_llm_output(raw: str) -> str:
    """
    Extrae el comando bash del output del LLM, que puede venir como
    texto plano, JSON, o bloque de código.

    Extraído de core/linux/executor.py (mitigación A4).

    Args:
        raw: output crudo del LLM

    Returns:
        El comando bash limpio, o string vacío si no se pudo parsear.
    """
    if not raw or not raw.strip():
        return ""

    text = raw.strip()

    # Intento 1: JSON (el LLM a veces responde {"command": "..."})
    try:
        data = json.loads(text)
        for key in ["command", "cmd", "action", "bash"]:
            if key in data and isinstance(data[key], str):
                logger.info(f"A4: Parseado como JSON (campo '{key}')")
                return data[key].strip()
    except (json.JSONDecodeError, TypeError):
        pass

    # Intento 2: bloque ```bash ... ```
    bash_match = re.search(r"```(?:bash)?\n(.*?)\n```", text, re.DOTALL)
    if bash_match:
        cmd = bash_match.group(1).strip()
        if cmd:
            logger.info("A4: Parseado como bloque bash")
            return cmd

    # Intento 3: texto plano (lo más común con nuestro prompt)
    # Tomar la última línea no vacía (el LLM a veces mete texto antes)
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if lines:
        return lines[-1]

    return ""


# ==================== EJECUCIÓN ====================

def run_command(command: str) -> tuple:
    """
    Valida seguridad y ejecuta un comando bash en el workspace.

    Flujo (Etapa 1 del Plan A):
      1. parse_llm_output() — limpiar formato extra del LLM
      2. assess_risk() — validar seguridad (A1, A5, A8)
      3. subprocess.run() — ejecutar solo si es seguro

    Returns:
        (output: str, exit_code: int)
    """
    # Paso 1: limpiar formato (A4)
    clean_command = parse_llm_output(command)

    if not clean_command:
        return "El LLM devolvió una respuesta que no contiene un comando válido.", 1

    # Paso 2: validar seguridad (A1, A5, A8)
    risk = assess_risk(clean_command)

    if not risk["safe"]:
        reason = risk["blocked_reason"]
        logger.warning(f"⛔ Comando bloqueado: {clean_command!r} — {reason}")
        return f"⛔ Comando bloqueado por seguridad: {reason}", 1

    if risk["warnings"]:
        for w in risk["warnings"]:
            logger.info(w)

    # Paso 3: ejecutar
    try:
        result = subprocess.run(
            clean_command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=config.COMMAND_TIMEOUT,
            cwd=config.WORKSPACE
        )
        return result.stdout + result.stderr, result.returncode

    except subprocess.TimeoutExpired:
        return f"TIMEOUT: Comando tardó más de {config.COMMAND_TIMEOUT} segundos", 1

    except Exception as e:
        return f"ERROR: {e}", 1