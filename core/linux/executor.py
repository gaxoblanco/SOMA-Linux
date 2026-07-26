"""
Executor: Ejecuta comandos con seguridad, parsea salidas robustamente.

Mitigaciones implementadas:
  - BUG-A1: Validar comando no vacío
  - BUG-A4: Decodificar unicode en JSON
  - BUG-A5: Bloquear command injection (;, &&, |, etc.)
  - BUG-A8: Notar cuando detecta compound commands

Referencia: 01_PRE_IMPLEMENTACION_EXHAUSTIVA.md §3, Executor
"""

import json
import re
import logging
from typing import Dict, Tuple

from .constants import BLOCKED_PATTERNS

logger = logging.getLogger(__name__)


class Executor:
    """
    Intermedio entre Agent (que decide qué comando ejecutar) y Sandbox
    (que realmente lo corre).
    
    Responsabilidades:
      1. Parsear comando del agente (JSON o fallback regex)
      2. Risk assessment: ¿esta acción es segura?
      3. Ejecutar en sandbox
      4. Loguear y armar contexto para el agente
    
    Garantías:
      - Nunca ejecuta comando "bloqueado" (ej: rm -rf /)
      - Siempre retorna dict estructurado
      - Nunca contamina host (todo en sandbox)
    """
    
    def __init__(self, sandbox, agent_name: str = "Agent"):
        """
        Crea executor vinculado a un sandbox.
        
        Args:
            sandbox: instancia de Sandbox ya creada (no necesita estar started)
            agent_name: nombre del agente (para logging: "Chen ejecutó...")
        
        Atributos:
            self.sandbox: Sandbox
            self.agent_name: str
            self.execution_history: list[dict] (histórico de ejecuciones)
            self.blocked_count: int (cuántos comandos bloqueados)
        """
        # TODO: Implementar en Fase 2.1
        pass
    
    def execute_command(self, command_raw: str) -> Dict:
        """
        El método principal: ejecuta comando con todos los guardrails.
        
        Args:
            command_raw: string con el comando del agente
                         puede ser JSON: {"command": "ls", "reasoning": "..."}
                         o texto plano: "echo hello"
        
        Returns (dict):
            {
                "command_requested": comando que el agente pidió (orig)
                "command_executed": comando que se ejecutó (puede ser distinto)
                "status": "executed" | "blocked" | "parse_error"
                "risk_level": "safe" | "risky" | "blocked"
                "risk_reason": str (por qué se bloqueó, si aplica)
                
                # Si status == "executed":
                "result": {
                    "exit_code": int,
                    "stdout": str,
                    "stderr": str,
                    "duration_seconds": float
                },
                
                # Siempre:
                "agent_sees": str (lo que el agente verá en su contexto)
            }
        
        Flujo interno:
            1. parse_agent_output(command_raw) → str command limpio (BUG-A1)
            2. assess_risk(command) → risk_level, risk_reason
            3. if status == "blocked":
                 return con "status": "blocked"
               else:
                 sandbox.execute(command) → result
                 format_for_agent(result) → agent_sees
                 append to execution_history
                 return dict
        """
        # TODO: Implementar en Fase 2.3
        pass
    
    def parse_agent_output(self, output: str) -> str:
        """
        Convierte output del LLM a comando ejecutable.
        
        Intenta dos estrategias en orden:
        
        1. JSON parsing (BUG-A4: decodificar unicode):
           Espera: {"command": "echo hello", "reasoning": "..."}
           Si parsea: retorna output["command"]
        
        2. Regex fallback:
           Patrón: busca algo que parezca comando:
           - "```bash\\n(.*?)\\n```" → extrae del bloque de código
           - última línea que empiece con $ o # → extrae
           - Si nada de arriba: la línea más larga (heurístico)
        
        Args:
            output: string raw del LLM
        
        Returns:
            str: comando limpio y parseable
        
        Raises:
            ValueError: si no se puede extraer nada sensato (BUG-A1)
                        (output muy corto, solo palabras, etc.)
        
        Nota:
            NUNCA modifica el comando (no "sanitiza" = no cambia).
            Eso es trabajo de assess_risk().
        """
        # TODO: Implementar en Fase 2.2
        pass
    
    def assess_risk(self, command: str) -> Tuple[str, str]:
        """
        Determina si el comando es seguro, riesgoso, o bloqueado.
        
        Args:
            command: comando limpio (salida de parse_agent_output)
        
        Returns:
            (risk_level: str, reason: str | None)
            
            Posibles valores de risk_level:
              - "safe": ejecutar sin problemas
              - "risky": ejecutar pero loguear como sospechoso
              - "blocked": NO ejecutar, retornar error
        
        Heurísticos de bloqueo (BLOQUEADOS, BUG-A5):
            ❌ rm -rf / (o cualquier variante con globbing en /)
            ❌ dd if=/dev/zero (intenta llenar disco)
            ❌ :(){ : | :& }; : (fork bomb)
            ❌ python -c "import os; os.system(...)" (ejecución anidada, probable injection)
            ❌ curl http://malicious.com (exfiltración de datos)
            ❌ export HOME=/dev/null (intenta romper FS)
        
        Implementación:
            Lista de patrones regex en BLOCKED_PATTERNS (constante en archivo)
            Si command matchea alguno → "blocked"
        
        Heurísticos de riesgo (RISKY, pero se ejecutan):
            ⚠️ comando contiene >3 pipes (probabilidad de error alto)
            ⚠️ comando con timeout implícito (ej: sleep 1000)
            ⚠️ redirección a archivos críticos (ej: > /etc/passwd)
        
        Sin categorizar (SAFE):
            ✅ Todo lo demás (ls, echo, mkdir, cat, grep, etc.)
        
        Logueo:
            Si risk_level != "safe":
                logger.warning(f"Risky command by {agent}: {command}")
        """
        # TODO: Implementar en Fase 2.2
        pass
    
    def format_for_agent(self, result: Dict) -> str:
        """
        Convierte salida técnica a texto que el agente entiende.
        
        Entrada (del sandbox.execute()):
            {
                "exit_code": 0,
                "stdout": "hello\nworld",
                "stderr": "",
                "duration_seconds": 0.12
            }
        
        Salida (lo que va en el prompt del agente):
            str: texto como:
                "$ ls -la
                total 12
                drwxr-xr-x 2 user user 4096 Jul 22 09:15 .
                ...
                [Comando tardó 0.12 segundos, exit code 0]"
        
        Reglas de formato:
            - Si exit_code == 0 y stdout vacío: "OK (comando sin salida)"
            - Si exit_code != 0 y stdout vacío: "ERROR: {stderr}"
            - Si exit_code == 0 y stdout: "{stdout}"
            - Si exit_code != 0 y stdout/stderr: "ERROR:\n{stderr}\n---\n{stdout}"
            - Siempre incluir duración y exit code en footer
        
        Nota:
            El agente necesita ver stdout primordialmente (éxito).
            Si falló, stderr es importante.
            El footer (duración, exit code) es info para debugging.
        """
        # TODO: Implementar en Fase 2.3
        pass
