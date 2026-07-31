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
    subparsers = parser.add_subparsers(dest="command", help="Subcomando")
 
    # --- Subcomando: run (ejecutar benchmark) ---
    run_parser = subparsers.add_parser("run", help="Ejecutar suite de benchmark")
    run_parser.add_argument("--model", default=None, help="Nombre del modelo")
    run_parser.add_argument("--runs", type=int, default=1, help="Número de corridas")
    run_parser.add_argument("--category", default=None, help="Solo esta categoría")
    run_parser.add_argument("--difficulty", default=None, help="Solo esta dificultad")
    run_parser.add_argument("--retries", type=int, default=None, help="Reintentos por tarea")
 
    # --- Subcomando: report (ver métricas de un modelo) ---
    report_parser = subparsers.add_parser("report", help="Ver métricas de un modelo")
    report_parser.add_argument("--model", default=None, help="Modelo a consultar")
 
    # --- Subcomando: compare (comparar modelos) ---
    subparsers.add_parser("compare", help="Comparar todos los modelos")
 
    # --- Subcomando: list (listar corridas) ---
    subparsers.add_parser("list", help="Listar corridas guardadas")
 
    args = parser.parse_args()
 
    # Default: si no se pasa subcomando, correr benchmark
    if args.command is None or args.command == "run":
        _cmd_run(args)
    elif args.command == "report":
        _cmd_report(args)
    elif args.command == "compare":
        _cmd_compare()
    elif args.command == "list":
        _cmd_list()
 
 
def _cmd_run(args):
    """Ejecutar benchmark."""
    model = getattr(args, "model", None)
    runs = getattr(args, "runs", 1) or 1
    category = getattr(args, "category", None)
    difficulty = getattr(args, "difficulty", None)
    retries = getattr(args, "retries", None)
 
    tasks = get_tasks(category=category, difficulty=difficulty)
 
    if not tasks:
        print(f"❌ No hay tareas para los filtros dados")
        return
 
    print(f"\n🤖 SOMA Agent Benchmark")
    print(f"   Modelo:    {model or config.OLLAMA_MODEL}")
    print(f"   Tareas:    {len(tasks)}")
    print(f"   Corridas:  {runs}")
    print(f"   Reintentos: {retries or config.MAX_RETRIES}")
    print()
 
    runner = BenchmarkRunner(model_name=model, max_retries=retries)
 
    for run_num in range(1, runs + 1):
        if runs > 1:
            print(f"\n{'━' * 60}")
            print(f"  Corrida {run_num}/{runs}")
            print(f"{'━' * 60}")
        runner.run_suite(tasks)
 
    print(f"\n✅ {runs} corrida(s) completada(s)")
    print(f"   Resultados en: data/runs/")
 
 
def _cmd_report(args):
    """Ver métricas de un modelo."""
    from soma.benchmark.metrics import MetricsProcessor
    mp = MetricsProcessor()
    model = getattr(args, "model", None)
 
    if model:
        mp.print_model_report(model)
    else:
        models = mp.get_models()
        if not models:
            print("❌ No hay corridas guardadas")
            return
        for m in models:
            mp.print_model_report(m)
 
 
def _cmd_compare():
    """Comparar todos los modelos."""
    from soma.benchmark.metrics import MetricsProcessor
    mp = MetricsProcessor()
    mp.print_comparison()
 
 
def _cmd_list():
    """Listar corridas guardadas."""
    from soma.benchmark.metrics import MetricsProcessor
    mp = MetricsProcessor()
    runs = mp.load_runs()
 
    if not runs:
        print("❌ No hay corridas en data/runs/")
        return
 
    print(f"\n📋 {len(runs)} corrida(s) guardadas:\n")
    for run in runs:
        ts = run.get("timestamp", "?")[:19]
        model = run.get("model", "?")
        s = run.get("summary", {})
        rate = s.get("pass_rate", 0)
        total = s.get("total", 0)
        passed = s.get("passed", 0)
        print(f"  {ts}  {model:15s}  {rate:.0%} ({passed}/{total})")
 
    print()
 
 
if __name__ == "__main__":
    main()
 