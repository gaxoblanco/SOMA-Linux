"""
soma/verifier.py — Verificación determinista de resultados.

Reutiliza los checks de core/linux/verifier.py (A6) pero adaptados
para funcionar sin Sandbox (usa os.path directo). Agrega la pieza
nueva: infer_checks(), que dado un pedido en lenguaje natural,
infiere qué verificar sin usar el LLM.

Etapa 2 del Plan A:
  - Después de ejecutar un comando, el Verifier chequea si el
    resultado es correcto con reglas deterministas.
  - Si el check falla, la Etapa 3 (LinuxAgent) puede reintentar.
"""

import os
import re
import logging
from typing import Dict, List, Optional

from soma import config

logger = logging.getLogger(__name__)


# ==================== CHECKS INDIVIDUALES ====================
# Adaptados de core/linux/verifier.py, sin dependencia de Sandbox.

def check_file_exists(path: str) -> Dict:
    """Verifica que un archivo existe."""
    full = path if path.startswith("/") else os.path.join(config.WORKSPACE, path)
    exists = os.path.isfile(full)
    return {
        "type": "file_exists",
        "path": full,
        "passed": exists,
        "critical": True,
    }


def check_dir_exists(path: str) -> Dict:
    """Verifica que un directorio existe."""
    full = path if path.startswith("/") else os.path.join(config.WORKSPACE, path)
    exists = os.path.isdir(full)
    return {
        "type": "dir_exists",
        "path": full,
        "passed": exists,
        "critical": True,
    }


def check_not_exists(path: str) -> Dict:
    """Verifica que un path NO existe (para borrados/movidos)."""
    full = path if path.startswith("/") else os.path.join(config.WORKSPACE, path)
    gone = not os.path.exists(full)
    return {
        "type": "not_exists",
        "path": full,
        "passed": gone,
        "critical": True,
    }


