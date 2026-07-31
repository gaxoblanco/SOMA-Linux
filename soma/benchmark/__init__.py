"""
soma/benchmark/ — Suite de evaluación de SOMA Agent.

Módulos:
  - tasks: definición de las 30 tareas de benchmark
  - runner: ejecutar suite completa y guardar resultados (Fase 2)
  - metrics: procesar corridas y generar reportes (Fase 3)

Uso:
  python -m soma.benchmark --model qwen2.5:7b
"""

from soma.benchmark.tasks import BENCHMARK_TASKS, get_tasks, get_categories, get_task_by_id

__all__ = ["BENCHMARK_TASKS", "get_tasks", "get_categories", "get_task_by_id"]
