# ✅ COMPLETADO — 31 julio 2026

# Plan — Suite de 25 tareas + Métricas + Dashboard

## Objetivo

Completar R1-N2 y R1-N3 del roadmap:
- Suite de ≥25 tareas con verificación automática
- Correr desatendida con ≥3 modelos
- Almacenar cada corrida con resultados completos
- Procesar métricas (consola primero, dashboard después)

## Fases

```
Fase 1: Definir las 25 tareas (formato estándar)
Fase 2: Runner que ejecuta la suite completa y guarda resultados
Fase 3: Procesador de métricas (consola)
Fase 4: Pestaña en el dashboard (visualización)
```

---

## FASE 1 — Las 25 tareas

### Formato estándar de tarea (compatible con verifier.py)

```python
{
    "id": "T01",                    # ID único
    "category": "file_ops",         # Categoría para agrupar métricas
    "difficulty": "basic",          # basic | intermediate | advanced
    "goal": "crear archivo...",     # Instrucción en lenguaje natural
    "verification": {               # Qué verificar (determinista)
        "type": "file_exists",      # file_exists | dir_exists | not_exists
                                    # | content_contains | multi
        "path": "test.txt",         # Ruta relativa al workspace
        "content": "hola"           # Solo si type incluye content_contains
    }
}
```

### Las 25 tareas (5 categorías × 5 niveles de dificultad)

CATEGORÍA 1: Archivos (crear, escribir, leer)
  T01  basic         crea un archivo saludo.txt
  T02  basic         crea un archivo nota.txt con contenido recuerda comprar leche
  T03  intermediate  crea un archivo config.json con contenido {"version": 1}
  T04  intermediate  agrega una línea al final de saludo.txt con contenido segunda línea
  T05  advanced      crea 3 archivos: uno.txt, dos.txt, tres.txt

CATEGORÍA 2: Carpetas (crear, anidar)
  T06  basic         crea una carpeta proyecto
  T07  basic         crea una carpeta datos con un archivo info.txt
  T08  intermediate  crea carpetas anidadas: app/src/utils
  T09  intermediate  crea una carpeta backup y copia saludo.txt adentro
  T10  advanced      crea la estructura: web/css, web/js, web/img con un index.html en web

CATEGORÍA 3: Mover y copiar
  T11  basic         mueve nota.txt a la carpeta proyecto
  T12  basic         copia config.json a la carpeta backup
  T13  intermediate  renombra saludo.txt a bienvenida.txt
  T14  intermediate  mueve todos los .txt de la raíz a la carpeta datos
  T15  advanced      copia la carpeta proyecto completa a backup/proyecto_copia

CATEGORÍA 4: Borrar y limpiar
  T16  basic         borra el archivo tres.txt
  T17  basic         borra la carpeta web completa
  T18  intermediate  borra todos los archivos .txt de la carpeta datos
  T19  intermediate  borra la carpeta backup pero no la carpeta proyecto
  T20  advanced      limpia el workspace completo dejando solo la carpeta proyecto

CATEGORÍA 5: Consultas e información
  T21  basic         lista los archivos del workspace
  T22  basic         muestra el contenido de bienvenida.txt
  T23  intermediate  busca la palabra "leche" en todos los archivos
  T24  intermediate  cuántas líneas tiene config.json
  T25  advanced      muestra la estructura completa de archivos y carpetas

NOTA: las tareas son SECUENCIALES (T11 asume que T01-T10 ya corrieron).
Esto es intencional: prueba que el agente trabaja sobre un workspace
con estado acumulado, no siempre desde cero. Para correr la suite
reproduciblemente, se limpia el workspace antes de empezar.

---

## FASE 2 — Runner

### Archivo: soma/benchmark.py

```python
class BenchmarkRunner:
    """Ejecuta la suite de 25 tareas y guarda resultados."""

    def __init__(self, agent, tasks):
        self.agent = agent
        self.tasks = tasks

    def run_suite(self, model_name: str) -> dict:
        """
        Ejecuta todas las tareas en orden, guardando cada resultado.

        Returns:
            {
                "run_id": "20260730_164500_qwen2.5-7b",
                "model": "qwen2.5:7b",
                "timestamp": "...",
                "tasks": [
                    {
                        "id": "T01",
                        "goal": "...",
                        "category": "file_ops",
                        "difficulty": "basic",
                        "status": "pass" | "fail" | "error",
                        "attempts": 1,
                        "confidence": 0.95,
                        "time_seconds": 3.2,
                        "command": "echo ...",
                        "output": "...",
                        "verification": {"verified": true, ...}
                    },
                    ...
                ],
                "summary": {
                    "total": 25,
                    "passed": 22,
                    "failed": 3,
                    "pass_rate": 0.88,
                    "avg_attempts": 1.3,
                    "avg_confidence": 0.91,
                    "total_time": 85.3
                }
            }
        """

    def save_run(self, result: dict):
        """Guarda el resultado en data/runs/{run_id}.json"""
```

