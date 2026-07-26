"""
Verifier: Valida que la tarea se completó correctamente.

VALIDACIÓN LAYER:
  - Chequea existencia de archivos/directorios
  - Valida contenido
  - Verifica permisos
  - Chequea timestamps
  - Retorna confianza (0.0 a 1.0)

Mitigación implementada:
  - BUG-A6: Validación completa (5s/check + 30s total timeout)
            Observables accesibles (pwd, ls, env)
            No binario (confidence score)

Referencia: 01_PRE_IMPLEMENTACION_EXHAUSTIVA.md §5, Verifier
"""

import logging
import re
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class Verifier:
    """
    Valida que la tarea se completó correctamente.
    
    Mitigación A6:
      - Múltiples checks (existencia, contenido, permisos, timestamps)
      - Cada check respeta timeout individual (~5s)
      - Retorna confianza (0.0 a 1.0), no binario
      - Acceso a observables (pwd, ls, env, file listings)
    """
    
    def __init__(self, sandbox):
        """
        Inicializa Verifier con Sandbox.
        
        Args:
            sandbox: Instancia de Sandbox (ya iniciada)
        """
        self.sandbox = sandbox
        self.logger = logger
        self.logger.info("Verifier initialized with Sandbox")
    
    def verify_task(self, task_spec: Dict, observables: Optional[Dict] = None) -> Dict:
        """
        Valida si la tarea se completó correctamente.
        
        Args:
            task_spec: Descripción de la tarea
                {
                    "goal": str (objetivo),
                    "target": str (ruta del archivo/dir),
                    "expected_content": str | None (contenido esperado),
                    "expected_permissions": str | None (permisos esperados),
                    "type": "file" | "directory" | "symlink"
                }
            observables: Observables actuales (opcional, se obtienen si no se pasan)
                {
                    "pwd": str,
                    "ls": str,
                    "env": Dict
                }
        
        Returns (dict):
            {
                "status": "completed" | "failed" | "partial",
                "confidence": float (0.0-1.0),
                "checks": [
                    {
                        "type": "file_exists",
                        "passed": bool,
                        "critical": bool,
                        "duration_seconds": float
                    },
                    ...
                ],
                "details": {
                    "target": str,
                    "goal": str,
                    "critical_checks_passed": int,
                    "total_checks": int,
                    "reasoning": str
                },
                "reasoning": str
            }
        """
        try:
            self.logger.info(f"verify_task: {task_spec.get('goal', 'unknown')}")
            
            # Obtener observables si no se pasaron
            if observables is None:
                observables = self.sandbox.observe()
            
            target = task_spec.get("target", "")
            goal = task_spec.get("goal", "")
            task_type = task_spec.get("type", "file")
            
            # Realizar checks
            checks = []
            
            # CHECK 1: Existencia (crítico)
            if task_type == "file":
                check = self.check_file_exists(target)
            elif task_type == "directory":
                check = self.check_directory_exists(target)
            else:
                check = self.check_file_exists(target)
            
            checks.append(check)
            
            # CHECK 2: Contenido (crítico si se especifica)
            expected_content = task_spec.get("expected_content")
            if expected_content is not None:
                check = self.check_content_match(target, expected_content)
                checks.append(check)
            
            # CHECK 3: Permisos (no crítico)
            expected_perms = task_spec.get("expected_permissions")
            if expected_perms is not None:
                check = self.check_permissions(target, expected_perms)
                checks.append(check)
            
            # CHECK 4: Timestamp reciente (no crítico)
            if task_type == "file":
                check = self.check_recent_modification(target)
                checks.append(check)
            
            # Calcular resultado
            critical_checks = [c for c in checks if c.get("critical", False)]
            critical_passed = sum(1 for c in critical_checks if c.get("passed", False))
            total_checks = len(checks)
            
            # Determinar status y confianza
            if critical_passed == len(critical_checks):
                status = "completed"
                confidence = 0.9 + (0.1 * sum(1 for c in checks if c.get("passed", False)) / total_checks)
            elif critical_passed > 0:
                status = "partial"
                confidence = 0.5 + (0.4 * critical_passed / len(critical_checks))
            else:
                status = "failed"
                confidence = 0.1
            
            # Reasoning
            passed_count = sum(1 for c in checks if c.get("passed", False))
            reasoning = f"{passed_count}/{total_checks} checks passed. "
            reasoning += f"Goal: {goal}. "
            
            if status == "completed":
                reasoning += f"✅ Tarea completada con confianza {confidence:.1%}"
            elif status == "partial":
                reasoning += f"⚠️ Tarea parcialmente completada"
            else:
                reasoning += f"❌ Tarea no completada"
            
            self.logger.info(f"verify_task result: status={status}, confidence={confidence:.2f}")
            
            return {
                "status": status,
                "confidence": confidence,
                "checks": checks,
                "details": {
                    "target": target,
                    "goal": goal,
                    "critical_checks_passed": critical_passed,
                    "critical_checks_total": len(critical_checks),
                    "total_checks": total_checks,
                    "reasoning": reasoning
                },
                "reasoning": reasoning,
                "timestamp": datetime.now().isoformat()
            }
        
        except Exception as e:
            self.logger.error(f"Error in verify_task: {e}")
            return {
                "status": "error",
                "confidence": 0.0,
                "checks": [],
                "details": {
                    "error": str(e)
                },
                "reasoning": f"❌ Error durante validación: {str(e)}",
                "timestamp": datetime.now().isoformat()
            }
    
    def check_file_exists(self, path: str) -> Dict:
        """
        Chequea que archivo existe (A6: validación).
        
        Args:
            path: Ruta del archivo
        
        Returns (dict):
            {
                "type": "file_exists",
                "path": str,
                "passed": bool,
                "critical": bool,
                "duration_seconds": float,
                "details": {...}
            }
        """
        try:
            self.logger.info(f"check_file_exists: {path}")
            
            # Ejecutar test -f (chequea si es archivo regular)
            result = self.sandbox.execute(f"test -f {path} && echo EXISTS || echo MISSING", timeout=5)
            
            exists = "EXISTS" in result["stdout"]
            
            return {
                "type": "file_exists",
                "path": path,
                "passed": exists,
                "critical": True,
                "duration_seconds": result.get("duration_seconds", 0),
                "details": {
                    "exit_code": result["exit_code"],
                    "output": result["stdout"].strip()
                }
            }
        
        except Exception as e:
            self.logger.error(f"check_file_exists error: {e}")
            return {
                "type": "file_exists",
                "path": path,
                "passed": False,
                "critical": True,
                "duration_seconds": 0,
                "details": {"error": str(e)}
            }
    
    def check_directory_exists(self, path: str) -> Dict:
        """
        Chequea que directorio existe (A6: validación).
        
        Args:
            path: Ruta del directorio
        
        Returns (dict):
            Similar a check_file_exists pero para directorios
        """
        try:
            self.logger.info(f"check_directory_exists: {path}")
            
            # Ejecutar test -d (chequea si es directorio)
            result = self.sandbox.execute(f"test -d {path} && echo EXISTS || echo MISSING", timeout=5)
            
            exists = "EXISTS" in result["stdout"]
            
            return {
                "type": "directory_exists",
                "path": path,
                "passed": exists,
                "critical": True,
                "duration_seconds": result.get("duration_seconds", 0),
                "details": {
                    "exit_code": result["exit_code"],
                    "output": result["stdout"].strip()
                }
            }
        
        except Exception as e:
            self.logger.error(f"check_directory_exists error: {e}")
            return {
                "type": "directory_exists",
                "path": path,
                "passed": False,
                "critical": True,
                "duration_seconds": 0,
                "details": {"error": str(e)}
            }
    
    def check_content_match(self, path: str, expected: str) -> Dict:
        """
        Chequea que contenido es correcto (A6: validación).
        
        Args:
            path: Ruta del archivo
            expected: Contenido esperado
        
        Returns (dict):
            {
                "type": "content_match",
                "path": str,
                "passed": bool,
                "critical": bool,
                "duration_seconds": float,
                "details": {...}
            }
        """
        try:
            self.logger.info(f"check_content_match: {path}")
            
            # Leer contenido del archivo
            result = self.sandbox.execute(f"cat {path}", timeout=5)
            
            actual = result["stdout"].strip()
            expected_stripped = expected.strip()
            
            matches = actual == expected_stripped
            
            return {
                "type": "content_match",
                "path": path,
                "passed": matches,
                "critical": True,
                "duration_seconds": result.get("duration_seconds", 0),
                "details": {
                    "expected": expected_stripped[:100],  # Truncar para no ser gigante
                    "actual": actual[:100],
                    "length_expected": len(expected_stripped),
                    "length_actual": len(actual),
                    "exit_code": result["exit_code"]
                }
            }
        
        except Exception as e:
            self.logger.error(f"check_content_match error: {e}")
            return {
                "type": "content_match",
                "path": path,
                "passed": False,
                "critical": True,
                "duration_seconds": 0,
                "details": {"error": str(e)}
            }
    
    def check_permissions(self, path: str, expected_mode: str) -> Dict:
        """
        Chequea que permisos son correctos (A6: validación, NO crítico).
        
        Args:
            path: Ruta del archivo
            expected_mode: Modo esperado (ej: "644", "755")
        
        Returns (dict):
            {
                "type": "permissions",
                "path": str,
                "passed": bool,
                "critical": bool,
                "duration_seconds": float,
                "details": {...}
            }
        """
        try:
            self.logger.info(f"check_permissions: {path} -> {expected_mode}")
            
            # Obtener permisos usando stat
            result = self.sandbox.execute(f"stat -c %a {path}", timeout=5)
            
            actual_mode = result["stdout"].strip()
            matches = actual_mode == expected_mode
            
            return {
                "type": "permissions",
                "path": path,
                "passed": matches,
                "critical": False,  # No es crítico
                "duration_seconds": result.get("duration_seconds", 0),
                "details": {
                    "expected": expected_mode,
                    "actual": actual_mode,
                    "exit_code": result["exit_code"]
                }
            }
        
        except Exception as e:
            self.logger.error(f"check_permissions error: {e}")
            return {
                "type": "permissions",
                "path": path,
                "passed": False,
                "critical": False,
                "duration_seconds": 0,
                "details": {"error": str(e)}
            }
    
    def check_recent_modification(self, path: str, max_age_seconds: int = 60) -> Dict:
        """
        Chequea que archivo fue modificado recientemente (A6: validación, NO crítico).
        
        Args:
            path: Ruta del archivo
            max_age_seconds: Máxima edad en segundos (default: 60)
        
        Returns (dict):
            {
                "type": "recent_modification",
                "path": str,
                "passed": bool,
                "critical": bool,
                "duration_seconds": float,
                "details": {...}
            }
        """
        try:
            self.logger.info(f"check_recent_modification: {path}")
            
            # Obtener timestamp de modificación
            result = self.sandbox.execute(f"stat -c %Y {path}", timeout=5)
            
            if result["exit_code"] != 0:
                return {
                    "type": "recent_modification",
                    "path": path,
                    "passed": False,
                    "critical": False,
                    "duration_seconds": 0,
                    "details": {"error": "File not found"}
                }
            
            try:
                mtime = int(result["stdout"].strip())
                now = int(datetime.now().timestamp())
                age = now - mtime
                
                is_recent = age < max_age_seconds
                
                return {
                    "type": "recent_modification",
                    "path": path,
                    "passed": is_recent,
                    "critical": False,  # No es crítico
                    "duration_seconds": result.get("duration_seconds", 0),
                    "details": {
                        "age_seconds": age,
                        "max_age_seconds": max_age_seconds,
                        "mtime": mtime
                    }
                }
            
            except ValueError:
                return {
                    "type": "recent_modification",
                    "path": path,
                    "passed": False,
                    "critical": False,
                    "duration_seconds": 0,
                    "details": {"error": "Could not parse timestamp"}
                }
        
        except Exception as e:
            self.logger.error(f"check_recent_modification error: {e}")
            return {
                "type": "recent_modification",
                "path": path,
                "passed": False,
                "critical": False,
                "duration_seconds": 0,
                "details": {"error": str(e)}
            }
    
    def extract_from_observables(self, observables: Dict) -> Dict:
        """
        Extrae información útil de los observables (A6: observables).
        
        Args:
            observables: Observables del Sandbox
                {
                    "pwd": str,
                    "ls": str,
                    "env": Dict,
                    ...
                }
        
        Returns (dict):
            {
                "pwd": str,
                "files": [str],
                "env": Dict,
                "extracted_at": datetime
            }
        """
        try:
            pwd = observables.get("pwd", "")
            ls = observables.get("ls", "")
            env = observables.get("env", {})
            
            # Parsear ls para obtener lista de archivos
            files = []
            if ls:
                for line in ls.split('\n'):
                    line = line.strip()
                    if line and not line.startswith('total'):
                        # Última columna es el nombre del archivo
                        parts = line.split()
                        if len(parts) > 0:
                            files.append(parts[-1])
            
            return {
                "pwd": pwd,
                "files": files,
                "env": env,
                "extracted_at": datetime.now().isoformat()
            }
        
        except Exception as e:
            self.logger.error(f"extract_from_observables error: {e}")
            return {
                "pwd": "",
                "files": [],
                "env": {},
                "extracted_at": datetime.now().isoformat(),
                "error": str(e)
            }