def check_content_contains(path: str, expected: str) -> Dict:
    """Verifica que el archivo contiene el texto esperado."""
    full = path if path.startswith("/") else os.path.join(config.WORKSPACE, path)
    try:
        with open(full, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        found = expected.strip() in content
        return {
            "type": "content_contains",
            "path": full,
            "passed": found,
            "critical": True,
            "details": {
                "expected": expected[:80],
                "actual_length": len(content),
            }
        }
    except FileNotFoundError:
        return {
            "type": "content_contains",
            "path": full,
            "passed": False,
            "critical": True,
            "details": {"error": "archivo no encontrado"}
        }


# ==================== INFERENCIA DE CHECKS ====================

# Patrones que mapean pedidos en lenguaje natural a verificaciones.
# Cada tupla: (regex del pedido, función que genera los checks).
# Se evalúan en orden, el primero que matchee gana.

def _normalize(text: str) -> str:
    """Normaliza texto para matching: minúsculas, sin tildes."""
    replacements = {
        "á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u",
        "ü": "u", "ñ": "n"
    }
    text = text.lower()
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def infer_checks(user_input: str, command: str) -> List[Dict]:
    """
    Dado el pedido del usuario y el comando ejecutado, infiere qué
    verificaciones deterministas aplicar (sin LLM).

    Cubre el 80% de los casos del chatbot:
      - crear archivo (con o sin contenido)
      - crear carpeta
      - borrar archivo/carpeta
      - mover archivo
      - copiar archivo

    Para lo que no matchee ningún patrón, devuelve lista vacía
    (se confía en el exit_code, como antes).

    Args:
        user_input: pedido original del usuario
        command: comando bash que se ejecutó

    Returns:
        Lista de checks a ejecutar (cada uno es un dict con
        'fn' = función y 'args' = argumentos).
    """
    text = _normalize(user_input)
    checks = []

    # --- CREAR ARCHIVO ---
    # "crea archivo X con contenido Y"
    m = re.search(r"crea\w*\s+(?:un\s+)?archivo\s+([\w./\-*]+)\s+con\s+contenido\s+(.+)", text)
    if m:
        filename = m.group(1)
        content = m.group(2).strip()
        # Agregar .txt si no tiene extensión
        if "." not in filename:
            filename += ".txt"
        checks.append({"fn": check_file_exists, "args": [filename]})
        checks.append({"fn": check_content_contains, "args": [filename, content]})
        return checks

    # "crea archivo X" (sin contenido)
    m = re.search(r"crea\w*\s+(?:un\s+)?archivo\s+([\w./\-*]+)", text)
    if m:
        filename = m.group(1)
        if "." not in filename:
            filename += ".txt"
        checks.append({"fn": check_file_exists, "args": [filename]})
        return checks

    # --- CREAR CARPETA ---
    m = re.search(r"crea\w*\s+(?:una?\s+)?(?:carpeta|directorio|dir)\s+([\w./\-]+)", text)
    if m:
        dirname = m.group(1)
        checks.append({"fn": check_dir_exists, "args": [dirname]})
        return checks

    # --- BORRAR ---
    m = re.search(r"(?:borra|elimina|remove)\w*\s+(?:el\s+|la\s+|un\s+|una\s+)?\s*([\w./\-*]+)", text)
    if m:
        target = m.group(1)
        checks.append({"fn": check_not_exists, "args": [target]})
        return checks

    # --- MOVER ---
    m = re.search(r"(?:mueve|mover|mv)\w*\s+([\w./\-*]+)\s+(?:a|hacia|en)\s+(?:la\s+(?:carpeta\s+)?)?([\w./\-]+)", text)
    if m:
        source = m.group(1)
        dest = m.group(2)
        basename = os.path.basename(source)
        dest_file = os.path.join(dest, basename) if not dest.endswith(basename) else dest
        checks.append({"fn": check_not_exists, "args": [source]})
        checks.append({"fn": check_file_exists, "args": [dest_file]})
        return checks

    # --- COPIAR ---
    m = re.search(r"(?:copia|copiar|cp)\w*\s+([\w./\-*]+)\s+(?:a|hacia|en)\s+(?:la\s+(?:carpeta\s+)?)?([\w./\-]+)", text)
    if m:
        source = m.group(1)
        dest = m.group(2)
        basename = os.path.basename(source)
        dest_file = os.path.join(dest, basename) if not dest.endswith(basename) else dest
        checks.append({"fn": check_file_exists, "args": [source]})
        checks.append({"fn": check_file_exists, "args": [dest_file]})
        return checks

    # No matcheó ningún patrón → sin verificación extra
    return checks


# ==================== VERIFICACIÓN COMPLETA ====================

def verify(user_input: str, command: str) -> Dict:
    """
    Ejecuta las verificaciones inferidas y devuelve un resultado
    con status y confianza, compatible con el formato de
    core/linux/verifier.py.

    Args:
        user_input: pedido original del usuario
        command: comando bash que se ejecutó

    Returns:
        {
            "verified": bool (True si todos los checks críticos pasaron),
            "confidence": float (0.0-1.0),
            "checks": [...],
            "checks_total": int,
            "checks_passed": int,
        }
    """
    checks_to_run = infer_checks(user_input, command)

    if not checks_to_run:
        # Sin checks inferidos → no podemos verificar, confiamos en exit_code
        return {
            "verified": True,
            "confidence": 0.5,
            "checks": [],
            "checks_total": 0,
            "checks_passed": 0,
        }

    results = []
    for spec in checks_to_run:
        result = spec["fn"](*spec["args"])
        results.append(result)

    critical = [r for r in results if r.get("critical", False)]
    critical_passed = sum(1 for r in critical if r["passed"])
    total_passed = sum(1 for r in results if r["passed"])

    if critical_passed == len(critical):
        verified = True
        confidence = 0.9 + (0.1 * total_passed / len(results))
    elif critical_passed > 0:
        verified = False
        confidence = 0.5
    else:
        verified = False
        confidence = 0.1

    logger.info(
        f"🔍 Verificación: {total_passed}/{len(results)} checks pasaron "
        f"(confianza={confidence:.0%}, verified={verified})"
    )

    return {
        "verified": verified,
        "confidence": confidence,
        "checks": results,
        "checks_total": len(results),
        "checks_passed": total_passed,
    }
