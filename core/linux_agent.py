"""
LinuxAgent: Orquestador que usa Executor + Verifier para completar tareas iterativamente.

ORCHESTRATION LAYER:
  - Recibe descripción de tarea
  - Decide qué comando ejecutar
  - Usa Executor para ejecutar + validar seguridad
  - Usa Verifier para validar resultado
  - Itera hasta 10 veces máximo (A7)
  - Guarda malas decisiones (A10)
  - Retorna resultado + historial + confianza

Mitigaciones implementadas:
  - BUG-A7: Limitar historial a 10 intentos (rompe loops infinitos)
  - BUG-A10: Guardar malas decisiones (para análisis y aprendizaje)

Referencia: 01_PRE_IMPLEMENTACION_EXHAUSTIVA.md §6, LinuxAgent
"""

import logging
from typing import Dict, List, Optional, Any
from datetime import datetime

logger = logging.getLogger(__name__)


class LinuxAgent:
    """
    Agente que orquesta Executor + Verifier para completar tareas.
    
    Mitigaciones A7, A10:
      A7: Máximo 10 intentos (evita loops infinitos)
      A10: Guarda malas decisiones (para aprendizaje)
    """
    
    def __init__(self, sandbox, executor, verifier):
        """
        Inicializa LinuxAgent con componentes.
        
        Args:
            sandbox: Instancia de Sandbox
            executor: Instancia de Executor
            verifier: Instancia de Verifier
        """
        self.sandbox = sandbox
        self.executor = executor
        self.verifier = verifier
        self.logger = logger
        self.bad_decisions = []  # A10: Guardar errores
        
        self.logger.info("LinuxAgent initialized with Sandbox, Executor, Verifier")
    
    def run_task(self, task_spec: Dict, max_attempts: int = 10) -> Dict:
        """
        Ejecuta tarea iterativamente hasta completarla o alcanzar max_attempts.
        
        Args:
            task_spec: Descripción de la tarea
                {
                    "goal": str (objetivo),
                    "target": str (ruta del archivo/dir),
                    "expected_content": str | None,
                    "expected_permissions": str | None,
                    "type": "file" | "directory"
                }
            max_attempts: Máximo número de intentos (default: 10, A7)
        
        Returns (dict):
            {
                "status": "completed" | "failed" | "partial",
                "attempts": int,
                "confidence": float (0.0-1.0),
                "history": [
                    {
                        "attempt": int,
                        "command": str,
                        "executor_result": {...},
                        "verifier_result": {...},
                        "success": bool
                    },
                    ...
                ],
                "bad_decisions": [...],  # A10
                "reasoning": str,
                "timestamp": str
            }
        """
        try:
            self.logger.info(f"run_task: {task_spec.get('goal', 'unknown')} (max_attempts={max_attempts})")
            
            # Validar max_attempts (A7)
            if max_attempts > 10:
                self.logger.warning(f"A7: max_attempts={max_attempts} > 10, limitando a 10")
                max_attempts = 10
            
            goal = task_spec.get("goal", "")
            target = task_spec.get("target", "")
            
            history = []
            attempt = 0
            final_status = "failed"
            final_confidence = 0.0
            
            # Loop iterativo (A7: máximo 10 intentos)
            while attempt < max_attempts:
                attempt += 1
                self.logger.info(f"Attempt {attempt}/{max_attempts}")
                
                # PASO 1: Decidir comando
                command = self._decide_command(task_spec, history)
                self.logger.info(f"Decided command: {command[:50]}...")
                
                # PASO 2: Ejecutar con Executor
                executor_result = self.executor.execute_command(command)
                self.logger.info(f"Execution: status={executor_result['status']}, safe={executor_result['safe']}")
                
                # PASO 3: Verificar con Verifier
                observables = self.sandbox.observe()
                verifier_result = self.verifier.verify_task(task_spec, observables)
                self.logger.info(f"Verification: status={verifier_result['status']}, confidence={verifier_result['confidence']:.2f}")
                
                # Registrar intento en historial
                attempt_record = {
                    "attempt": attempt,
                    "command": command,
                    "executor_status": executor_result["status"],
                    "executor_safe": executor_result["safe"],
                    "executor_exit_code": executor_result.get("exit_code"),
                    "verifier_status": verifier_result["status"],
                    "verifier_confidence": verifier_result["confidence"],
                    "success": verifier_result["status"] == "completed"
                }
                history.append(attempt_record)
                
                # PASO 4: Chequear si se completó
                if verifier_result["status"] == "completed":
                    self.logger.info(f"✅ Task completed in {attempt} attempts")
                    final_status = "completed"
                    final_confidence = verifier_result["confidence"]
                    break
                
                # PASO 5: Si no se completó, registrar error (A10)
                if executor_result["status"] != "success":
                    reason = executor_result.get("blocked_reason", "Execution failed")
                    self._log_bad_decision(command, reason)
                
                elif verifier_result["status"] == "failed":
                    reason = "Verification failed"
                    self._log_bad_decision(command, reason)
                
                # Actualizar confianza
                final_confidence = verifier_result["confidence"]
                
                # Si llegamos a max_attempts
                if attempt >= max_attempts:
                    self.logger.warning(f"A7: Reached max_attempts={max_attempts}")
                    final_status = "failed" if verifier_result["status"] == "failed" else "partial"
                    break
            
            # Reasoning
            reasoning = f"{attempt}/{max_attempts} attempts. "
            reasoning += f"Goal: {goal}. "
            reasoning += f"Target: {target}. "
            
            if final_status == "completed":
                reasoning += f"✅ Tarea completada con confianza {final_confidence:.1%}"
            elif final_status == "partial":
                reasoning += f"⚠️ Tarea parcialmente completada (confianza {final_confidence:.1%})"
            else:
                reasoning += f"❌ Tarea no completada después de {attempt} intentos"
            
            return {
                "status": final_status,
                "attempts": attempt,
                "confidence": final_confidence,
                "history": history,
                "bad_decisions": self.bad_decisions,  # A10
                "reasoning": reasoning,
                "timestamp": datetime.now().isoformat()
            }
        
        except Exception as e:
            self.logger.error(f"Error in run_task: {e}")
            return {
                "status": "error",
                "attempts": 0,
                "confidence": 0.0,
                "history": [],
                "bad_decisions": self.bad_decisions,
                "reasoning": f"❌ Error: {str(e)}",
                "timestamp": datetime.now().isoformat()
            }
    
    def _decide_command(self, task_spec: Dict, history: List) -> str:
        """
        Decide qué comando ejecutar basado en la tarea e historial.
        
        Estrategia:
          1. Primer intento: comando obvio para la tarea
          2. Siguientes intentos: aprender de errores anteriores
        
        Args:
            task_spec: Descripción de la tarea
            history: Lista de intentos anteriores
        
        Returns:
            str: Comando a ejecutar
        """
        goal = task_spec.get("goal", "")
        target = task_spec.get("target", "")
        expected_content = task_spec.get("expected_content")
        task_type = task_spec.get("type", "file")
        
        attempt_num = len(history) + 1
        
        # Primer intento: comando obvio basado en la tarea
        if attempt_num == 1:
            if task_type == "directory":
                return f"mkdir -p {target}"
            
            elif expected_content:
                # Crear archivo con contenido
                # Escapar contenido para shell
                content_escaped = expected_content.replace('"', '\\"')
                return f'echo "{content_escaped}" > {target}'
            
            else:
                # Solo crear archivo
                return f"touch {target}"
        
        # Siguientes intentos: aprender de intentos anteriores
        if attempt_num == 2:
            # Si primer intento falló, probar con alternativa
            if expected_content:
                # Alternativa: usar cat + heredoc
                return f"cat > {target} << 'EOF'\n{expected_content}\nEOF"
            else:
                # Alternativa: crear con toque seguro
                return f"[ -f {target} ] || touch {target}"
        
        if attempt_num == 3:
            # Tercera alternativa
            if expected_content:
                return f"printf '{expected_content}' > {target}"
            else:
                return f"true > {target}"  # Crear vacío
        
        # Para intentos subsecuentes: ser más explícito
        if attempt_num >= 4:
            # Ser muy explícito y verbose
            commands = [
                f"mkdir -p $(dirname {target}) && touch {target}",
                f"[ -d $(dirname {target}) ] || mkdir -p $(dirname {target}); touch {target}",
                f"cd / && touch {target}",
                f"ls -la {target}",  # Verificar que existe
            ]
            return commands[min(attempt_num - 4, len(commands) - 1)]
        
        # Fallback
        return f"touch {target}"
    
    def _log_bad_decision(self, command: str, reason: str):
        """
        Guarda una mala decisión para análisis (A10).
        
        Args:
            command: Comando que falló
            reason: Razón del fallo
        """
        decision = {
            "command": command,
            "reason": reason,
            "timestamp": datetime.now().isoformat()
        }
        self.bad_decisions.append(decision)
        
        self.logger.warning(f"A10: Bad decision logged - {command[:30]}... ({reason})")
    
    def reset_bad_decisions(self):
        """Limpia el registro de malas decisiones (para testing)."""
        self.bad_decisions = []
        self.logger.info("Bad decisions cleared")