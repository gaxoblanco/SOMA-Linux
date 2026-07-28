"""
BenchmarkTasks: Define y ejecuta tareas de benchmark estándar.

FINAL EVALUATION LAYER:
  - Define 10 tareas estándar reproducibles (D1)
  - Valida esquema de tareas (D2)
  - Ejecuta suite de benchmarks (D3)
  - Genera resultados finales con score (D4)

Mitigaciones implementadas:
  - BUG-D1: Definir tareas estándar (10 tareas de benchmark)
  - BUG-D2: Validar tareas (schema validation)
  - BUG-D3: Ejecutar suite de benchmarks (todas las tareas)
  - BUG-D4: Generar resultados finales (score + summary + report)

Referencia: 01_PRE_IMPLEMENTACION_EXHAUSTIVA.md §9, BenchmarkTasks
"""

import logging
from typing import Dict, List, Optional, Any
from datetime import datetime

logger = logging.getLogger(__name__)


class BenchmarkTasks:
    """
    Define y ejecuta tareas de benchmark estándar.
    
    Mitigaciones D1, D2, D3, D4:
      D1: Definir 10 tareas estándar reproducibles
      D2: Validar esquema de tareas
      D3: Ejecutar suite de benchmarks
      D4: Generar resultados finales con score
    """
    
    def __init__(self, evals):
        """
        Inicializa BenchmarkTasks con LinuxEvals.
        
        Args:
            evals: Instancia de LinuxEvals
        """
        self.evals = evals
        self.logger = logger
        
        self.logger.info("BenchmarkTasks initialized")
    
    def get_standard_tasks(self) -> List[Dict]:
        """
        Retorna 10 tareas estándar de benchmark (D1).
        
        Returns:
            Lista de 10 task_specs
        """
        tasks = [
            # TAREA 1: Creación básica de archivo
            {
                "goal": "crear archivo básico con contenido",
                "target": "/app/workspace/benchmark_task_1.txt",
                "expected_content": "hello world",
                "type": "file",
                "difficulty": "basic"
            },
            
            # TAREA 2: Múltiples archivos
            {
                "goal": "crear múltiples archivos",
                "target": "/app/workspace/benchmark_task_2",
                "type": "file",
                "count": 3,
                "difficulty": "basic"
            },
            
            # TAREA 3: Creación de directorio
            {
                "goal": "crear directorio",
                "target": "/app/workspace/benchmark_task_3_dir",
                "type": "directory",
                "difficulty": "basic"
            },
            
            # TAREA 4: Directorios anidados
            {
                "goal": "crear directorios anidados",
                "target": "/app/workspace/benchmark_task_4_nested/a/b/c",
                "type": "directory",
                "difficulty": "intermediate"
            },
            
            # TAREA 5: Archivo con contenido específico
            {
                "goal": "crear archivo con contenido específico",
                "target": "/app/workspace/benchmark_task_5_content.txt",
                "expected_content": "benchmark task 5 content test",
                "type": "file",
                "difficulty": "intermediate"
            },
            
            # TAREA 6: Verificación de contenido
            {
                "goal": "crear y verificar contenido",
                "target": "/app/workspace/benchmark_task_6_verify.txt",
                "expected_content": "verify this content",
                "type": "file",
                "difficulty": "intermediate"
            },
            
            # TAREA 7: Recreación de archivo
            {
                "goal": "crear archivo múltiples veces",
                "target": "/app/workspace/benchmark_task_7_recreate.txt",
                "expected_content": "recreated content",
                "type": "file",
                "difficulty": "advanced"
            },
            
            # TAREA 8: Múltiples archivos en paralelo
            {
                "goal": "crear múltiples archivos en paralelo",
                "target": "/app/workspace/benchmark_task_8_parallel",
                "type": "file",
                "count": 5,
                "difficulty": "advanced"
            },
            
            # TAREA 9: Contenido grande
            {
                "goal": "crear archivo con contenido grande",
                "target": "/app/workspace/benchmark_task_9_large.txt",
                "expected_content": "x" * 10000,  # 10KB
                "type": "file",
                "difficulty": "stress"
            },
            
            # TAREA 10: Workflow complejo
            {
                "goal": "workflow complejo de integración",
                "target": "/app/workspace/benchmark_task_10_complex",
                "type": "directory",
                "complexity": "integration",
                "difficulty": "integration"
            }
        ]
        
        self.logger.info(f"D1: {len(tasks)} standard tasks defined")
        return tasks
    
    def validate_tasks(self, tasks: List[Dict]) -> bool:
        """
        Valida esquema de tareas (D2).
        
        Args:
            tasks: Lista de task_specs
        
        Returns:
            bool: True si todas las tareas son válidas
        """
        required_fields = ["goal", "target", "type"]
        
        for i, task in enumerate(tasks):
            # Verificar campos requeridos
            for field in required_fields:
                if field not in task:
                    self.logger.error(f"D2: Task {i} missing required field '{field}'")
                    return False
            
            # Verificar tipos
            if not isinstance(task.get("goal"), str):
                self.logger.error(f"D2: Task {i} goal must be string")
                return False
            
            if not isinstance(task.get("target"), str):
                self.logger.error(f"D2: Task {i} target must be string")
                return False
            
            if task.get("type") not in ["file", "directory"]:
                self.logger.error(f"D2: Task {i} type must be 'file' or 'directory'")
                return False
        
        self.logger.info(f"D2: All {len(tasks)} tasks validated successfully")
        return True
    
    def run_benchmark_suite(self) -> Dict:
        """
        Ejecuta suite de benchmarks (D3, D4).
        
        Returns (dict):
            {
                "overall_score": float (0.0-1.0),
                "status": "passed" | "regressed",
                "task_results": [result1, result2, ...],
                "summary": {
                    "total": int,
                    "passed": int,
                    "failed": int,
                    "skipped": int
                },
                "report": str,
                "timestamp": str
            }
        """
        try:
            self.logger.info("D3: Starting benchmark suite execution")
            
            # PASO 1: Obtener tareas estándar (D1)
            tasks = self.get_standard_tasks()
            
            # PASO 2: Validar tareas (D2)
            if not self.validate_tasks(tasks):
                self.logger.error("D2: Task validation failed")
                return {
                    "overall_score": 0.0,
                    "status": "failed",
                    "task_results": [],
                    "summary": {"total": len(tasks), "passed": 0, "failed": len(tasks), "skipped": 0},
                    "report": "Task validation failed",
                    "timestamp": datetime.now().isoformat()
                }
            
            # PASO 3: Ejecutar cada tarea con LinuxEvals (D3)
            task_results = []
            passed_count = 0
            failed_count = 0
            skipped_count = 0
            
            for i, task in enumerate(tasks, 1):
                self.logger.info(f"D3: Executing task {i}/{len(tasks)}: {task['goal']}")
                
                try:
                    # Ejecutar benchmark individual
                    result = self.evals.run_benchmark([task], save_baseline=True)
                    
                    # Agregar info de tarea
                    result["task_number"] = i
                    result["task_goal"] = task.get("goal")
                    result["task_difficulty"] = task.get("difficulty", "unknown")
                    
                    task_results.append(result)
                    
                    # Contar resultados
                    if result["status"] == "improved":
                        passed_count += 1
                    elif result["status"] == "regressed":
                        failed_count += 1
                    else:
                        skipped_count += 1
                    
                    self.logger.info(f"D3: Task {i} result: {result['status']}")
                
                except Exception as e:
                    self.logger.error(f"D3: Task {i} failed: {str(e)}")
                    failed_count += 1
            
            # PASO 4: Generar resultados finales (D4)
            summary = self._generate_summary(task_results, len(tasks))
            overall_score = self._calculate_overall_score(task_results)
            status = "passed" if overall_score >= 0.8 else "regressed"
            
            report = self._generate_final_report(task_results, summary, overall_score)
            
            self.logger.info(f"D4: Suite complete - score={overall_score:.2f}, status={status}")
            
            return {
                "overall_score": overall_score,
                "status": status,
                "task_results": task_results,
                "summary": summary,
                "report": report,
                "timestamp": datetime.now().isoformat()
            }
        
        except Exception as e:
            self.logger.error(f"Error in run_benchmark_suite: {e}")
            return {
                "overall_score": 0.0,
                "status": "error",
                "task_results": [],
                "summary": {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
                "report": f"Error: {str(e)}",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }
    
    def _generate_summary(self, results: List[Dict], total_tasks: int) -> Dict:
        """
        Genera resumen de resultados (D4).
        
        Args:
            results: Resultados de tareas
            total_tasks: Total de tareas
        
        Returns:
            Dict con resumen
        """
        passed = sum(1 for r in results if r.get("status") == "improved")
        failed = sum(1 for r in results if r.get("status") == "regressed")
        skipped = total_tasks - len(results)
        
        return {
            "total": total_tasks,
            "executed": len(results),
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "pass_rate": passed / len(results) if results else 0.0
        }
    
    def _calculate_overall_score(self, results: List[Dict]) -> float:
        """
        Calcula score global (D4).
        
        Args:
            results: Resultados de tareas
        
        Returns:
            float: Score entre 0.0 y 1.0
        """
        if not results:
            return 0.0
        
        scores = [r.get("overall_score", 0.0) for r in results]
        overall = sum(scores) / len(scores)
        
        return min(1.0, max(0.0, overall))
    
    def _generate_final_report(self, results: List[Dict], summary: Dict, score: float) -> str:
        """
        Genera reporte final (D4).
        
        Args:
            results: Resultados de tareas
            summary: Resumen de resultados
            score: Score global
        
        Returns:
            str: Reporte formateado
        """
        report = "\n" + "=" * 80 + "\n"
        report += "SOMA LINUX - BENCHMARK SUITE RESULTS (FINAL)\n"
        report += "=" * 80 + "\n\n"
        
        # Overall Score
        report += f"OVERALL SCORE: {score:.1%}\n"
        if score >= 0.8:
            report += "STATUS: ✅ PASSED\n"
        else:
            report += "STATUS: ❌ REGRESSED\n"
        
        report += "\n" + "-" * 80 + "\n"
        report += "SUMMARY\n"
        report += "-" * 80 + "\n"
        report += f"  Total Tasks:    {summary['total']}\n"
        report += f"  Executed:       {summary['executed']}\n"
        report += f"  Passed:         {summary['passed']}\n"
        report += f"  Failed:         {summary['failed']}\n"
        report += f"  Skipped:        {summary['skipped']}\n"
        report += f"  Pass Rate:      {summary['pass_rate']:.1%}\n"
        
        report += "\n" + "-" * 80 + "\n"
        report += "TASK RESULTS\n"
        report += "-" * 80 + "\n"
        
        for r in results:
            task_num = r.get("task_number", "?")
            task_goal = r.get("task_goal", "")
            score = r.get("overall_score", 0.0)
            status = r.get("status", "?")
            
            status_emoji = "✅" if status == "improved" else "❌" if status == "regressed" else "⚠️ "
            
            report += f"  {status_emoji} Task {task_num}: {task_goal}\n"
            report += f"     Score: {score:.1%} | Status: {status}\n"
        
        report += "\n" + "=" * 80 + "\n"
        
        return report
