# 🤖 SOMA Agent

Agente autónomo que ejecuta comandos Linux desde instrucciones en lenguaje natural, con verificación determinista, reintentos inteligentes y benchmark integrado.

> **No necesitás saber bash.** Describí lo que querés y SOMA lo resuelve.

## Cómo funciona

```
"crea un archivo config.json con contenido {version: 1}"
    ↓
LLM genera: echo '{"version": 1}' > config.json
    ↓
Ejecuta en sandbox aislado
    ↓
Verifica: ¿existe config.json? ¿tiene el contenido? → ✅
    ↓
Si falla → reintenta con contexto del error (hasta 3 veces)
    ↓
Responde: "✅ Se creó config.json correctamente"
```

## Arquitectura

```
soma/                          ← Paquete principal
├── agent.py                   ← Orquestador (execute_command con reintentos)
├── llm.py                     ← Proveedores LLM (Ollama local / HuggingFace)
├── executor.py                ← Ejecución segura (assess_risk + BLOCKED_PATTERNS)
├── verifier.py                ← Verificación determinista (infer_checks / verify_task)
├── prompts.py                 ← System prompt + retry prompt
├── filesystem.py              ← Tracking de estado (diffs antes/después)
├── undo.py                    ← Deshacer con backup real de contenido
├── config.py                  ← Variables de entorno centralizadas
├── validators.py              ← Validación JSON/CSV
├── stats.py                   ← Estadísticas del workspace
│
└── benchmark/                 ← Suite de evaluación
    ├── tasks.py               ← 30 tareas (6 categorías × 5 dificultades)
    ├── runner.py              ← Ejecutar suite completa y guardar resultados
    ├── metrics.py             ← Procesar corridas y comparar modelos
    └── __main__.py            ← CLI (python -m soma.benchmark)

app.py                         ← Dashboard Streamlit (3 pestañas)
simple_chatbot.py              ← Shim de compatibilidad + CLI interactivo
```

## Capacidades

**Gestión de archivos:** crear, copiar, mover, renombrar, borrar, leer, buscar, comprimir.

**Seguridad en código (no solo prompt):**
- Patrones bloqueados: `rm -rf /`, fork bombs, escritura a disco raw
- Validación de comandos vacíos, compound operators
- Workspace aislado en Docker

**Verificación determinista:**
- Después de cada ejecución, chequea que el resultado sea correcto
- Sin depender del LLM: `file_exists`, `dir_exists`, `content_contains`, `not_exists`
- Si falla, reintenta con contexto del error anterior (hasta 3 veces)

**Respuestas en lenguaje natural:**
- Segunda llamada al LLM para interpretar el resultado
- "✅ Se creó el archivo correctamente" en vez de output crudo de bash

**Undo completo:**
- Backup real de archivos antes de ejecutar
- Restaura archivos borrados o modificados
- Activable por lenguaje natural: "deshacer", "recuperá los archivos"

**Benchmark integrado:**
- 30 tareas en 6 categorías (archivos, carpetas, mover/copiar, borrar, consultas, red)
- Runner automático con almacenamiento de corridas
- Comparación entre modelos con varianza
- Dashboard visual con métricas

## Benchmark: resultados

Probado con 3 modelos locales (Ollama, GPU 8GB):

| Modelo | Pass Rate | σ | Attempts | Time/Task | Runs |
|---|---|---|---|---|---|
| phi3:mini (3.8B) | 86% | ±1.6% | 1.3 | 1.2s | 3 |
| mistral (7B) | 84% | ±1.6% | 1.3 | 1.2s | 3 |
| qwen2.5:7b | 84% | ±2.8% | 1.4 | 1.3s | 4 |

Hallazgo: el modelo más chico (phi3:mini) dio los mejores resultados
para esta tarea. Modelos más grandes no agregan valor para traducir
instrucciones simples a bash.

## Setup local (con GPU)

```bash
# 1. Ollama corriendo en tu máquina
ollama serve
ollama pull qwen2.5:7b

# 2. Levantar el dashboard
cp .env.example .env
docker-compose up

# 3. Abrir http://localhost:7860
```

## Benchmark

```bash
# Correr suite completa
docker-compose run soma-agent python -m soma.benchmark run

# Con otro modelo
docker-compose run soma-agent python -m soma.benchmark run --model mistral --runs 3

# Comparar modelos
docker-compose run soma-agent python -m soma.benchmark compare

# Listar corridas
docker-compose run soma-agent python -m soma.benchmark list
```

## Dashboard (3 pestañas)

| Pestaña | Qué muestra |
|---|---|
| 🤖 Agent | Prompt, explorador de archivos, sugerencias, logs en vivo |
| 📊 Data Explorer | Inspector de archivos JSON/CSV del workspace |
| 🏆 Benchmarks | Comparación de modelos, métricas por categoría/dificultad, historial |

## Stack

| Componente | Tecnología |
|---|---|
| Backend | Python 3.11 |
| Frontend | Streamlit |
| LLM (local) | Ollama (qwen2.5, mistral, phi3) |
| LLM (nube) | HuggingFace Inference API |
| Container | Docker |
| Deploy | Render (gratis) |

## Origen

SOMA Agent es la interfaz interactiva de **SOMA Linux**, un framework
de 7 capas para evaluar agentes LLM resolviendo tareas CLI (96 tests,
22 mitigaciones). Esta versión reutiliza las capas de seguridad
(Executor), verificación (Verifier) e iteración (LinuxAgent) del
framework original, adaptadas a un chatbot usable con dashboard.
