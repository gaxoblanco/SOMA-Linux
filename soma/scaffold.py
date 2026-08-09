"""
soma/scaffold.py — Generación de contenido de archivos vía JSON estructurado.

Responsabilidad única: parsear la respuesta JSON del LLM (lista de
{"path", "content"}), validarla, y escribir esos archivos directo con
Python (open().write()) — SIN pasar por subprocess/shell.

Por qué existe: el problema de fondo que armar contenido como un
comando bash (echo "..." > archivo) no puede resolverse de forma
confiable en general — en cuanto el contenido tiene comillas,
backticks, `$`, o saltos de línea reales (cualquier HTML/CSS/código
real los tiene), escapar correctamente se vuelve frágil, y
executor.py ejecuta ese string con shell=True. Acá el LLM nunca arma
un comando — devuelve datos estructurados, y Python los escribe
directo. No hay nada que escapar porque no hay shell de por medio.

No genera ideas de contenido (eso es el LLM, con SCAFFOLD_SYSTEM_PROMPT
en prompts.py) — este módulo solo parsea, valida, y escribe.

Disparo EXPLÍCITO desde agent.py (execute_scaffold_request), no
automático — ver DESIGN.md.
"""

import os
import json
import re
import logging
from typing import Dict, List, Tuple

logger = logging.getLogger(__name__)

MAX_ARCHIVOS = 20
MAX_CONTENT_CHARS = 200_000  # ~200KB, generoso para código/texto, no para abuso


# ==================== PARSEO ====================

def parse_llm_output(raw: str) -> Tuple[List[Dict], str]:
    """
    Parsea la respuesta del LLM a una lista de {"path", "content"}.

    Args:
        raw: texto crudo devuelto por llm.call_llm()

    Returns:
        (archivos, error) — error es "" si parseó bien, "CANNOT_DO_THIS"
        si el LLM lo declinó explícitamente, o un mensaje legible si
        el JSON vino mal formado.
    """
    text = raw.strip()

    if text == "CANNOT_DO_THIS":
        return [], "CANNOT_DO_THIS"

    # Igual que executor.parse_llm_output (mitigación A4): el LLM a
    # veces envuelve la respuesta en un bloque markdown ```json ... ```
    # aunque se le pida que no lo haga.
    m = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
    if m:
        text = m.group(1).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return [], f"El LLM no devolvió JSON válido: {e}"

    if not isinstance(data, list):
        return [], "Se esperaba una lista de archivos (JSON array), no se recibió eso."

    archivos = []
    for item in data:
        if not isinstance(item, dict) or "path" not in item or "content" not in item:
            return [], f"Entrada mal formada (falta 'path' o 'content'): {item!r}"
        archivos.append({"path": str(item["path"]), "content": str(item["content"])})

    return archivos, ""


# ==================== VALIDACIÓN ====================

def validar_archivos(archivos: List[Dict]) -> Tuple[List[Dict], List[str]]:
    """
    Valida cada archivo antes de escribir — mismo espíritu que
    executor.assess_risk(), adaptado a "esto es contenido de archivo",
    no "esto es un comando". Un archivo rechazado no frena a los demás
    del mismo lote (se escriben los válidos, se informan los rechazados).

    Rechaza:
      - más de MAX_ARCHIVOS en un solo pedido (todo el lote, defensivo)
      - path absoluto o con ".." (fuera del workspace)
      - contenido más grande que MAX_CONTENT_CHARS

    Returns:
        (archivos_validos, errores) — errores son mensajes legibles
        por cada archivo (o lote) rechazado.
    """
    if len(archivos) > MAX_ARCHIVOS:
        return [], [
            f"El pedido generó {len(archivos)} archivos, más de los "
            f"{MAX_ARCHIVOS} permitidos por vez — se rechaza todo el lote."
        ]

    validos = []
    errores = []

    for a in archivos:
        path, content = a["path"], a["content"]

        if path.startswith("/") or path.startswith("~"):
            errores.append(f"'{path}' — ruta absoluta, rechazada (tiene que quedar dentro del workspace)")
            continue
        if ".." in path.replace("\\", "/").split("/"):
            errores.append(f"'{path}' — contiene '..', rechazada (no se permite salir del workspace)")
            continue
        if len(content) > MAX_CONTENT_CHARS:
            errores.append(f"'{path}' — contenido demasiado grande ({len(content)} caracteres), rechazado")
            continue

        validos.append(a)

    return validos, errores


# ==================== ESCRITURA ====================

def write_files(archivos: List[Dict], workspace: str) -> List[str]:
    """
    Escribe los archivos ya validados, directo con Python — sin
    subprocess, sin shell, sin escaping de ningún tipo. Crea las
    carpetas intermedias que hagan falta (equivalente a un
    "mkdir -p" implícito).

    Args:
        archivos: lista ya validada (ver validar_archivos)
        workspace: config.WORKSPACE — base para resolver paths relativos

    Returns:
        Lista de paths absolutos escritos con éxito (los que fallaron
        por I/O real, ej. permisos, quedan afuera y se loguean).
    """
    escritos = []
    for a in archivos:
        full_path = os.path.join(workspace, a["path"])
        try:
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, "w", encoding="utf-8") as f:
                f.write(a["content"])
            escritos.append(full_path)
            logger.info(f"📄 Archivo escrito (scaffold): {full_path} ({len(a['content'])} caracteres)")
        except Exception as e:
            logger.warning(f"No se pudo escribir {full_path}: {e}")

    return escritos
