"""
soma/services/config.py — Configuración del subsistema de servicios
simulados (RecursoCreciente y sus subclases).

Aislado de soma/config.py a propósito — este subsistema es un banco de
pruebas nuevo (ver DESIGN.md), no parte del loop del agente en sí.
Mismo criterio que soma/memory/ tiene su propio espacio.
"""

import os

# ==================== RAM ====================

RAM_HOG_TECHO_MB = float(os.getenv("RAM_HOG_TECHO_MB", "300"))
RAM_HOG_PIDFILE = os.getenv("RAM_HOG_PIDFILE", "/tmp/soma_ram_hog/pid")

# ==================== DISCO ====================

DISK_HOG_TECHO_MB = float(os.getenv("DISK_HOG_TECHO_MB", "300"))
DISK_HOG_CARPETA = os.getenv("DISK_HOG_CARPETA", "/tmp/soma_disk_hog")
DISK_HOG_PIDFILE = os.getenv("DISK_HOG_PIDFILE", "/tmp/soma_disk_hog/pid")

# ==================== CRECIMIENTO (compartido por ambos) ====================

# MB por segundo — única fuente de aleatoriedad del sistema (ver
# DESIGN.md: más de una variable random vuelve imposible separar
# "el agente mejoró" de "esta vez tuvo más margen").
VELOCIDAD_MIN_MB_S = float(os.getenv("SERVICIOS_VELOCIDAD_MIN_MB_S", "0.5"))
VELOCIDAD_MAX_MB_S = float(os.getenv("SERVICIOS_VELOCIDAD_MAX_MB_S", "3.0"))

# Cada cuántos segundos el proceso da un paso de crecimiento
PASO_INTERVALO_S = float(os.getenv("SERVICIOS_PASO_INTERVALO_S", "1.0"))

# ==================== SUPERVISOR ====================

SUPERVISOR_INTERVALO_S = int(os.getenv("SUPERVISOR_INTERVALO_S", "60"))
SUPERVISOR_PIDFILE = os.getenv("SUPERVISOR_PIDFILE", "/tmp/soma_supervisor/pid")

# ==================== A10 (soma/executor.py) — listas blancas de permiso ====================
# Qué procesos puede matar el agente (kill/pkill), y dentro de qué
# carpetas puede borrar archivos (rm) — ver soma/services/DESIGN.md,
# "Mitigación de seguridad — A10". Viven acá (no en executor.py)
# porque son datos de ESTE subsistema, no del executor en sí — el
# executor solo conoce el MECANISMO de validación, no qué está
# permitido matar/borrar.
SERVICIOS_MATABLES = {"ram_hog", "ram_hog.py", "soma.services.ram_hog"}
CARPETAS_LIMPIABLES = {DISK_HOG_CARPETA}

# ==================== LOG DE INCIDENTES ====================

SERVICES_DATA_DIR = os.getenv("SERVICES_DATA_DIR", "/app/data/services")
INCIDENTES_PATH = os.path.join(SERVICES_DATA_DIR, "incidentes.jsonl")