### Almacenamiento

```
data/
├── runs/
│   ├── 20260730_164500_qwen2.5-7b.json
│   ├── 20260730_170000_qwen2.5-7b.json    ← segunda corrida
│   ├── 20260730_180000_mistral-7b.json
│   └── 20260731_100000_gpt-4o-mini.json
└── summary.json   ← resumen de todas las corridas (se regenera)
```

### Ejecución

```bash
# Desde consola (modo CLI)
python -m soma.benchmark --model qwen2.5:7b

# Desde Docker
docker-compose run soma-agent python -m soma.benchmark --model qwen2.5:7b
```

---

## FASE 3 — Métricas en consola

### Archivo: soma/metrics.py

```python
class MetricsProcessor:
    """Procesa corridas guardadas y genera reportes."""

    def load_runs(self, model: str = None) -> list:
        """Carga corridas filtradas por modelo."""

    def compare_models(self) -> dict:
        """Compara métricas entre modelos."""

    def print_report(self):
        """Imprime reporte en consola."""
```

### Output esperado en consola

```
═══════════════════════════════════════════════════════════════
SOMA Agent — Benchmark Report
═══════════════════════════════════════════════════════════════

MODEL COMPARISON (3 modelos × 10 runs cada uno)
─────────────────────────────────────────────────────────────
                    qwen2.5:7b    mistral:7b    gpt-4o-mini
Pass Rate           88.0%         84.0%         96.0%
Avg Attempts        1.3           1.5           1.1
Avg Confidence      91%           87%           97%
Avg Time/Task       3.2s          2.8s          1.5s
Total Cost          $0 (local)    $0 (local)    $0.12

BY CATEGORY
─────────────────────────────────────────────────────────────
                    qwen2.5:7b    mistral:7b    gpt-4o-mini
Archivos            100%          100%          100%
Carpetas            100%          80%           100%
Mover/Copiar        80%           80%           100%
Borrar              80%           80%           80%
Consultas           60%           60%           100%

BY DIFFICULTY
─────────────────────────────────────────────────────────────
                    qwen2.5:7b    mistral:7b    gpt-4o-mini
Basic               100%          100%          100%
Intermediate        90%           85%           100%
Advanced            60%           55%           80%

VARIANCE (10 runs)
─────────────────────────────────────────────────────────────
                    qwen2.5:7b    mistral:7b    gpt-4o-mini
Min Pass Rate       84%           80%           92%
Max Pass Rate       92%           88%           100%
Std Dev             2.3%          2.8%          2.1%

FAILURES (tareas que más fallan)
─────────────────────────────────────────────────────────────
T14 "mueve todos los .txt"     fail 6/30 runs (20%)
T20 "limpia dejando solo..."   fail 8/30 runs (27%)
T25 "estructura completa"      fail 5/30 runs (17%)

═══════════════════════════════════════════════════════════════
```

### Ejecución

```bash
# Reporte de todas las corridas
python -m soma.metrics

# Comparar modelos
python -m soma.metrics --compare

# Solo un modelo
python -m soma.metrics --model qwen2.5:7b
```

---

## FASE 4 — Pestaña en el dashboard

### Nueva pestaña: "📊 Benchmarks"

Se agrega como tercera pestaña en app.py (después de Agent y Data Explorer).

Componentes:
1. Selector de modelo (dropdown con los modelos que tienen corridas)
2. Métricas principales (4 cards: pass rate, attempts, confidence, time)
3. Tabla comparativa entre modelos
4. Gráfico de barras por categoría
5. Gráfico de barras por dificultad
6. Lista de tareas que más fallan
7. Historial de corridas (timeline de pass_rate por fecha)

Datos: lee de data/runs/*.json (no necesita estar en vivo,
son archivos JSON estáticos generados por el runner).

---

## Orden de implementación

```
Fase 1: tasks.py (definir las 25 tareas)         ~1h
Fase 2: benchmark.py (runner + storage)           ~3h
Fase 3: metrics.py (procesamiento + consola)      ~2h
    → VALIDAR en consola con 1 corrida antes de seguir
Fase 4: dashboard tab (visualización)             ~3h
    → Correr con 3 modelos × 10 runs antes de la pestaña
                                                  ─────
                                                  ~9h total
```

## Decisiones pendientes (para confirmar)

1. ¿Los 3 modelos serían qwen2.5:7b + mistral:7b + uno vía API?
   (necesitás tener los 3 descargados en Ollama, o API key para el tercero)

2. ¿10 runs por modelo, o empezamos con 3 y escalamos?

3. ¿Las tareas de consulta (T21-T25) se verifican por exit_code
   o necesitan verificación especial? (ej: T23 "busca leche" —
   ¿cómo verificamos que el grep encontró algo?)
