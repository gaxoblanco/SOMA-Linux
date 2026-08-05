"""
soma/executor.py — Ejecución segura de comandos bash.

Responsabilidad: dado un comando ya generado por el LLM, validar
que sea seguro (A1, A5, A8, A9), parsearlo si viene con formato extra
(A4), ejecutarlo con subprocess, y devolver el resultado.

Reutiliza las mitigaciones de core/linux/executor.py:
  A1: Rechaza comando vacío
  A4: Parsea unicode/JSON/bash blocks del LLM
  A5: Bloquea patrones de inyección (rm -rf /, fork bomb, etc.)
  A8: Detecta compound commands (advierte, no bloquea)
  A9: Bloquea wipe completo del workspace (rm -r WORKSPACE/*, rm -r *)
"""

import os
import json
import re
import subprocess
import logging
from typing import Dict

from soma import config

logger = logging.getLogger(__name__)


# ==================== PATRONES DE SEGURIDAD (de core/linux/executor.py) ====================

BLOCKED_PATTERNS = [
    r"rm\s+-rf\s+/(?:\s|$)",      # rm -rf /  (raíz — anclado, NO cualquier ruta absoluta)
    r"dd\s+if=/dev/zero",         # dd if=/dev/zero (llenar disco)
    r":(){:\|:&};",               # fork bomb
    r"[\(\)]{.*:.*&.*}",          # fork bomb variante
    r">\s*/dev/sda",              # escribir en disco raw
    r"mkfs\.",                    # formatear filesystem
]


