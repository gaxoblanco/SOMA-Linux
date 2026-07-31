"""
Correr el benchmark desde consola:

  docker-compose run soma-agent python -m soma.benchmark
  docker-compose run soma-agent python -m soma.benchmark --model mistral
  docker-compose run soma-agent python -m soma.benchmark --model phi3:mini --runs 3
  docker-compose run soma-agent python -m soma.benchmark --category archivos
"""

import argparse
import logging
import sys

from soma import config
from soma.benchmark.runner import BenchmarkRunner
from soma.benchmark.tasks import get_tasks, get_categories

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)


def main():
    parser = argparse.ArgumentParser(description="SOMA Agent Benchmark")
    parser.add_argument("--model", default=None, help="Nombre del modelo (default: el de .env)")
    parser.add_argument("--runs", type=int, default=1, help="Número de corridas (default: 1)")
    parser.add_argument("--category", default=None, help=f"Solo esta categoría: {get_categories()}")
    parser.add_argument("--difficulty", default=None, help="Solo esta dificultad: basic|intermediate|advanced")
    parser.add_argument("--retries", type=int, default=None, help="Reintentos por tarea (default: 3)")
    args = parser.parse_args()

    # Filtrar tareas
    tasks = get_tasks(category=args.category, difficulty=args.difficulty)

    if not tasks:
        print(f"❌ No hay tareas para category={args.category}, difficulty={args.difficulty}")
        sys.exit(1)

    print(f"\n🤖 SOMA Agent Benchmark")
    print(f"   Modelo:    {args.model or config.OLLAMA_MODEL}")
    print(f"   Tareas:    {len(tasks)}")
    print(f"   Corridas:  {args.runs}")
    print(f"   Reintentos: {args.retries or config.MAX_RETRIES}")
    print()

    runner = BenchmarkRunner(
        model_name=args.model,
        max_retries=args.retries,
    )

    for run_num in range(1, args.runs + 1):
        if args.runs > 1:
            print(f"\n{'━' * 60}")
            print(f"  Corrida {run_num}/{args.runs}")
            print(f"{'━' * 60}")

        result = runner.run_suite(tasks)

    print(f"\n✅ {args.runs} corrida(s) completada(s)")
    print(f"   Resultados en: data/runs/")


if __name__ == "__main__":
    main()
