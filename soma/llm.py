"""
soma/llm.py — Clientes LLM (Ollama + HuggingFace).

Responsabilidad única: dado un texto + system prompt, devolver la
respuesta del modelo. Sin lógica de ejecución, filesystem ni UI.
"""

import json
import logging

from soma import config
from soma.prompts import SYSTEM_PROMPT, EXPLANATION_PROMPT

logger = logging.getLogger(__name__)


def call_llm(user_input: str, system_prompt: str = None) -> str:
    """
    Punto de entrada principal. Respeta config.LLM_PROVIDER:
      - "ollama":       solo Ollama.
      - "huggingface":  solo HuggingFace.
      - "auto":         Ollama primero, fallback a HuggingFace.
    """
    if system_prompt is None:
        system_prompt = SYSTEM_PROMPT

    if config.LLM_PROVIDER == "ollama":
        try:
            return call_ollama(user_input, system_prompt)
        except Exception as e:
            logger.error(f"❌ OLLAMA falló: {e}")
            return f"ERROR_OLLAMA: {e}"

    if config.LLM_PROVIDER == "huggingface":
        try:
            return call_huggingface(user_input, system_prompt)
        except Exception as e:
            logger.error(f"❌ HuggingFace falló: {e}")
            return f"ERROR_HF: {e}"

    # Modo "auto"
    try:
        logger.info("🔗 Intentando OLLAMA local...")
        return call_ollama(user_input, system_prompt)
    except Exception as e:
        logger.warning(f"⚠️  OLLAMA falló ({type(e).__name__}: {e}), usando HuggingFace")
        try:
            return call_huggingface(user_input, system_prompt)
        except Exception as e2:
            logger.error(f"❌ HuggingFace también falló: {e2}")
            return "ERROR: Ambos LLMs fallaron"


def call_ollama(user_input: str, system_prompt: str) -> str:
    """Llamar a Ollama local vía streaming."""
    import requests

    prompt = system_prompt + "\n\nSolicitud del usuario: " + user_input

    response = requests.post(
        f"{config.OLLAMA_URL}/api/generate",
        json={
            "model": config.OLLAMA_MODEL,
            "prompt": prompt,
            "stream": True,
            "temperature": 0.1,
        },
        timeout=(config.OLLAMA_CONNECT_TIMEOUT, config.OLLAMA_READ_TIMEOUT),
        stream=True
    )

    result = ""
    for line in response.iter_lines():
        if line:
            chunk = json.loads(line)
            if "error" in chunk:
                raise RuntimeError(
                    f"Ollama devolvió error (¿modelo '{config.OLLAMA_MODEL}' "
                    f"no descargado? probá 'ollama pull {config.OLLAMA_MODEL}'): "
                    f"{chunk['error']}"
                )
            result += chunk.get("response", "")

    return result.strip()


def call_huggingface(user_input: str, system_prompt: str) -> str:
    """Llamar a HuggingFace vía Inference Providers (chat completions)."""
    from huggingface_hub import InferenceClient

    client = InferenceClient(
        api_key=config.HF_TOKEN,
        provider="auto",
    )

    response = client.chat.completions.create(
        model=config.HF_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input},
        ],
        max_tokens=200,
        temperature=0.1,
    )

    command = response.choices[0].message.content
    return command.strip() if command else "ERROR_HF_EMPTY_RESPONSE"


def explain_result(user_input: str, command: str, exit_code: int, output: str) -> str:
    """
    Segunda llamada al LLM: interpreta el resultado de un comando
    ya ejecutado y devuelve una respuesta en lenguaje natural.
    Si falla, devuelve un mensaje genérico.
    """
    context = (
        f"Pedido original del usuario: {user_input}\n"
        f"Comando ejecutado: {command}\n"
        f"exit_code: {exit_code}\n"
        f"Output:\n{output[:800] if output else '(sin salida)'}"
    )
    try:
        respuesta = call_llm(context, system_prompt=EXPLANATION_PROMPT).strip()
        if not respuesta or respuesta.startswith("ERROR"):
            raise RuntimeError(respuesta or "respuesta vacía")
        return respuesta
    except Exception as e:
        logger.warning(f"⚠️  No se pudo generar respuesta en lenguaje natural: {e}")
        return "✅ Listo" if exit_code == 0 else f"❌ Ocurrió un error (exit_code={exit_code})"
