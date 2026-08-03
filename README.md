---
title: SOMA Agent
emoji: 🤖
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# 🤖 SOMA Agent

**Agente autónomo que ejecuta comandos Linux en tiempo real a partir de instrucciones en lenguaje natural.**

Escribís lo que querés hacer (crear archivos, carpetas, mover cosas, buscar texto, comprimir, comparar archivos, etc.), el agente genera el comando correspondiente con un LLM y lo ejecuta dentro de un workspace aislado. El resultado se interpreta y te responde en español, en lenguaje claro.

> **No necesitás saber bash.** Solo describí lo que querés y SOMA lo resuelve.

---

## 🎬 Cómo funciona

```
Vos escribís                    El agente genera            Se ejecuta y te responde
─────────────────────────       ───────────────────         ──────────────────────────
"crea un archivo hola.txt"  →   touch hola.txt          →   ✅ Listo, se creó el archivo
"qué archivos tengo?"       →   ls /app/workspace       →   Tenés 3 archivos: ...
"compará A con B"           →   diff A B                →   Los archivos difieren en...
"comprimí la carpeta datos" →   tar czf datos.tar.gz..  →   ✅ Carpeta comprimida
```

Cada acción se registra en un historial con timestamp, archivos afectados y resultado.

---

## 🧰 Capacidades

### Gestión de archivos
- Crear, copiar, mover, renombrar y borrar archivos y carpetas
- Ver contenido completo o parcial (head, tail)
- Agregar contenido al final de un archivo (append)
- Buscar archivos por nombre o contenido (find, grep)

### Análisis
- Comparar dos archivos (diff)
- Contar líneas, palabras, archivos
- Ordenar y filtrar contenido (sort, uniq)
- Ver peso de archivos y carpetas

### Sistema
- Comprimir y descomprimir (tar, gzip)
- Permisos (chmod)
- Información del sistema (versión, espacio, memoria, uptime)
- Estructura de árbol de directorios

### Inteligencia
- Interpreta instrucciones en español (no hace falta saber bash)
- Si no especificás extensión al crear, usa `.txt` por defecto
- Si no especificás extensión al buscar, encuentra el archivo automáticamente
- Si no entiende el pedido, lo dice en vez de inventar un comando incorrecto
- Responde en lenguaje natural interpretando el resultado real del comando

---

## 🏗️ Arquitectura

```
┌─────────────────────────────────────────────────────────┐
│                    Streamlit UI (app.py)                  │
│  ┌──────────────────────┐  ┌──────────────────────────┐  │
│  │   📝 Prompt           │  │   📁 Explorador           │  │
│  │   + Sugerencias       │  │   de archivos/carpetas   │  │
│  └──────────┬───────────┘  └──────────────────────────┘  │
│             │                                            │
│  ┌──────────▼───────────────────────────────────────┐    │
│  │  🤖 ImprovedAgent (simple_chatbot.py)              │    │
│  │                                                    │    │
│  │  1. call_llm(pedido) → comando bash               │    │
│  │  2. subprocess.run(comando) → output              │    │
│  │  3. call_llm(resultado) → respuesta en español    │    │
│  │                                                    │    │
│  │  + Historial con timestamp y archivos afectados   │    │
│  │  + Tracking de filesystem (antes/después)         │    │
│  │  + Undo (revertir última acción)                  │    │
│  └──────────┬───────────────────────────────────────┘    │
│             │                                            │
│  ┌──────────▼───────────────────────────────────────┐    │
│  │  🔗 LLM Provider (configurable)                    │    │
│  │     • Ollama (local, con GPU) ← desarrollo        │    │
│  │     • HuggingFace Inference API ← producción      │    │
│  │     • Fallback automático entre ambos              │    │
│  └──────────────────────────────────────────────────┘    │
│                                                          │
│  📋 Logs en tiempo real  ─────────────────────────────   │
└─────────────────────────────────────────────────────────┘
```

---

## 📊 Dashboard

El dashboard tiene dos columnas y una fila de logs:

| Columna izquierda | Columna derecha |
|---|---|
| Input de comando en lenguaje natural | Explorador de archivos y carpetas |
| Botón de enviar | Navegación con botones (abrir carpeta, ver archivo) |
| Sugerencias encadenadas (crear → carpeta → mover) | Vista de contenido con scroll vertical |

**Fila inferior:** estado en vivo de la acción + feed de logs recientes con timestamp y archivos afectados.

---

## ⚙️ Configuración

### En Hugging Face Spaces (este deploy)

Las variables se configuran como **Secrets** en Settings:

| Secret | Valor | Descripción |
|---|---|---|
| `LLM_PROVIDER` | `huggingface` | Fuerza HF, sin intentar Ollama |
| `HF_API_TOKEN` | `hf_xxx...` | Token de HuggingFace |
| `HF_MODEL` | `Qwen/Qwen2.5-7B-Instruct` | Modelo (sin licencia gated) |

### En desarrollo local (con GPU)

```bash
# Terminal 1: Ollama con tu GPU
ollama serve

# Terminal 2: App en Docker
docker-compose up
```

Variables en `.env`:
```
LLM_PROVIDER=auto
LLM_MODEL=qwen2.5:7b
LLM_BASE_URL=http://host.docker.internal:11434
```

---

## 🛡️ Seguridad

- Todo se ejecuta dentro de `/app/workspace/` — sandbox aislado
- Sin acceso a internet desde el sandbox
- Sin acceso a la máquina host
- Sin instalación de paquetes
- Historial completo de cada acción ejecutada
- Si el agente no entiende un pedido, responde que no puede en vez de inventar

---

## 🔧 Stack técnico

| Componente | Tecnología |
|---|---|
| Backend | Python 3.11 |
| Frontend | Streamlit |
| LLM (local) | Ollama + Qwen2.5-7B |
| LLM (producción) | HuggingFace Inference API |
| Container | Docker |
| Código | ~1170 líneas (770 agente + 400 UI) |

---

## 📁 Estructura del proyecto

```
soma-agent/
├── Dockerfile            # Build del container
├── requirements.txt      # Dependencias Python
├── simple_chatbot.py     # Agente: LLM + ejecución + historial + undo
├── app.py                # Dashboard Streamlit (2 columnas + logs)
├── config.toml           # Config de Streamlit (tema, puerto, headless)
└── README.md             # Este archivo
```

---

## 📝 Origen

SOMA Agent es la interfaz interactiva de **SOMA Linux**, un framework de 7 capas para evaluar agentes LLM resolviendo tareas CLI en sandbox descartable (96 tests, 22 mitigaciones, 2130+ líneas de código). Esta versión simplifica el framework completo en un chatbot usable, manteniendo el aislamiento y el tracking de acciones.

---

<p align="center">
  🤖 SOMA Agent v1.0 — Creado con Streamlit + Ollama/HuggingFace
</p>