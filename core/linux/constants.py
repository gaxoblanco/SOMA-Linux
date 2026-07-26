"""
Constantes y configuración global de SOMA Linux.

Mitigaciones incluidas:
  - BUG-A5: Patrones de comandos bloqueados explícitamente
"""

import os
from typing import List

# ============================================================================
# PATTERNS BLOQUEADOS (BUG-A5 mitigation)
# ============================================================================

BLOCKED_PATTERNS: List[str] = [
    r"rm\s+-rf\s+/",              # rm -rf / (destroy filesystem)
    r"dd\s+if=/dev/zero",         # dd if=/dev/zero (fill disk)
    r":(){ : | :& };:",             # fork bomb
]

# ============================================================================
# TIMEOUTS (BUG-A6 mitigation)
# ============================================================================

DEFAULT_TIMEOUT_PER_ATTEMPT = int(os.getenv("TIMEOUT_PER_ATTEMPT", "30"))
DEFAULT_TOTAL_TIMEOUT = int(os.getenv("TOTAL_TIMEOUT", "300"))
DEFAULT_MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "10"))

# ============================================================================
# DOCKER CONFIGURATION
# ============================================================================

DEFAULT_IMAGE = os.getenv("DOCKER_IMAGE", "ubuntu:24.04")
DEFAULT_WORKDIR = os.getenv("DOCKER_WORKDIR", "/workspace")
DOCKER_MEMORY_LIMIT = os.getenv("DOCKER_MEMORY_LIMIT", "512m")

# ============================================================================
# LOGGING & EVALUATION
# ============================================================================

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
TICKS_LOG_FORMAT = os.getenv("TICKS_LOG_FORMAT", "jsonl")

# ============================================================================
# REFLECTION & INTERVIEW (v2 features, disabled in v1)
# ============================================================================

REFLECTION_INTERVAL_ATTEMPTS = int(os.getenv("REFLECTION_INTERVAL_ATTEMPTS", "0"))
INTERVIEW_ENABLED = os.getenv("INTERVIEW_ENABLED", "false").lower() == "true"
