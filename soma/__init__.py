"""
soma — Paquete del agente SOMA Linux.

Uso:
    from soma import ImprovedAgent
    agent = ImprovedAgent()
    respuesta, exit_code, output = agent.execute_command("crea test.txt")
"""

import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

from soma.agent import ImprovedAgent

__all__ = ["ImprovedAgent"]
