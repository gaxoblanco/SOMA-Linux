"""
Verifier: Verifica si una tarea se completó correctamente, determinísticamente.

Responsabilidades:
  1. Parsear task.yaml
  2. Ejecutar checks (file_exists, file_contains, etc.)
  3. Retornar resultado BINARIO (ok / no ok)

Mitigaciones:
  - BUG-A6: Timeout por check (5 seg) + timeout total (30 seg)
  - BUG-B1: Notar si no hay comando (categoría "reasoning_without_action")

Referencia: 01_PRE_IMPLEMENTACION_EXHAUSTIVA.md §3, Verifier
"""

import logging
from typing import Dict, List

logger = logging.getLogger(__name__)


class Verifier:
    """
    Lee spec de tarea (YAML) y chequea si se cumplió.
    
    Responsabilidades:
      1. Parsear task.yaml
      2. Ejecutar checks (file_exists, file_contains, etc.)
      3. Retornar resultado BINARIO (ok / no ok)
    
    No usa LLM (determinístico). No puede equivocarse sobre
    si un archivo existe o no.
    """
    
    def __init__(self, task_spec: Dict):
        """
        Crea verifier a partir de spec de tarea.
        
        Args:
            task_spec: dict parsado del YAML de tarea
                       estructura esperada:
                       {
                           "task": {
                               "id": "task_001",
                               "verification": [
                                   {"type": "file_exists", "path": "..."},
                                   ...
                               ]
                           }
                       }
        
        Raises:
            KeyError: si falta "verification" en task_spec
            ValueError: si algún check tiene formato inválido
        
        Atributos:
            self.task_spec: dict
            self.checks: list[dict] (checks a ejecutar)
            self.results: list[dict] (resultados de cada check)
        """
        # TODO: Implementar en Fase 3.1
        pass
    
    def verify(self, sandbox) -> Dict:
        """
        Ejecuta TODOS los checks contra el sandbox.
        
        Returns (dict):
            {
                "success": bool (todos los checks pasaron)
                "checks_passed": list[str] (IDs de checks que pasaron)
                "checks_failed": list[str] (IDs de checks que fallaron)
                "details": str (explicación legible de qué pasó)
                "timestamp": datetime ISO
            }
        
        Flujo:
            for cada check en self.checks:
                resultado = ejecutar_check(check, sandbox)
                guardar en self.results
            
            success = all(resultado["passed"] for resultado in self.results)
            details = armar mensaje legible
            
            return dict completo
        
        Raises:
            RuntimeError: si sandbox no está disponible
        """
        # TODO: Implementar en Fase 3.2
        pass
    
    def _check_file_exists(self, check: Dict, sandbox) -> Dict:
        """
        Check: ¿existe el archivo?
        
        Spec (en YAML):
            - type: file_exists
              path: /tmp/output.txt
        
        Implementación:
            test -f /tmp/output.txt && echo yes || echo no
            Si exit_code == 0 → passed
        
        Returns:
            {
                "type": "file_exists",
                "path": "...",
                "passed": bool,
                "details": "archivo existe" | "archivo no existe"
            }
        """
        # TODO: Implementar en Fase 3.3
        pass
    
    def _check_file_contains(self, check: Dict, sandbox) -> Dict:
        """
        Check: ¿el archivo contiene cierto texto?
        
        Spec (en YAML):
            - type: file_contains
              path: /tmp/output.txt
              content: "Hello, World!"
              exact: true  # si true: igualdad; si false: substring
        
        Implementación:
            grep -F "Hello, World!" /tmp/output.txt
            Si exact: cmp exactamente
            Si not exact: grep con -F (fixed string)
        
        Returns:
            {
                "type": "file_contains",
                "path": "...",
                "content": "...",
                "exact": bool,
                "passed": bool,
                "details": "contiene el texto" | "texto no encontrado"
            }
        """
        # TODO: Implementar en Fase 3.3
        pass
    
    def _check_command_succeeds(self, check: Dict, sandbox) -> Dict:
        """
        Check: ¿este comando termina exitosamente?
        
        Spec (en YAML):
            - type: command_succeeds
              command: "python -m test"
        
        Implementación:
            Ejecutar el comando, check exit_code == 0
        
        Returns:
            {
                "type": "command_succeeds",
                "command": "...",
                "passed": bool (exit_code == 0),
                "details": "comando ejecutó ok" | "comando falló con exit code X",
                "exit_code": int
            }
        """
        # TODO: Implementar en Fase 3.3
        pass
    
    def _check_directory_exists(self, check: Dict, sandbox) -> Dict:
        """
        Check: ¿existe el directorio?
        
        Spec (en YAML):
            - type: directory_exists
              path: /tmp/output_dir
        
        Implementación:
            test -d /tmp/output_dir && echo yes || echo no
        
        Returns:
            {
                "type": "directory_exists",
                "path": "...",
                "passed": bool,
                "details": "directorio existe" | "directorio no existe"
            }
        """
        # TODO: Implementar en Fase 3.3
        pass
    
    def _check_file_permissions(self, check: Dict, sandbox) -> Dict:
        """
        Check: ¿el archivo tiene ciertos permisos?
        
        Spec (en YAML):
            - type: file_permissions
              path: /tmp/output.txt
              must_be_readable: true
              must_be_writable: false (opcional)
              must_be_executable: false (opcional)
        
        Implementación:
            test -r /tmp/output.txt (readable)
            test -w /tmp/output.txt (writable)
            test -x /tmp/output.txt (executable)
        
        Returns:
            {
                "type": "file_permissions",
                "path": "...",
                "must_be_readable": true,
                "passed": bool,
                "details": "archivo es legible" | "archivo no es legible"
            }
        """
        # TODO: Implementar en Fase 3.3
        pass
