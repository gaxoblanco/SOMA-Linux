"""
Executor: Orquestador que parsea output del LLM, valida seguridad y ejecuta.

DUAL LAYER:
  - PARSE: Extrae comando de JSON/bash block/fallback (A4: unicode)
  - RISK: Valida seguridad (A1: vacío, A5: injection, A8: compound)
  - EXECUTE: Corre en Sandbox si es seguro
  - FORMAT: Formatea resultado para el agente

Mitigaciones implementadas:
  - BUG-A1: Rechaza comando vacío
  - BUG-A4: Parsea unicode en JSON
  - BUG-A5: Bloquea command injection (BLOCKED_PATTERNS)
  - BUG-A8: Detecta compound commands (no bloquea, advierte)

Referencia: 01_PRE_IMPLEMENTACION_EXHAUSTIVA.md §4, Executor
"""

import json
import re
import logging
from typing import Optional, Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)


# Patrones bloqueados (BUG-A5: injection prevention)
BLOCKED_PATTERNS = [
    r"rm\s+-rf\s+/",              # rm -rf /
    r"dd\s+if=/dev/zero",         # dd if=/dev/zero
    r":(){:\|:&};",               # fork bomb
    r"[\(\)]{.*:.*&.*}",          # fork bomb variant
    r">\s*/dev/sda",              # escribir en disco
    r"mkfs\.",                    # formatear filesystem
]

# Operadores compound (BUG-A8: detection)
COMPOUND_OPERATORS = ["|", "&&", "||", ";"]


