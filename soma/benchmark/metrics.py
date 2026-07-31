"""
soma/benchmark/metrics.py — Procesa corridas y genera reportes comparativos.

Carga los JSONs de data/runs/, agrupa por modelo, calcula estadísticas
(promedio, varianza, min/max) y genera reportes en consola.

Uso:
  python -m soma.benchmark.metrics
  python -m soma.benchmark.metrics --model qwen2.5:7b
  python -m soma.benchmark.metrics --compare
"""

import os
import json
import logging
from typing import Dict, List, Optional
from collections import defaultdict

from soma.benchmark.runner import RUNS_DIR

logger = logging.getLogger(__name__)


class MetricsProcessor:
    """Carga corridas de benchmark y genera reportes comparativos."""

    def __init__(self, runs_dir: str = None):
        self.runs_dir = runs_dir or RUNS_DIR

    # ==================== CARGA ====================

    def load_runs(self, model: str = None) -> List[Dict]:
        """
        Carga todas las corridas guardadas, opcionalmente filtradas por modelo.

        Args:
            model: filtrar por este modelo (ej: "qwen2.5:7b")

        Returns:
            Lista de dicts (cada uno es un run completo con tasks y summary).
        """
        runs = []

        if not os.path.isdir(self.runs_dir):
            logger.warning(f"No existe {self.runs_dir}")
            return runs

        for filename in sorted(os.listdir(self.runs_dir)):
            if not filename.endswith(".json"):
                continue
            filepath = os.path.join(self.runs_dir, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    run = json.load(f)
                if model is None or run.get("model") == model:
                    runs.append(run)
            except Exception as e:
                logger.warning(f"Error cargando {filename}: {e}")

        return runs

    def get_models(self) -> List[str]:
        """Devuelve los modelos únicos que tienen corridas."""
        models = set()
        for run in self.load_runs():
            models.add(run.get("model", "unknown"))
        return sorted(models)

    # ==================== ESTADÍSTICAS POR MODELO ====================

    def model_stats(self, model: str) -> Dict:
        """
        Calcula estadísticas agregadas de un modelo (promedio, min, max, std).

        Returns:
            {
                "model": str,
                "num_runs": int,
                "pass_rate": {"avg": float, "min": float, "max": float, "std": float},
                "avg_attempts": {"avg": float, ...},
                "avg_confidence": {"avg": float, ...},
                "avg_time": {"avg": float, ...},
                "by_category": {cat: {"avg": float, ...}, ...},
                "by_difficulty": {diff: {"avg": float, ...}, ...},
                "failure_frequency": {task_id: count, ...}
            }
        """
        runs = self.load_runs(model=model)

        if not runs:
            return {"model": model, "num_runs": 0}

        # Extraer métricas de cada corrida
        pass_rates = []
        attempts = []
        confidences = []
        times = []
        cat_rates = defaultdict(list)
        diff_rates = defaultdict(list)
        failure_counts = defaultdict(int)

        for run in runs:
            s = run.get("summary", {})
            pass_rates.append(s.get("pass_rate", 0))
            attempts.append(s.get("avg_attempts", 0))
            confidences.append(s.get("avg_confidence", 0))
            times.append(s.get("avg_time_per_task", 0))

            for cat, data in s.get("by_category", {}).items():
                cat_rates[cat].append(data.get("pass_rate", 0))

            for diff, data in s.get("by_difficulty", {}).items():
                diff_rates[diff].append(data.get("pass_rate", 0))

            for f in s.get("failures", []):
                failure_counts[f["id"]] += 1

        return {
            "model": model,
            "num_runs": len(runs),
            "pass_rate": _stats(pass_rates),
            "avg_attempts": _stats(attempts),
            "avg_confidence": _stats(confidences),
            "avg_time": _stats(times),
            "by_category": {cat: _stats(vals) for cat, vals in cat_rates.items()},
            "by_difficulty": {diff: _stats(vals) for diff, vals in diff_rates.items()},
            "failure_frequency": dict(sorted(failure_counts.items(), key=lambda x: -x[1])),
        }

    # ==================== COMPARACIÓN ====================

    def compare_models(self) -> Dict:
        """
        Compara todos los modelos que tienen corridas.

        Returns:
            {
                "models": {model_name: model_stats, ...},
                "best_model": str,
                "ranking": [(model, pass_rate_avg), ...],
            }
        """
        models = self.get_models()
        if not models:
            return {"models": {}, "best_model": None, "ranking": []}

        all_stats = {}
        for model in models:
            all_stats[model] = self.model_stats(model)

        ranking = sorted(
            [(m, s["pass_rate"]["avg"]) for m, s in all_stats.items() if s["num_runs"] > 0],
            key=lambda x: -x[1]
        )

        return {
            "models": all_stats,
            "best_model": ranking[0][0] if ranking else None,
            "ranking": ranking,
        }

    # ==================== REPORTE EN CONSOLA ====================

    def print_model_report(self, model: str):
        """Imprime reporte detallado de un modelo."""
        stats = self.model_stats(model)

        if stats["num_runs"] == 0:
            print(f"❌ No hay corridas para '{model}'")
            return

        print(f"\n{'═' * 60}")
        print(f"  {model} — {stats['num_runs']} corrida(s)")
        print(f"{'═' * 60}")

        pr = stats["pass_rate"]
        print(f"\n  Pass Rate:    {pr['avg']:.0%} (min={pr['min']:.0%}, max={pr['max']:.0%}, σ={pr['std']:.1%})")
        att = stats["avg_attempts"]
        print(f"  Avg Attempts: {att['avg']:.1f} (min={att['min']:.1f}, max={att['max']:.1f})")
        conf = stats["avg_confidence"]
        print(f"  Confidence:   {conf['avg']:.0%} (min={conf['min']:.0%}, max={conf['max']:.0%})")
        t = stats["avg_time"]
        print(f"  Time/Task:    {t['avg']:.1f}s (min={t['min']:.1f}s, max={t['max']:.1f}s)")

        print(f"\n  By Category:")
        for cat, data in stats["by_category"].items():
            bar = "█" * int(data["avg"] * 10) + "░" * (10 - int(data["avg"] * 10))
            print(f"    {cat:15s} {bar} {data['avg']:.0%}")

        print(f"\n  By Difficulty:")
        for diff, data in stats["by_difficulty"].items():
            bar = "█" * int(data["avg"] * 10) + "░" * (10 - int(data["avg"] * 10))
            print(f"    {diff:15s} {bar} {data['avg']:.0%}")

        if stats["failure_frequency"]:
            print(f"\n  Most Failed Tasks ({stats['num_runs']} runs):")
            for task_id, count in list(stats["failure_frequency"].items())[:5]:
                pct = count / stats["num_runs"] * 100
                print(f"    ❌ {task_id}: falló en {count}/{stats['num_runs']} runs ({pct:.0f}%)")

        print(f"\n{'═' * 60}")

    def print_comparison(self):
        """Imprime tabla comparativa entre modelos."""
        comp = self.compare_models()

        if not comp["ranking"]:
            print("❌ No hay corridas guardadas en data/runs/")
            return

        models = list(comp["models"].keys())
        stats = comp["models"]

        print(f"\n{'═' * 70}")
        print(f"  SOMA Agent — Model Comparison")
        print(f"{'═' * 70}")

        # Header
        col_w = 15
        header = f"  {'':20s}"
        for m in models:
            header += f"{m:>{col_w}s}"
        print(f"\n{header}")
        print(f"  {'─' * (20 + col_w * len(models))}")

        # Pass Rate
        row = f"  {'Pass Rate':20s}"
        for m in models:
            val = stats[m]["pass_rate"]["avg"]
            row += f"{val:>{col_w}.0%}"
        print(row)

        # Varianza
        row = f"  {'  (σ)':20s}"
        for m in models:
            val = stats[m]["pass_rate"]["std"]
            row += f"{'±' + f'{val:.1%}':>{col_w}s}"
        print(row)

        # Attempts
        row = f"  {'Avg Attempts':20s}"
        for m in models:
            val = stats[m]["avg_attempts"]["avg"]
            row += f"{val:>{col_w}.1f}"
        print(row)

        # Confidence
        row = f"  {'Confidence':20s}"
        for m in models:
            val = stats[m]["avg_confidence"]["avg"]
            row += f"{val:>{col_w}.0%}"
        print(row)

        # Time
        row = f"  {'Time/Task':20s}"
        for m in models:
            val = stats[m]["avg_time"]["avg"]
            row += f"{val:>{col_w}.1f}s"
        print(row)

        # Runs
        row = f"  {'Runs':20s}"
        for m in models:
            val = stats[m]["num_runs"]
            row += f"{val:>{col_w}d}"
        print(row)

        # By category
        all_cats = set()
        for m in models:
            all_cats.update(stats[m].get("by_category", {}).keys())

        if all_cats:
            print(f"\n  {'BY CATEGORY':20s}")
            print(f"  {'─' * (20 + col_w * len(models))}")

            for cat in sorted(all_cats):
                row = f"  {cat:20s}"
                for m in models:
                    val = stats[m].get("by_category", {}).get(cat, {}).get("avg", 0)
                    row += f"{val:>{col_w}.0%}"
                print(row)

        # Ranking
        print(f"\n  🏆 Ranking:")
        for i, (model, rate) in enumerate(comp["ranking"], 1):
            medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉"
            print(f"    {medal} {model}: {rate:.0%}")

        print(f"\n{'═' * 70}")


def _stats(values: list) -> Dict:
    """Calcula avg, min, max, std de una lista de números."""
    if not values:
        return {"avg": 0, "min": 0, "max": 0, "std": 0}

    avg = sum(values) / len(values)
    variance = sum((x - avg) ** 2 for x in values) / len(values) if len(values) > 1 else 0

    return {
        "avg": avg,
        "min": min(values),
        "max": max(values),
        "std": variance ** 0.5,
    }