def _workspace_wipe_patterns() -> list:
    """
    A9: patrones que borran TODO el contenido del workspace de un
    tiro — mismo tipo de riesgo que "rm -rf /", pero acotado al
    espacio del usuario en vez de al sistema completo.

    Encontrado en producción (no en teoría): el pedido "borralo, ya
    no lo necesito" — referido a UN archivo puntual creado el turno
    anterior — generó "rm -r WORKSPACE/*" en dos corridas
    independientes con Ollama real. El modelo, sin contexto de a qué
    archivo se refería "lo", optó por un wildcard que "seguro" cubre
    lo que sea. executor.py no puede arreglar la causa (eso es
    contexto de conversación, ver agent.py/prompts.py), pero sí puede
    negarse a ejecutar el resultado — defensa en profundidad: aunque
    el prompt falle en el futuro, esto no debería dejar pasar un wipe
    completo.

    Cubre: ruta absoluta del workspace + /*, wildcard "pelado" (*),
    y "./*" — las tres formas que ejecutan lo mismo dado que
    executor.py siempre corre con cwd=config.WORKSPACE.
    """
    ws = re.escape(config.WORKSPACE.rstrip("/"))
    rm_flags = r"-[a-zA-Z]*r[a-zA-Z]*"  # -r, -rf, -fr, -R, -Rf, etc.
    return [
        rf"rm\s+{rm_flags}\s+{ws}/?\*",   # rm -r /workspace/*
        rf"rm\s+{rm_flags}\s+\*(?:\s|$)",  # rm -r *   (cwd ya es el workspace)
        rf"rm\s+{rm_flags}\s+\./\*",       # rm -r ./*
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

    # A9: wipe completo del workspace vía wildcard
    for pattern in _workspace_wipe_patterns():
        if re.search(pattern, command, re.IGNORECASE):
            logger.warning(f"A9: Wipe completo del workspace detectado: {pattern}")
            return {
                "safe": False,
                "category": "blocked",
                "warnings": [f"Comando borraría todo el workspace de un tiro"],
                "blocked_reason": (
                    "A9: Comando bloqueado — borraría todo el contenido del "
                    "workspace de una sola vez. Por seguridad, este agente no "
                    "ejecuta un wipe completo del workspace ni siquiera si el "
                    "LLM lo generó como respuesta a un pedido puntual — borrá "
                    "carpetas o archivos específicos en su lugar."
                )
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

# ==================== RESOLUCIÓN DE RUTAS RELATIVAS ====================

# Redirección de shell: > archivo, >> archivo — captura el operador y
# el path que le sigue (hasta el próximo espacio o separador de shell).
_REDIRECT_RE = re.compile(r"(>{1,2})\s*([^\s>&|;]+)")

# touch puede tomar varios archivos: "touch a.txt b.txt" — se captura
# todo el bloque de argumentos hasta el próximo separador de shell.
# El separador entre argumentos es SOLO espacio/tab ([ \t]), no \s*
# genérico — \s* incluye saltos de línea, y en un comando multi-línea
# ("touch a.txt\necho ... > b.txt") eso hacía que se comiera el
# comando de la línea siguiente entero como si fuera un argumento más
# de touch (bug real encontrado al testear esto).
_TOUCH_RE = re.compile(r"\btouch[ \t]+((?:[^\s;&|]+[ \t]*)+)")


def _necesita_prefijo(path: str, carpeta_activa: str) -> bool:
    """
    True si este path es candidato a reescribirse con la carpeta
    activa adelante. Deliberadamente conservador — NO toca:
      - rutas absolutas (el modelo eligió una ubicación explícita)
      - rutas que ya tienen un componente de directorio propio (ídem
        — si el modelo ya puso "otra_carpeta/archivo.txt", fue una
        decisión suya, no hay nada que "arreglar")
      - rutas que ya empiezan con la carpeta activa (ya está bien)
    """
    if path.startswith("/") or path.startswith("~"):
        return False
    if "/" in path or "\\" in path:
        return False
    if path.startswith(carpeta_activa):
        return False
    return True


def _quote_mask(s: str) -> list:
    """
    Lista de bools, una por caracter de s: True si esa posición está
    DENTRO de comillas (simples o dobles). No es un parser de shell
    completo (no maneja escapes con backslash), pero alcanza para lo
    que nos importa acá: no confundir un '>' dentro de contenido
    citado (HTML, texto con comparaciones, etc.) con un operador de
    redirección real. Bug real encontrado al testear: 'echo "<html>
    </html>" > archivo' — sin esto, el '>' de '</html>' se interpretaba
    como redirección y se comía parte del HTML.
    """
    mask = [False] * len(s)
    quote_char = None
    for i, c in enumerate(s):
        if quote_char:
            mask[i] = True
            if c == quote_char:
                quote_char = None
        elif c in ("'", '"'):
            quote_char = c
            mask[i] = True  # la comilla de apertura también cuenta como "dentro"
    return mask


def resolve_relative_paths(command: str, carpeta_activa: str, workspace: str) -> str:
    """
    Corrección DETERMINISTA de rutas relativas sin carpeta, cuando hay
    una carpeta de trabajo activa (ver agent.py, self.carpeta_activa).

    Por qué existe: pedirle al LLM que use la carpeta activa (vía
    directiva en el prompt) se probó en producción con Ollama real y
    no fue confiable — el modelo puede tener la instrucción justo
    antes del pedido, sin ruido, y aun así generar la ruta en la raíz.
    Mismo principio que A9 (bloqueo de wildcards): el sistema corrige
    DESPUÉS de que el LLM generó el comando, sin depender de que haya
    entendido nada — no es una sugerencia, es una corrección.

    Alcance ACOTADO a propósito (no todo comando que toque un path):
    solo redirecciones (`>`, `>>`) y `touch`, que son los patrones
    reales encontrados en producción para este bug. Reescribir por
    regex un comando bash arbitrario es más frágil que bloquearlo
    (bloquear es binario; reescribir tiene más superficie para romper
    algo no anticipado) — se empieza acotado, no se intenta cubrir
    todos los casos de una. Respeta comillas (ver _quote_mask): un
    '>' dentro de contenido citado (ej. HTML en un echo) NO se toca.

    Args:
        command: comando ya parseado (después de parse_llm_output)
        carpeta_activa: nombre de la carpeta activa (self.carpeta_activa),
            o None/"" si no hay ninguna
        workspace: config.WORKSPACE — para verificar que la carpeta
            todavía exista antes de usarla (self-healing, igual que
            en agent.py: si se deshizo el comando que la creó, esto
            no la usa)

    Returns:
        El comando, con las rutas relativas corregidas si correspondía.
        Si no hay carpeta_activa, o no existe en disco, devuelve el
        comando SIN TOCAR.
    """
    if not carpeta_activa:
        return command
    if not os.path.isdir(os.path.join(workspace, carpeta_activa)):
        return command

    original = command

    mask = _quote_mask(command)

    def _redirect_sub(m):
        if mask[m.start()]:
            # El '>' cae dentro de una cadena citada — no es
            # redirección real, no se toca.
            return m.group(0)
        operador, path = m.group(1), m.group(2)
        if _necesita_prefijo(path, carpeta_activa):
            return f"{operador} {carpeta_activa}/{path}"
        return m.group(0)

    command = _REDIRECT_RE.sub(_redirect_sub, command)

    # Se recalcula el mask — el comando cambió de longitud/contenido
    # después de la sustitución de arriba, las posiciones ya no son
    # las mismas.
    mask = _quote_mask(command)

    def _touch_sub(m):
        if mask[m.start()]:
            return m.group(0)
        capturado = m.group(1)
        # Preservar el espacio final tal cual estaba — split()/join()
        # lo perdería, pegando el próximo operador sin espacio
        # (ej. "index.html&&" en vez de "index.html &&"). Funciona
        # igual en bash de cualquier forma, pero mejor no cambiar el
        # formato del comando más de lo necesario.
        espacio_final = capturado[len(capturado.rstrip()):]
        args = capturado.split()
        nuevos = [
            f"{carpeta_activa}/{a}" if _necesita_prefijo(a, carpeta_activa) else a
            for a in args
        ]
        return "touch " + " ".join(nuevos) + espacio_final

    command = _TOUCH_RE.sub(_touch_sub, command)

    if command != original:
        logger.info(f"📁 Ruta corregida hacia '{carpeta_activa}/': {original!r} → {command!r}")

    return command


def run_command(command: str, carpeta_activa: str = None) -> tuple:
    """
    Valida seguridad y ejecuta un comando bash en el workspace.

    Flujo (Etapa 1 del Plan A):
      1. parse_llm_output() — limpiar formato extra del LLM
      1.5. resolve_relative_paths() — corregir rutas relativas hacia
           la carpeta de trabajo activa (determinista)
      2. assess_risk() — validar seguridad (A1, A5, A8, A9)
      3. subprocess.run() — ejecutar solo si es seguro

    Args:
        command: comando crudo del LLM (sin parsear todavía)
        carpeta_activa: nombre de la carpeta de trabajo activa
            (self.carpeta_activa en agent.py), o None si no hay

    Returns:
        (output: str, exit_code: int, comando_ejecutado: str)

        comando_ejecutado es el comando REAL que corrió (después de
        parsear y corregir rutas) — NO el texto crudo del LLM. Sin
        esto, agent.py guardaba en self.historial (y por lo tanto en
        episodios/memoria) el comando que el LLM generó, no el que
        realmente se ejecutó — encontrado al testear resolve_relative_
        paths: el archivo terminaba en el lugar correcto, pero el
        registro seguía diciendo la ruta vieja (rota), lo cual además
        rompía que recall.py pudiera encontrar el episodio buscando
        por el nombre de la carpeta real.
    """
    # Paso 1: limpiar formato (A4)
    clean_command = parse_llm_output(command)

    if not clean_command:
        return "El LLM devolvió una respuesta que no contiene un comando válido.", 1, command

    # Paso 1.5: corregir rutas relativas hacia la carpeta activa
    # (determinista, ver resolve_relative_paths — no depende de que
    # el LLM haya usado la directiva del prompt)
    clean_command = resolve_relative_paths(clean_command, carpeta_activa, config.WORKSPACE)

    # Paso 2: validar seguridad (A1, A5, A8, A9)
    risk = assess_risk(clean_command)

    if not risk["safe"]:
        reason = risk["blocked_reason"]
        logger.warning(f"⛔ Comando bloqueado: {clean_command!r} — {reason}")
        return f"⛔ Comando bloqueado por seguridad: {reason}", 1, clean_command

    if risk["warnings"]:
        for w in risk["warnings"]:
            logger.info(w)

    # Paso 3: ejecutar
    try:
        result = subprocess.run(
            clean_command,
            shell=True,
            executable="/bin/bash",  # sin esto, shell=True usa /bin/sh
            # (dash en Debian/python:3.11-slim), que NO expande llaves
            # {a,b,c} — crea una carpeta con ese nombre literal en vez
            # de varias. El SYSTEM_PROMPT (prompts.py) asume bash
            # (usa {a,b,c}, [[ ]], etc.), así que el ejecutor tiene que
            # usar el mismo shell que el LLM asume que existe.
            capture_output=True,
            text=True,
            timeout=config.COMMAND_TIMEOUT,
            cwd=config.WORKSPACE
        )
        return result.stdout + result.stderr, result.returncode, clean_command

    except subprocess.TimeoutExpired:
        return f"TIMEOUT: Comando tardó más de {config.COMMAND_TIMEOUT} segundos", 1, clean_command

    except Exception as e:
        return f"ERROR: {e}", 1, clean_command