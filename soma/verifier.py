"""
soma/verifier.py — Verificación determinista de resultados.

Dos modos de uso:
  1. verify(user_input, command) — infiere qué verificar desde el texto
     del usuario (para el chatbot interactivo).
  2. verify_task(task, exit_code, output) — usa la spec explícita de
     verificación definida en tasks.py (para el benchmark runner).
"""

import os
import re
import logging
from typing import Dict, List

from soma import config

logger = logging.getLogger(__name__)


# ==================== CHECKS INDIVIDUALES ====================

def check_file_exists(path: str) -> Dict:
    full = path if path.startswith("/") else os.path.join(config.WORKSPACE, path)
    return {"type": "file_exists", "path": full, "passed": os.path.isfile(full), "critical": True}


def check_dir_exists(path: str) -> Dict:
    full = path if path.startswith("/") else os.path.join(config.WORKSPACE, path)
    return {"type": "dir_exists", "path": full, "passed": os.path.isdir(full), "critical": True}


def check_not_exists(path: str) -> Dict:
    full = path if path.startswith("/") else os.path.join(config.WORKSPACE, path)
    return {"type": "not_exists", "path": full, "passed": not os.path.exists(full), "critical": True}


def check_content_contains(path: str, expected: str) -> Dict:
    full = path if path.startswith("/") else os.path.join(config.WORKSPACE, path)
    try:
        with open(full, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        return {"type": "content_contains", "path": full, "passed": expected.strip() in content, "critical": True}
    except FileNotFoundError:
        return {"type": "content_contains", "path": full, "passed": False, "critical": True}


# ==================== EJECUTOR DE CHECKS ====================

def _run_checks(checks_to_run: list) -> Dict:
    """Ejecuta una lista de checks y devuelve el resultado consolidado."""
    if not checks_to_run:
        return {"verified": True, "confidence": 0.5, "checks": [], "checks_total": 0, "checks_passed": 0}

    results = []
    for spec in checks_to_run:
        result = spec["fn"](*spec["args"])
        results.append(result)

    critical = [r for r in results if r.get("critical", False)]
    critical_passed = sum(1 for r in critical if r["passed"])
    total_passed = sum(1 for r in results if r["passed"])

    if not critical:
        verified = total_passed == len(results)
        confidence = 0.9 if verified else 0.5
    elif critical_passed == len(critical):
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


# ==================== HELPERS PARA verify_task ====================

TYPE_TO_FN = {
    "file_exists": check_file_exists,
    "dir_exists": check_dir_exists,
    "not_exists": check_not_exists,
    "content_contains": check_content_contains,
}


def _build_args(spec: Dict) -> list:
    args = [spec["path"]]
    if "content" in spec:
        args.append(spec["content"])
    return args


# ==================== VERIFICACIÓN PARA BENCHMARK ====================

def verify_task(task: Dict, exit_code: int, output: str) -> Dict:
    """
    Verifica una tarea de benchmark usando su spec explícita.

    Soporta: file_exists, dir_exists, not_exists, content_contains,
    exit_code_zero, multi (lista de sub-checks).
    """
    v = task.get("verification", {})
    v_type = v.get("type", "exit_code_zero")

    if v_type == "exit_code_zero":
        passed = exit_code == 0
        return {
            "verified": passed,
            "confidence": 0.9 if passed else 0.1,
            "checks": [{"type": "exit_code_zero", "passed": passed}],
            "checks_total": 1,
            "checks_passed": 1 if passed else 0,
        }

    if v_type == "multi":
        checks_to_run = []
        for sub in v.get("checks", []):
            fn = TYPE_TO_FN.get(sub["type"])
            if fn:
                checks_to_run.append({"fn": fn, "args": _build_args(sub)})
        return _run_checks(checks_to_run)

    fn = TYPE_TO_FN.get(v_type)
    if fn:
        return _run_checks([{"fn": fn, "args": _build_args(v)}])

    return {"verified": exit_code == 0, "confidence": 0.5, "checks": [], "checks_total": 0, "checks_passed": 0}


# ==================== VERIFICACIÓN PARA CHATBOT (inferida) ====================

def _normalize(text: str) -> str:
    replacements = {"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ü": "u", "ñ": "n"}
    text = text.lower()
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def infer_checks(user_input: str, command: str) -> list:
    """Infiere verificaciones desde el texto del usuario (chatbot interactivo)."""
    text = _normalize(user_input)
    checks = []

    # crear archivo con contenido
    m = re.search(r"crea\w*\s+(?:un\s+)?archivo\s+([\w./\-*]+)\s+con\s+contenido\s+(.+)", text)
    if m:
        filename = m.group(1) if "." in m.group(1) else m.group(1) + ".txt"
        checks.append({"fn": check_file_exists, "args": [filename]})
        checks.append({"fn": check_content_contains, "args": [filename, m.group(2).strip()]})
        return checks

    # crear archivo
    m = re.search(r"crea\w*\s+(?:un\s+)?archivo\s+([\w./\-*]+)", text)
    if m:
        filename = m.group(1) if "." in m.group(1) else m.group(1) + ".txt"
        checks.append({"fn": check_file_exists, "args": [filename]})
        return checks

    # crear carpeta
    m = re.search(r"crea\w*\s+(?:una?\s+)?(?:carpeta|directorio|dir)\s+([\w./\-]+)", text)
    if m:
        checks.append({"fn": check_dir_exists, "args": [m.group(1)]})
        return checks

    # borrar
    m = re.search(r"(?:borra|elimina|remove)\w*\s+(?:el\s+|la\s+|un\s+|una\s+)?\s*([\w./\-*]+)", text)
    if m:
        checks.append({"fn": check_not_exists, "args": [m.group(1)]})
        return checks

    # mover
    m = re.search(r"(?:mueve|mover|mv)\w*\s+([\w./\-*]+)\s+(?:a|hacia|en)\s+(?:la\s+(?:carpeta\s+)?)?([\w./\-]+)", text)
    if m:
        source, dest = m.group(1), m.group(2)
        basename = os.path.basename(source)
        dest_file = os.path.join(dest, basename) if not dest.endswith(basename) else dest
        checks.append({"fn": check_not_exists, "args": [source]})
        checks.append({"fn": check_file_exists, "args": [dest_file]})
        return checks

    # copiar
    m = re.search(r"(?:copia|copiar|cp)\w*\s+([\w./\-*]+)\s+(?:a|hacia|en)\s+(?:la\s+(?:carpeta\s+)?)?([\w./\-]+)", text)
    if m:
        source, dest = m.group(1), m.group(2)
        basename = os.path.basename(source)
        dest_file = os.path.join(dest, basename) if not dest.endswith(basename) else dest
        checks.append({"fn": check_file_exists, "args": [source]})
        checks.append({"fn": check_file_exists, "args": [dest_file]})
        return checks

    return checks


def verify(user_input: str, command: str) -> Dict:
    """Verificación para el chatbot interactivo (infiere desde el texto)."""
    return _run_checks(infer_checks(user_input, command))