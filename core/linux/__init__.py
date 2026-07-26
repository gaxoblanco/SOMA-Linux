"""
SOMA Linux: Módulos para ejecutar agentes en terminal Linux real.

Framework para evaluar agentes LLM resolviendo tareas CLI en sandbox descartable.

Basado en:
  - τ-bench: evaluación determinística de agentes
  - SWE-bench: sandbox limpio, verificadores reales
  - AgentBench: evaluación de estado final
  - Generative Agents: reflexión periódica (v2+)

Módulos:
  - sandbox: Contenedor Docker aislado
  - executor: Ejecución segura de comandos con parseo robusto
  - verifier: Verificación determinística de tareas
"""

__version__ = "1.0.0"
__status__ = "pre-implementation"

try:
    from .sandbox import Sandbox
    from .executor import Executor
    from .verifier import Verifier
    from .constants import BLOCKED_PATTERNS, DEFAULT_TIMEOUT_PER_ATTEMPT
except ImportError as e:
    print(f"Warning: Could not import SOMA Linux modules: {e}")

__all__ = ["Sandbox", "Executor", "Verifier", "BLOCKED_PATTERNS"]
