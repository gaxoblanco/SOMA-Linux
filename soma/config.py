"""
soma/config.py — Configuración centralizada.

Lee todas las variables de entorno UNA vez, con defaults documentados.
El resto de los módulos importan de acá en vez de llamar a os.getenv.
"""

import os
import logging

logger = logging.getLogger(__name__)

# ==================== LLM ====================

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "auto").lower()

# Ollama (local, con GPU)
OLLAMA_URL = os.getenv("LLM_BASE_URL", "http://host.docker.internal:11434")
OLLAMA_MODEL = os.getenv("LLM_MODEL", "mistral")
OLLAMA_CONNECT_TIMEOUT = float(os.getenv("OLLAMA_CONNECT_TIMEOUT", "5"))
OLLAMA_READ_TIMEOUT = float(os.getenv("OLLAMA_READ_TIMEOUT", "60"))

# HuggingFace (producción / fallback)
HF_TOKEN = os.getenv("HF_API_TOKEN")
HF_MODEL = os.getenv("HF_MODEL", "Qwen/Qwen2.5-7B-Instruct")

# ==================== WORKSPACE ====================

WORKSPACE = os.getenv("WORKSPACE_DIR", "/app/workspace")

# ==================== EJECUCIÓN ====================

COMMAND_TIMEOUT = int(os.getenv("COMMAND_TIMEOUT", "30"))
MAX_OUTPUT_LENGTH = int(os.getenv("MAX_OUTPUT_LENGTH", "300"))

# Máximo de reintentos si la verificación falla (Etapa 3 del Plan A).
# Cada reintento = 1 llamada al LLM + 1 ejecución (~5-10s con 7B local).
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))

# Ventana deslizante de contexto conversacional (ver soma/memory/
# DESIGN.md, sección "Memoria conversacional"). Cuántos turnos previos
# (self.historial) se le muestran al LLM como mini-transcripción,
# cuando el pedido actual lo amerita (pronombre o escritura, no
# consulta pura — mismo gate que ya existía).
CONTEXT_WINDOW_TURNS = int(os.getenv("CONTEXT_WINDOW_TURNS", "3"))


def log_config():
    """Loguea la configuración activa al inicio."""
    logger.info(
        f"🔧 LLM_PROVIDER={LLM_PROVIDER} | "
        f"Ollama={OLLAMA_URL} (modelo={OLLAMA_MODEL}) | "
        f"HuggingFace modelo={HF_MODEL} (token={'sí' if HF_TOKEN else 'no'})"
    )