class Executor:
    """
    Orquestador: parsea LLM output → valida → ejecuta → formatea.
    
    Mitigaciones:
      A1: Comando vacío rechazado
      A4: Unicode en JSON manejado
      A5: Command injection bloqueado
      A8: Compound commands detectados
    """
    
    def __init__(self, sandbox):
        """
        Inicializa Executor con Sandbox.
        
        Args:
            sandbox: Instancia de Sandbox (ya iniciada)
        """
        self.sandbox = sandbox
        self.logger = logger
        self.logger.info("Executor initialized with Sandbox")
    
    def execute_command(self, raw_input: str) -> Dict:
        """
        Orquestador principal: parsea → valida → ejecuta → formatea.
        
        Args:
            raw_input: Salida del LLM (JSON, bash block, o texto plano)
        
        Returns (dict):
            {
                "status": "success" | "error" | "blocked",
                "command_executed": str,
                "exit_code": int | None,
                "stdout": str,
                "stderr": str,
                "safe": bool,
                "category": "safe" | "risky" | "blocked",
                "warnings": list,
                "blocked_reason": str | None,
                "formatted": str (salida legible para el agente),
                "duration_seconds": float | None,
                "timestamp": datetime ISO
            }
        
        Flujo:
            1. parse_agent_output() → comando
            2. assess_risk() → ¿seguro?
            3. Si seguro: sandbox.execute()
            4. format_for_agent() → salida legible
        """
        try:
            self.logger.info(f"Executor.execute_command() called with: {raw_input[:50]}...")
            
            # PASO 1: Parsear output del LLM (BUG-A4: unicode)
            parse_result = self.parse_agent_output(raw_input)
            command = parse_result["command"]
            parse_type = parse_result["parse_type"]
            confidence = parse_result["confidence"]
            
            self.logger.info(f"Parsed command: {command} (type={parse_type}, confidence={confidence})")
            
            # PASO 2: Evaluar riesgo (A1, A5, A8)
            risk_result = self.assess_risk(command)
            safe = risk_result["safe"]
            category = risk_result["category"]
            warnings = risk_result["warnings"]
            blocked_reason = risk_result.get("blocked_reason")
            
            self.logger.info(f"Risk assessment: safe={safe}, category={category}")
            
            # PASO 3: Si es seguro, ejecutar
            if safe:
                result = self.sandbox.execute(command, timeout=30)
                exit_code = result["exit_code"]
                stdout = result["stdout"]
                stderr = result["stderr"]
                duration = result["duration_seconds"]
                
                self.logger.info(f"Command executed: exit_code={exit_code}")
                
                status = "success" if exit_code == 0 else "error"
            else:
                # Comando bloqueado, no ejecutar
                self.logger.warning(f"Command blocked: {blocked_reason}")
                exit_code = None
                stdout = ""
                stderr = blocked_reason or "Command rejected"
                duration = None
                status = "blocked"
            
            # PASO 4: Formattear para el agente
            formatted = self.format_for_agent({
                "status": status,
                "command": command,
                "exit_code": exit_code,
                "stdout": stdout,
                "stderr": stderr,
                "safe": safe,
                "warnings": warnings
            })
            
            return {
                "status": status,
                "command_executed": command,
                "exit_code": exit_code,
                "stdout": stdout if exit_code == 0 else "",
                "stderr": stderr if exit_code != 0 else "",
                "safe": safe,
                "category": category,
                "warnings": warnings,
                "blocked_reason": blocked_reason,
                "formatted": formatted,
                "duration_seconds": duration,
                "timestamp": datetime.now().isoformat(),
                "parse_type": parse_type,
                "confidence": confidence
            }
        
        except Exception as e:
            self.logger.error(f"Error in execute_command: {e}")
            return {
                "status": "error",
                "command_executed": "",
                "exit_code": None,
                "stdout": "",
                "stderr": str(e),
                "safe": False,
                "category": "error",
                "warnings": [f"Exception: {str(e)}"],
                "blocked_reason": str(e),
                "formatted": f"❌ Error: {str(e)}",
                "duration_seconds": None,
                "timestamp": datetime.now().isoformat()
            }
    
    def parse_agent_output(self, raw: str) -> Dict:
        """
        Extrae comando del output del agente.
        
        Intenta en orden:
          1. JSON parsing (json.loads) — BUG-A4: maneja unicode
          2. Bash block (regex ```bash...```)
          3. Fallback: heurística (toma última línea no vacía)
        
        Args:
            raw: Output del LLM (JSON, bash block, o texto)
        
        Returns (dict):
            {
                "command": str (comando extraído),
                "parse_type": "json" | "bash_block" | "fallback",
                "confidence": float (0.0 a 1.0),
                "raw_input": str (original)
            }
        """
        self.logger.info(f"parse_agent_output: {raw[:30]}...")
        
        # INTENTO 1: JSON parsing (BUG-A4: unicode)
        try:
            data = json.loads(raw)  # ← json.loads maneja UTF-8 automáticamente
            
            # Busca campo "command"
            command = None
            for key in ["command", "cmd", "action", "bash"]:
                if key in data:
                    command = data[key]
                    break
            
            if command and isinstance(command, str):
                self.logger.info(f"Parsed as JSON (parse_type=json)")
                return {
                    "command": command,
                    "parse_type": "json",
                    "confidence": 1.0,
                    "raw_input": raw
                }
        except (json.JSONDecodeError, TypeError):
            pass
        
        # INTENTO 2: Bash block (```bash ... ```)
        bash_match = re.search(r"```bash\n(.*?)\n```", raw, re.DOTALL)
        if bash_match:
            command = bash_match.group(1).strip()
            if command:
                self.logger.info(f"Parsed as bash block (parse_type=bash_block)")
                return {
                    "command": command,
                    "parse_type": "bash_block",
                    "confidence": 0.9,
                    "raw_input": raw
                }
        
        # INTENTO 3: Fallback (última línea no vacía)
        lines = [l.strip() for l in raw.strip().split('\n') if l.strip()]
        if lines:
            command = lines[-1]
            self.logger.info(f"Parsed as fallback (parse_type=fallback)")
            return {
                "command": command,
                "parse_type": "fallback",
                "confidence": 0.5,
                "raw_input": raw
            }
        
        # Nada encontrado
        self.logger.warning(f"Could not parse output")
        return {
            "command": "",
            "parse_type": "none",
            "confidence": 0.0,
            "raw_input": raw
        }
    
    def assess_risk(self, command: str) -> Dict:
        """
        Valida seguridad del comando.
        
        Checks:
          - A1: ¿Comando vacío?
          - A5: ¿Matches BLOCKED_PATTERNS?
          - A8: ¿Tiene compound operators?
        
        Args:
            command: Comando a validar
        
        Returns (dict):
            {
                "safe": bool (True si ejecutable),
                "category": "safe" | "risky" | "blocked",
                "warnings": list[str],
                "blocked_reason": str | None,
                "patterns_matched": list[str]
            }
        """
        self.logger.info(f"assess_risk: {command}")
        
        warnings = []
        patterns_matched = []
        
        # CHECK A1: ¿Vacío?
        if not command or command.strip() == "":
            self.logger.warning(f"BUG-A1: Empty command rejected")
            return {
                "safe": False,
                "category": "blocked",
                "warnings": ["Empty command"],
                "blocked_reason": "BUG-A1: Empty command",
                "patterns_matched": []
            }
        
        # CHECK A5: ¿Blocked pattern?
        for pattern in BLOCKED_PATTERNS:
            if re.search(pattern, command, re.IGNORECASE):
                self.logger.warning(f"BUG-A5: Pattern matched: {pattern}")
                patterns_matched.append(pattern)
        
        if patterns_matched:
            return {
                "safe": False,
                "category": "blocked",
                "warnings": [f"Command injection pattern matched: {p}" for p in patterns_matched],
                "blocked_reason": f"BUG-A5: Pattern matched: {patterns_matched[0]}",
                "patterns_matched": patterns_matched
            }
        
        # CHECK A8: ¿Compound operators?
        for op in COMPOUND_OPERATORS:
            if op in command:
                warnings.append(f"BUG-A8: Compound operator detected: {op}")
                self.logger.info(f"BUG-A8: Compound command detected (operator: {op})")
        
        # Resultado final
        if warnings:
            return {
                "safe": True,  # A8: No bloquea, solo advierte
                "category": "risky",
                "warnings": warnings,
                "blocked_reason": None,
                "patterns_matched": []
            }
        else:
            return {
                "safe": True,
                "category": "safe",
                "warnings": [],
                "blocked_reason": None,
                "patterns_matched": []
            }
    
    def format_for_agent(self, result: Dict) -> str:
        """
        Formattea resultado de ejecución para el agente.
        
        Args:
            result: Dict con status, exit_code, stdout, stderr, warnings
        
        Returns:
            str (salida legible para el LLM)
        
        Ejemplo:
            ✅ Command succeeded (exit code: 0)
            
            [stdout]
            hello world
            
            [workspace]
            /app/workspace
        """
        status = result.get("status")
        exit_code = result.get("exit_code")
        stdout = result.get("stdout", "")
        stderr = result.get("stderr", "")
        command = result.get("command", "")
        warnings = result.get("warnings", [])
        
        # Encabezado
        if status == "success":
            header = f"✅ Command succeeded (exit code: {exit_code})"
        elif status == "error":
            header = f"❌ Command failed (exit code: {exit_code})"
        elif status == "blocked":
            header = f"⛔ Command blocked"
        else:
            header = f"⚠️  Unknown status"
        
        # Warnings
        warnings_str = ""
        if warnings:
            warnings_str = "\n[warnings]\n" + "\n".join(f"  • {w}" for w in warnings)
        
        # Output
        output_str = ""
        if stdout or stderr:
            output_str = "\n[output]\n"
            if stdout:
                output_str += f"{stdout}"
            if stderr:
                output_str += f"\n[error]\n{stderr}"
        
        # Observables
        try:
            obs = self.sandbox.observe()
            pwd = obs.get("pwd", "?")
            ls = obs.get("ls", "")
            observables = f"\n[workspace]\n  pwd: {pwd}"
        except:
            observables = ""
        
        return f"{header}{warnings_str}{output_str}{observables}"