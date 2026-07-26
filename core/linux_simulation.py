"""
LinuxSimulation: Loop principal para ejecutar tareas Linux.

Orquesta sandbox, agent, executor, verifier en un loop attempt-based
(no tick-based como SOMA ficción).

Referencia: 01_PRE_IMPLEMENTACION_EXHAUSTIVA.md §2, §7
"""

from typing import Dict
from pathlib import Path
import json
import time
import logging

logger = logging.getLogger(__name__)


class LinuxSimulation:
    """
    Orquesta todos los componentes: sandbox, agent, executor, verifier.
    
    Patrón: adaptar la arquitectura de simulation.py (ficción)
    para ejecutar tareas reales sobre Linux.
    
    Flujo:
        for attempt in range(max_attempts):
            1. sandbox.observe() → contexto visual
            2. agent.decide() via LLM → comando
            3. executor.execute() → salida
            4. verifier.verify() → ¿éxito?
            5. if éxito: break
            6. agent.learn() → guardar en memoria
            7. sandbox.reset() → volver a inicio
    """
    
    def __init__(
        self,
        task_spec: Dict,
        agent,
        sandbox,
        executor,
        verifier,
        max_attempts: int = 10,
        max_time: int = 300
    ):
        """
        Inicializa simulación.
        
        Args:
            task_spec: dict con spec de la tarea (YAML parseado)
            agent: LinuxAgent (con memoria, identidad, etc.)
            sandbox: Sandbox limpio (NOT started aún)
            executor: Executor (con sandbox vinculado)
            verifier: Verifier (con checks de tarea)
            max_attempts: máximo intentos antes de fracasar
            max_time: timeout total en segundos
        
        Atributos:
            self.task_spec: dict
            self.agent: LinuxAgent
            self.sandbox: Sandbox
            self.executor: Executor
            self.verifier: Verifier
            self.max_attempts: int
            self.max_time: int
            self.start_time: float | None (cuando inició)
            self.ticks: list[dict] (histórico de intentos)
            self.outcome: str | None ("success" | "failure" | "timeout")
        """
        # TODO: Implementar en Fase 5.1
        pass
    
    def run(self) -> Dict:
        """
        Ejecuta la simulación hasta que termine.
        
        Flujo:
            1. Armar summary inicial
            2. sandbox.start()
            3. Loop por intentos (hasta max_attempts o éxito):
               a. sandbox.observe() → contexto
               b. agent.build_user_prompt_for_linux() → prompt
               c. llm.decide(prompt) → salida del LLM
               d. executor.execute_command() → ejecuta + captura
               e. verifier.verify() → ¿pasó?
               f. if pasó:
                    outcome = "success"
                    break
                  else:
                    agent.record_execution() → guardar en memoria
                    sandbox.reset() → volver a estado limpio
                    sleep(1) → pequeño delay antes de reintentar
            4. sandbox.teardown()
            5. Generar summary.json
            6. Retornar resultado
        
        Returns (dict):
            {
                "task_id": str,
                "outcome": "success" | "failure" | "timeout",
                "attempts": int (cuántos intentos hizo),
                "time_elapsed": float,
                "final_verification": dict,
                "ticks": list[dict],
                "agent_final_state": dict
            }
        
        Raises:
            RuntimeError: si algo crítico falla (sandbox no arranca)
        """
        # TODO: Implementar en Fase 5.2
        pass
    
    def _step(self, attempt: int) -> Dict:
        """
        UN intento: observar → decidir → ejecutar → verificar.
        
        Args:
            attempt: número de intento (1-based)
        
        Returns (dict con datos del tick):
            {
                "attempt": int,
                "timestamp": datetime ISO,
                "observation": sandbox.observe(),
                "llm_output": salida raw del LLM,
                "parsed_command": comando parseado,
                "execution": resultado de executor,
                "verification": resultado de verifier,
                "agent_learned": bool (si se guardó en memoria)
            }
        """
        # TODO: Implementar en Fase 5.3
        pass
    
    def save_logs(self, output_dir: Path):
        """
        Persiste resultados a disco.
        
        Archivo 1: ticks.jsonl
            Una línea por tick (línea es JSON)
            Mismo formato que SOMA ficción (retrocompatibilidad)
        
        Archivo 2: summary.json
            {
                "task_id": str,
                "outcome": str,
                "attempts": int,
                "time_elapsed": float,
                "success": bool,
                "agent_name": str,
                "timestamp": datetime ISO,
                "command_line_used": str (para reproducir)
            }
        
        Args:
            output_dir: Path donde guardar (ej: logs/linux_task_001_20260722_094502)
        
        Raises:
            OSError: si no se puede escribir a disco
        """
        # TODO: Implementar en Fase 5.4
        pass
