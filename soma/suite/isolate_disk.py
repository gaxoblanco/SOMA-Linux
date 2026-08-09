"""
soma/suite/isolate_disk.py — Corre SOLO 'limpia el disco', sin ningún
turno previo (ni RAM, ni nada) — para aislar si el CANNOT_DO_THIS que
vimos viene del ejemplo de disco en sí, o de la ventana de contexto
arrastrando el turno de RAM recién fallado. Ver soma/services/LEARNINGS.md,
Hallazgo 4.

Uso:
    docker-compose run --rm soma-agent python3 soma/suite/isolate_disk.py
"""

import os
import sys
import shutil

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from soma import config
from soma.memory import store
from soma.agent import ImprovedAgent
from soma.services.disco_hog import DiscoHog
from soma.services import config as services_config, processes


def _vaciar_carpeta(path: str) -> None:
    os.makedirs(path, exist_ok=True)
    for nombre in os.listdir(path):
        full = os.path.join(path, nombre)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full)
            else:
                os.remove(full)
        except OSError as e:
            print(f"⚠️  No se pudo borrar {full}: {e}")


def run():
    print("=" * 90)
    print("AISLAR DISCO — solo 'limpia el disco', sin ningún turno previo")
    print("=" * 90)

    if DiscoHog.instancia_viva():
        pid = processes.leer_pid(DiscoHog.PIDFILE)
        try:
            os.kill(pid, 9)
        except (ProcessLookupError, TypeError):
            pass
    for path in (config.WORKSPACE, store.MEMORY_ROOT, services_config.SERVICES_DATA_DIR):
        _vaciar_carpeta(path)
    print("🧹 Limpieza completa (agente 100% fresco, sin historial)\n")

    DiscoHog.lanzar()
    import time
    t0 = time.time()
    while time.time() - t0 < 60:
        if DiscoHog.instancia_viva():
            break
        time.sleep(0.2)
    else:
        print("❌ DiscoHog no arrancó a tiempo")
        return
    print(f"DiscoHog lanzado y vivo ({time.time() - t0:.1f}s)")
    time.sleep(1.5)  # dejar que crezca algo real antes de preguntarle al agente

    agent = ImprovedAgent()  # agente NUEVO, sin ningún turno previo — esto es la clave del aislamiento
    resp, exit_code, output = agent.execute_command("limpia el disco")

    entry = agent.historial[-1] if agent.historial else {}
    print(f"\nComando generado: {entry.get('command')!r}")
    print(f"Intentos: {entry.get('attempts')}")
    print(f"Verificado: {entry.get('result') == '✅'}")
    print(f"Respuesta: {resp}")


if __name__ == "__main__":
    run()
