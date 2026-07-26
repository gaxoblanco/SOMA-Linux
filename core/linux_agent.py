"""
LinuxAgent: Agente especializado para tareas CLI.

Hereda arquitectura de Agent (si existe); especializa para Linux.
Implementa parsing y contexto específico para terminal.

Mitigaciones:
  - BUG-A7: Limitar historial a 10 intentos (no explota contexto)
  - BUG-A10: Registrar decisiones en memoria episódica

Referencia: 01_PRE_IMPLEMENTACION_EXHAUSTIVA.md §0.2, Mejora 1-2
"""

from typing import Dict, Optional, List
import json
import re
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class LinuxAgent:
    """
    Agent especializado en tareas CLI.
    
    Responsabilidades:
      1. Construir contexto visual de terminal (pwd, ls, env)
      2. Parsear comando del LLM (JSON → regex → fallback)
      3. Recordar decisiones buenas y malas (memoria episódica)
      4. (v2) Reflexionar sobre patrones periódicamente
    """
    
    def __init__(self, name: str, role: str):
        """
        Inicializa agente.
        
        Args:
            name: nombre del agente (ej: "Agent", "Worker")
            role: rol del agente (ej: "Agent", "Helper")
        
        Atributos:
            self.name: str
            self.role: str
            self.good_decisions: list[dict] (decisiones que funcionaron)
            self.bad_decisions: list[dict] (decisiones que fallaron)
            self.reflections: list[str] (v2 feature, insights periódicos)
        """
        # TODO: Implementar en Fase 4.1
        pass
    
    def build_cli_context(
        self,
        sandbox_observation: Dict,
        task_description: str,
        execution_history: list = None
    ) -> str:
        """
        Arma bloque de contexto "donde estás en el terminal".
        
        Args:
            sandbox_observation: dict del sandbox.observe()
            task_description: str con la tarea a resolver
            execution_history: list de ejecuciones previas (últimas 5)
        
        Returns (str): bloque de prompt como:
            ```
            CONTEXTO ACTUAL DEL TERMINAL:
            - Ubicación: /workspace
            - Archivos presentes:
              drwxr-xr-x  2 user user 4096 Jul 22 09:15 src/
              drwxr-xr-x  2 user user 4096 Jul 22 09:15 tests/
            - Variables de entorno importantes:
              PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin
              HOME=/root
            
            TU TAREA:
            Crea un archivo /tmp/secret.txt con contenido 'hello'
            
            TUS INTENTOS PREVIOS (últimos 3):
            [Intento 1] $ touch /tmp/secret.txt
              → SUCCESS: archivo creado
            [Intento 2] $ echo hello > /tmp/secret.txt
              → SUCCESS: contenido escrito
            [Falta verificar...]
            ```
        
        Diseño:
            - Claro qué archivos se ven (ls output)
            - Claro qué tarea estoy haciendo
            - Claro qué intenté antes (para no repetir)
        """
        # TODO: Implementar en Fase 4.2
        pass
    
    def build_user_prompt_for_linux(
        self,
        sandbox_observation: Dict,
        task_description: str,
        execution_history: list = None
    ) -> str:
        """
        Construye el prompt completo para el LLM.
        
        Estructura:
            [SYSTEM PROMPT: identidad del agente]
            
            Tu experiencia pasada en problemas similares:
            [buenas decisiones de memoria episódica]
            [malas decisiones de memoria episódica]
            [reflexiones periódicas]
            
            Contexto actual:
            [CLI context del sandbox]
            
            Formato esperado:
            Responde ÚNICAMENTE en JSON:
            {
                "command": "el comando bash que ejecutarás",
                "reasoning": "por qué crees que funcionará"
            }
            
            Si no sabes qué hacer:
            {
                "command": "pwd",
                "reasoning": "verifico dónde estoy"
            }
        
        Returns (str): prompt completo listo para LLM
        """
        # TODO: Implementar en Fase 4.3
        pass
    
    def parse_command_output(self, llm_output: str) -> Dict:
        """
        Parsea la salida del LLM buscando un comando.
        
        Intenta:
          1. JSON parsing (espera {"command": "...", "reasoning": "..."})
          2. Regex: extrae de bloques de código ```bash ... ```
          3. Fallback: última línea que se vea como comando
        
        Args:
            llm_output: string raw del LLM
        
        Returns (dict):
            {
                "command": str (el comando a ejecutar),
                "reasoning": str (justificación del agente),
                "parse_status": "json" | "regex" | "fallback",
                "confidence": float (0.0-1.0, qué tan seguro)
            }
        
        Raises:
            ValueError: si no se puede extraer nada sensato
                        (fallback no encuentra nada)
        
        Ejemplo de ejecuciones:
            
            Input: '{"command": "ls -la", "reasoning": "listar archivos"}'
            Output: {"command": "ls -la", ..., "parse_status": "json", "confidence": 1.0}
            
            Input: 'Creo que debería ejecutar ```bash\\necho hello\\n```'
            Output: {"command": "echo hello", ..., "parse_status": "regex", "confidence": 0.95}
            
            Input: 'No sé. Tal vez mkdir. O ls.'
            Output: {"command": "ls", ..., "parse_status": "fallback", "confidence": 0.5}
        """
        # TODO: Implementar en Fase 4.4
        pass
    
    def record_execution(
        self,
        command: str,
        result: Dict,
        verification_result: Optional[Dict] = None
    ):
        """
        Registra una ejecución en memoria episódica.
        
        Args:
            command: str con el comando
            result: dict de executor.execute_command()
            verification_result: dict de verifier.verify() (si disponible)
        
        Guarda en self.good_decisions o self.bad_decisions:
            {
                "tick": int (attempt number),
                "command": str,
                "exit_code": int,
                "success": bool (based on verification_result),
                "timestamp": datetime ISO
            }
        
        Lógica:
            if verification_result and verification_result["success"]:
                self.good_decisions.append(...)
            else:
                self.bad_decisions.append(...)
        
        Propósito:
            - Agente aprende qué comandos funcionan
            - Reflexión periódica (v2) extrae patrones
            - Interview tool (v1) pueden mirar historial
        """
        # TODO: Implementar en Fase 4.5
        pass
