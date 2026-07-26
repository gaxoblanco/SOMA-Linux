"""
LinuxSimulation: Ejecuta múltiples tareas usando LinuxAgent y genera reportes.

ORCHESTRATION LAYER (Multiple tasks):
  - Recibe lista de tareas
  - Ejecuta cada una con LinuxAgent
  - Respeta timeout global (B2)
  - Maneja errores y continúa (B3)
  - Limita número de tareas (B4)
  - Calcula y retorna métricas (B5)

Mitigaciones implementadas:
  - BUG-B2: Timeout global para evitar ejecuciones largas
  - BUG-B3: Error handling (continúa aunque una tarea falle)
  - BUG-B4: Limitar número de tareas (máximo 100)
  - BUG-B5: Reportes con información útil (métricas + resultados)

Referencia: 01_PRE_IMPLEMENTACION_EXHAUSTIVA.md §7, Simulation
"""

import logging
import time
from typing import Dict, List, Optional, Any
from datetime import datetime

logger = logging.getLogger(__name__)


class LinuxSimulation:
    """
    Ejecuta múltiples tareas con LinuxAgent y genera reportes de desempeño.
    
    Mitigaciones B2, B3, B4, B5:
      B2: Timeout global (evita ejecuciones largas)
      B3: Error handling (continúa aunque una tarea falle)
      B4: Limitar tareas (máximo 100)
      B5: Reportes con métricas detalladas
    """
    
    def __init__(self, agent):
        """
        Inicializa LinuxSimulation con LinuxAgent.
        
        Args:
            agent: Instancia de LinuxAgent
        """
        self.agent = agent
        self.logger = logger
        
        self.logger.info("LinuxSimulation initialized with LinuxAgent")
    
    def run_simulation(self, tasks: List[Dict], timeout: int = 300, max_tasks: int = 100) -> Dict:
        """
        Ejecuta múltiples tareas iterativamente.
        
        Args:
            tasks: Lista de task_specs
                [
                    {"goal": "...", "target": "...", "type": "file", ...},
                    {"goal": "...", "target": "...", "type": "directory", ...},
                    ...
                ]
            timeout: Timeout total en segundos (default: 300s = 5min, B2)
            max_tasks: Máximo número de tareas a ejecutar (default: 100, B4)
        
        Returns (dict):
            {
                "status": "completed" | "partial" | "failed",
                "metrics": {
                    "total_tasks": int,
                    "tasks_completed": int,
                    "tasks_failed": int,
                    "tasks_skipped": int,
                    "success_rate": float (0.0-1.0),
                    "avg_attempts": float,
                    "avg_confidence": float,
                    "total_time": float,
                    "interrupted_by_timeout": bool
                },
                "results": [task_result1, task_result2, ...],
                "timestamp": str
            }
        """
        try:
            self.logger.info(f"run_simulation: {len(tasks)} tasks (timeout={timeout}s, max_tasks={max_tasks})")
            
            # B4: Limitar número de tareas
            tasks_to_run = tasks[:max_tasks]
            skipped_tasks = max(0, len(tasks) - max_tasks)
            
            if skipped_tasks > 0:
                self.logger.warning(f"B4: {skipped_tasks} tasks skipped (max={max_tasks})")
            
            # Inicializar tracking
            results = []
            start_time = time.time()
            interrupted_by_timeout = False
            
            # Ejecutar cada tarea (B2: respetando timeout)
            for i, task_spec in enumerate(tasks_to_run, 1):
                elapsed_time = time.time() - start_time
                remaining_time = timeout - elapsed_time
                
                # B2: Verificar timeout global
                if elapsed_time >= timeout:
                    self.logger.warning(f"B2: Global timeout exceeded ({elapsed_time:.1f}s >= {timeout}s)")
                    interrupted_by_timeout = True
                    break
                
                # B2: Si quedan menos de 2s, no iniciar nueva tarea
                if remaining_time < 2:
                    self.logger.warning(f"B2: Not enough time for next task ({remaining_time:.1f}s < 2s)")
                    interrupted_by_timeout = True
                    break
                
                self.logger.info(f"Task {i}/{len(tasks_to_run)}: {task_spec.get('goal', 'unknown')}")
                
                # B3: Error handling - ejecutar con try/except
                try:
                    task_result = self.agent.run_task(task_spec, max_attempts=10)
                    task_result["task_index"] = i
                    task_result["task_goal"] = task_spec.get("goal", "")
                    task_result["task_target"] = task_spec.get("target", "")
                    results.append(task_result)
                    
                    self.logger.info(f"Task {i} result: {task_result['status']} (confidence={task_result['confidence']:.2f})")
                
                except Exception as e:
                    # B3: Registra error pero continúa con siguiente tarea
                    self.logger.error(f"B3: Task {i} error: {str(e)}")
                    
                    error_result = {
                        "task_index": i,
                        "task_goal": task_spec.get("goal", ""),
                        "task_target": task_spec.get("target", ""),
                        "status": "error",
                        "confidence": 0.0,
                        "attempts": 0,
                        "history": [],
                        "error": str(e),
                        "timestamp": datetime.now().isoformat()
                    }
                    results.append(error_result)
            
            # Calcular métricas (B5)
            total_time = time.time() - start_time
            metrics = self._calculate_metrics(results, len(tasks), total_time, interrupted_by_timeout)
            
            # Determinar status
            if interrupted_by_timeout:
                status = "partial"
            elif metrics["success_rate"] == 1.0:
                status = "completed"
            elif metrics["success_rate"] > 0:
                status = "partial"
            else:
                status = "failed"
            
            self.logger.info(f"Simulation complete: {status}, {metrics['tasks_completed']}/{len(tasks_to_run)} completed")
            
            return {
                "status": status,
                "metrics": metrics,
                "results": results,
                "timestamp": datetime.now().isoformat()
            }
        
        except Exception as e:
            self.logger.error(f"Error in run_simulation: {e}")
            return {
                "status": "error",
                "metrics": {
                    "total_tasks": len(tasks),
                    "tasks_completed": 0,
                    "tasks_failed": 0,
                    "tasks_skipped": 0,
                    "success_rate": 0.0,
                    "avg_attempts": 0.0,
                    "avg_confidence": 0.0,
                    "total_time": 0.0,
                    "interrupted_by_timeout": False
                },
                "results": [],
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }
    
    def _calculate_metrics(self, results: List[Dict], total_tasks: int, total_time: float, 
                          interrupted: bool) -> Dict:
        """
        Calcula estadísticas de desempeño (B5).
        
        Args:
            results: Lista de resultados de tareas
            total_tasks: Total de tareas solicitadas
            total_time: Tiempo total en segundos
            interrupted: Si fue interrumpido por timeout
        
        Returns:
            {
                "total_tasks": int,
                "tasks_completed": int,
                "tasks_failed": int,
                "tasks_skipped": int,
                "success_rate": float,
                "avg_attempts": float,
                "avg_confidence": float,
                "total_time": float,
                "interrupted_by_timeout": bool
            }
        """
        completed = sum(1 for r in results if r.get("status") == "completed")
        failed = sum(1 for r in results if r.get("status") in ["failed", "error"])
        skipped = total_tasks - len(results)
        
        # Attempts y confidence (solo tareas ejecutadas)
        attempts = [r.get("attempts", 0) for r in results if "attempts" in r]
        confidences = [r.get("confidence", 0.0) for r in results if "confidence" in r]
        
        avg_attempts = sum(attempts) / len(attempts) if attempts else 0.0
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0
        success_rate = completed / len(results) if results else 0.0
        
        return {
            "total_tasks": total_tasks,
            "tasks_executed": len(results),
            "tasks_completed": completed,
            "tasks_failed": failed,
            "tasks_skipped": skipped,
            "success_rate": success_rate,
            "avg_attempts": avg_attempts,
            "avg_confidence": avg_confidence,
            "total_time": total_time,
            "interrupted_by_timeout": interrupted
        }
    
    def _format_report(self, metrics: Dict, results: List[Dict]) -> str:
        """
        Formatea reporte legible (B5).
        
        Args:
            metrics: Métricas de desempeño
            results: Lista de resultados
        
        Returns:
            str: Reporte formateado
        """
        report = "\n" + "=" * 80 + "\n"
        report += "SIMULATION REPORT\n"
        report += "=" * 80 + "\n\n"
        
        # Encabezado
        report += f"Total Tasks: {metrics['total_tasks']}\n"
        report += f"Tasks Executed: {metrics['tasks_executed']}\n"
        report += f"Success Rate: {metrics['success_rate']:.1%}\n"
        report += f"Avg Attempts: {metrics['avg_attempts']:.1f}\n"
        report += f"Avg Confidence: {metrics['avg_confidence']:.1%}\n"
        report += f"Total Time: {metrics['total_time']:.1f}s\n"
        
        if metrics['interrupted_by_timeout']:
            report += "⚠️  INTERRUPTED BY TIMEOUT\n"
        
        report += "\n" + "-" * 80 + "\n"
        report += "DETAILED RESULTS\n"
        report += "-" * 80 + "\n\n"
        
        # Resultados
        for r in results:
            idx = r.get("task_index", "?")
            goal = r.get("task_goal", "")
            status = r.get("status", "?")
            conf = r.get("confidence", 0.0)
            attempts = r.get("attempts", 0)
            
            status_emoji = "✅" if status == "completed" else "❌" if status in ["failed", "error"] else "⚠️ "
            
            report += f"{status_emoji} Task {idx}: {goal}\n"
            report += f"   Status: {status} | Attempts: {attempts} | Confidence: {conf:.1%}\n\n"
        
        report += "=" * 80 + "\n"
        
        return report