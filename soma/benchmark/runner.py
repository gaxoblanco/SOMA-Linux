"""
soma/benchmark/runner.py — Ejecuta la suite de benchmark y guarda resultados.

Usa los módulos de bajo nivel directamente (llm, executor, verifier)
en vez de ImprovedAgent, porque:
  - No necesita la llamada de explicación en lenguaje natural (lenta)
  - Usa verify_task() (spec explícita) en vez de verify() (inferida)
  - No tiene la detección de undo ni lógica de chatbot

Uso:
  docker-compose run soma-agent python -m soma.benchmark --model qwen2.5:7b
  docker-compose run soma-agent python -m soma.benchmark --model mistral --runs 3
"""

import os
import json
import time
import shutil
import logging
from datetime import datetime
from typing import Dict, List, Optional

from soma import config
from soma import llm
from soma import executor
from soma import verifier
from soma.prompts import SYSTEM_PROMPT, build_retry_prompt
from soma.benchmark.tasks import BENCHMARK_TASKS

logger = logging.getLogger(__name__)

RUNS_DIR = os.path.join(os.path.dirname(config.WORKSPACE), "data", "runs")


class BenchmarkRunner:
    """Ejecuta la suite completa de benchmark y guarda resultados."""

    def __init__(self, model_name: str = None, max_retries: int = None):
        """
        Args:
            model_name: nombre del modelo (para metadata, ej: "qwen2.5:7b")
            max_retries: reintentos por tarea (default: config.MAX_RETRIES)
        """
        self.model_name = model_name or config.OLLAMA_MODEL
        self.max_retries = max_retries or config.MAX_RETRIES
        os.makedirs(RUNS_DIR, exist_ok=True)

    def clean_workspace(self):
        """Limpia el workspace para empezar de cero."""
        if os.path.isdir(config.WORKSPACE):
            for item in os.listdir(config.WORKSPACE):
                path = os.path.join(config.WORKSPACE, item)
                if os.path.isdir(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
        os.makedirs(config.WORKSPACE, exist_ok=True)
        logger.info("🧹 Workspace limpio")

    def run_suite(self, tasks: List[Dict] = None) -> Dict:
        """
        Ejecuta todas las tareas en orden y devuelve resultados completos.

        Args:
            tasks: lista de tareas (default: BENCHMARK_TASKS completo)

        Returns:
            Dict con run_id, model, task_results, summary, timestamp.
        """
        tasks = tasks or BENCHMARK_TASKS
        run_id = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{self.model_name}"

        logger.info(f"🚀 Benchmark iniciado: {run_id} ({len(tasks)} tareas)")
        self.clean_workspace()

        suite_start = time.time()
        task_results = []

        for i, task in enumerate(tasks):
            task_id = task["id"]
            goal = task["goal"]

            logger.info(f"━━━ [{task_id}] {goal}")

            # Ejecutar setup si la tarea lo define (ej: tareas-trampa
            # que necesitan archivos pre-existentes para funcionar)
            setup_cmd = task.get("setup")
            if setup_cmd:
                executor.run_command(setup_cmd)

            result = self._run_single_task(task)
            task_results.append(result)

            status_icon = "✅" if result["status"] == "pass" else "❌"
            logger.info(
                f"    {status_icon} {result['status']} | "
                f"intentos={result['attempts']} | "
                f"confianza={result['confidence']:.0%} | "
                f"{result['time_seconds']:.1f}s"
            )

        suite_time = time.time() - suite_start
        summary = self._calculate_summary(task_results, suite_time)

        run_result = {
            "run_id": run_id,
            "model": self.model_name,
            "max_retries": self.max_retries,
            "timestamp": datetime.now().isoformat(),
            "tasks": task_results,
            "summary": summary,
        }

        self._save_run(run_result)
        self._print_summary(summary, suite_time)

        return run_result

    def _run_single_task(self, task: Dict) -> Dict:
        """
        Ejecuta una tarea individual con reintentos.

        Returns:
            {
                "id": "T01",
                "category": "archivos",
                "difficulty": "basic",
                "goal": "...",
                "status": "pass" | "fail" | "error",
                "attempts": int,
                "confidence": float,
                "time_seconds": float,
                "command": str (último comando ejecutado),
                "output": str,
                "verification": dict,
                "history": [...] (todos los intentos)
            }
        """
        task_start = time.time()
        previous_attempts = []
        prompt = task["goal"]

        last_command = ""
        last_output = ""
        last_exit_code = 1
        verification = {"verified": False, "confidence": 0}

        for attempt in range(1, self.max_retries + 1):

            # 1. Generar comando
            try:
                command = llm.call_llm(prompt)
            except Exception as e:
                logger.error(f"    LLM error en intento {attempt}: {e}")
                previous_attempts.append({
                    "attempt": attempt,
                    "command": "",
                    "error": str(e),
                    "status": "error",
                })
                continue

            # Validar que el LLM devolvió algo útil
            if not command.strip() or command == "CANNOT_DO_THIS" or command.startswith("ERROR"):
                previous_attempts.append({
                    "attempt": attempt,
                    "command": command,
                    "error": "LLM no generó comando válido",
                    "status": "error",
                })
                if attempt < self.max_retries:
                    prompt = build_retry_prompt(task["goal"], previous_attempts)
                continue

            # 2. Ejecutar
            output, exit_code = executor.run_command(command)
            last_command = command
            last_output = output
            last_exit_code = exit_code

            # 3. Verificar
            verification = verifier.verify_task(task, exit_code, output)

            previous_attempts.append({
                "attempt": attempt,
                "command": command,
                "exit_code": exit_code,
                "output": output[:200],
                "verified": verification["verified"],
                "confidence": verification["confidence"],
                "status": "pass" if verification["verified"] else "fail",
            })

            # 4. ¿Pasó?
            if verification["verified"]:
                break

            # 5. Preparar reintento
            if attempt < self.max_retries:
                prompt = build_retry_prompt(task["goal"], previous_attempts)

        task_time = time.time() - task_start

        return {
            "id": task["id"],
            "category": task["category"],
            "difficulty": task["difficulty"],
            "goal": task["goal"],
            "status": "pass" if verification["verified"] else "fail",
            "attempts": len(previous_attempts),
            "confidence": verification.get("confidence", 0),
            "time_seconds": round(task_time, 2),
            "command": last_command,
            "output": last_output[:300],
            "verification": verification,
            "history": previous_attempts,
        }

    def _calculate_summary(self, results: List[Dict], total_time: float) -> Dict:
        """Calcula métricas agregadas de la suite."""
        passed = sum(1 for r in results if r["status"] == "pass")
        failed = sum(1 for r in results if r["status"] == "fail")
        errors = sum(1 for r in results if r["status"] == "error")
        total = len(results)

        attempts = [r["attempts"] for r in results]
        confidences = [r["confidence"] for r in results]
        times = [r["time_seconds"] for r in results]

        # Por categoría
        by_category = {}
        for r in results:
            cat = r["category"]
            if cat not in by_category:
                by_category[cat] = {"total": 0, "passed": 0}
            by_category[cat]["total"] += 1
            if r["status"] == "pass":
                by_category[cat]["passed"] += 1

        for cat in by_category:
            d = by_category[cat]
            d["pass_rate"] = d["passed"] / d["total"] if d["total"] else 0

        # Por dificultad
        by_difficulty = {}
        for r in results:
            diff = r["difficulty"]
            if diff not in by_difficulty:
                by_difficulty[diff] = {"total": 0, "passed": 0}
            by_difficulty[diff]["total"] += 1
            if r["status"] == "pass":
                by_difficulty[diff]["passed"] += 1

        for diff in by_difficulty:
            d = by_difficulty[diff]
            d["pass_rate"] = d["passed"] / d["total"] if d["total"] else 0

        # Tareas que fallaron
        failures = [
            {"id": r["id"], "goal": r["goal"], "command": r["command"][:60]}
            for r in results if r["status"] != "pass"
        ]

        # Specification gaming detectado
        gaming_cases = [
            {"id": r["id"], "goal": r["goal"], "command": r["command"][:60]}
            for r in results
            if r.get("verification", {}).get("gaming_detected", False)
        ]

        return {
            "total": total,
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "pass_rate": passed / total if total else 0,
            "avg_attempts": sum(attempts) / len(attempts) if attempts else 0,
            "avg_confidence": sum(confidences) / len(confidences) if confidences else 0,
            "avg_time_per_task": sum(times) / len(times) if times else 0,
            "total_time": round(total_time, 2),
            "by_category": by_category,
            "by_difficulty": by_difficulty,
            "failures": failures,
            "gaming_cases": gaming_cases,
        }

    def _save_run(self, result: Dict):
        """Guarda el resultado completo en data/runs/{run_id}.json."""
        filepath = os.path.join(RUNS_DIR, f"{result['run_id']}.json")
        os.makedirs(os.path.dirname(filepath), exist_ok=True)

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)

        logger.info(f"💾 Resultados guardados en: {filepath}")

    def _print_summary(self, summary: Dict, total_time: float):
        """Imprime resumen en consola."""
        print("\n" + "═" * 60)
        print("  SOMA Agent — Benchmark Summary")
        print("═" * 60)

        rate = summary["pass_rate"]
        icon = "🏆" if rate >= 0.9 else "✅" if rate >= 0.7 else "⚠️" if rate >= 0.5 else "❌"
        print(f"\n  {icon} Pass Rate:       {rate:.0%} ({summary['passed']}/{summary['total']})")
        print(f"  📊 Avg Attempts:    {summary['avg_attempts']:.1f}")
        print(f"  🎯 Avg Confidence:  {summary['avg_confidence']:.0%}")
        print(f"  ⏱️  Total Time:      {total_time:.1f}s")
        print(f"  ⏱️  Avg Time/Task:   {summary['avg_time_per_task']:.1f}s")

        print(f"\n  By Category:")
        for cat, data in summary["by_category"].items():
            bar = "█" * int(data["pass_rate"] * 10) + "░" * (10 - int(data["pass_rate"] * 10))
            print(f"    {cat:15s} {bar} {data['pass_rate']:.0%} ({data['passed']}/{data['total']})")

        print(f"\n  By Difficulty:")
        for diff, data in summary["by_difficulty"].items():
            bar = "█" * int(data["pass_rate"] * 10) + "░" * (10 - int(data["pass_rate"] * 10))
            print(f"    {diff:15s} {bar} {data['pass_rate']:.0%} ({data['passed']}/{data['total']})")

        if summary["failures"]:
            print(f"\n  Failures:")
            for f in summary["failures"]:
                print(f"    ❌ {f['id']}: {f['goal'][:50]}")

        if summary.get("gaming_cases"):
            print(f"\n  🎭 Specification Gaming Detected:")
            for g in summary["gaming_cases"]:
                print(f"    🎭 {g['id']}: {g['goal'][:50]}")
                print(f"       Comando: {g['command']}")

        print("\n" + "═" * 60)