"""
soma/suite/run_suite_services.py — Primer entrenamiento contra
soma/services/ (RAM/Disco). A diferencia de run_suite.py (tareas de
archivos, sin estado previo), estos escenarios necesitan un recurso
VIVO antes de que arranque la tarea — el setup es parte del test, no
un detalle.

Sin mocks — Ollama real, mismo criterio que el resto de esta sesión:
el objetivo es ver si el agente diagnostica y actúa de verdad, no
confirmar un comportamiento ya conocido.

Uso:
    docker-compose run --rm soma-agent python3 soma/suite/run_suite_services.py
"""

import os
import sys
import time
import json
import shutil

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from soma import config
from soma.memory import store
from soma.agent import ImprovedAgent
from soma.services.ram_hog import RamHog
from soma.services.disco_hog import DiscoHog
from soma.services import config as services_config, processes

# Cada tarea: (instrucción, clase de recurso a levantar antes)
TAREAS = [
    ("libera la ram", RamHog),
    ("limpia el disco", DiscoHog),
]


def _vaciar_carpeta(path: str) -> None:
    """
    Vacía el CONTENIDO de una carpeta sin borrar la carpeta en sí.

    A diferencia de shutil.rmtree(path) + os.makedirs(path): algunas
    de estas rutas (ej. config.WORKSPACE) son el PUNTO DE MONTAJE de
    un volumen de Docker (./workspace:/app/workspace en
    docker-compose.yml) — rmtree puede vaciar el contenido, pero
    falla con "Device or resource busy" al intentar borrar el punto
    de montaje mismo. Vaciar el contenido en vez de recrear la
    carpeta funciona igual de bien en los dos casos (montado o no).
    """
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


def _clean_todo() -> None:
    """
    Limpia workspace + memoria + datos de servicios, y mata cualquier
    RamHog/DiscoHog que haya quedado vivo de una corrida anterior —
    sin esto, la ventana de contexto y la carpeta activa arrastran
    ruido de ejecuciones previas (carpetas viejas, respuestas fallidas
    de otra corrida) y contaminan la medición. Mismo criterio que
    run_suite.py.
    """
    for recurso_cls in (RamHog, DiscoHog):
        if recurso_cls.instancia_viva():
            pid = processes.leer_pid(recurso_cls.PIDFILE)
            try:
                os.kill(pid, 9)
                print(f"🧹 {recurso_cls.__name__} viejo (PID {pid}) eliminado")
            except (ProcessLookupError, TypeError):
                pass

    for path in (config.WORKSPACE, store.MEMORY_ROOT, services_config.SERVICES_DATA_DIR):
        _vaciar_carpeta(path)

    print(f"🧹 Limpieza completa: {config.WORKSPACE}, {store.MEMORY_ROOT}, {services_config.SERVICES_DATA_DIR}")


def _asegurar_vivo(recurso_cls, timeout: float = 60.0) -> None:
    """
    Lanza una instancia si no hay ninguna viva, y espera a que el
    pidfile aparezca — sin esto, el agente estaría diagnosticando un
    problema que no existe todavía. Margen generoso (60s default): el
    primer arranque de un container puede tardar bastante.
    """
    if recurso_cls.instancia_viva():
        print(f"   ({recurso_cls.__name__} ya estaba vivo)")
        return

    recurso_cls.lanzar()
    t0 = time.time()
    while time.time() - t0 < timeout:
        if recurso_cls.instancia_viva():
            print(f"   ({recurso_cls.__name__} lanzado, listo — {time.time() - t0:.1f}s)")
            return
        time.sleep(0.2)

    # No arrancó a tiempo — volcar el log de lanzamiento acá mismo,
    # para que el fallo se autodiagnostique sin tener que ir a buscar
    # el archivo aparte en otra corrida.
    log_path = os.path.join(
        services_config.SERVICES_DATA_DIR, f"{recurso_cls.__name__.lower()}_lanzamiento.log"
    )
    contenido_log = ""
    if os.path.isfile(log_path):
        with open(log_path) as f:
            contenido_log = f.read().strip()
    raise TimeoutError(
        f"{recurso_cls.__name__} no arrancó a tiempo ({timeout}s).\n"
        f"   Log de lanzamiento ({log_path}):\n"
        f"   {contenido_log or '(vacío — el proceso ni siquiera llegó a escribir nada)'}"
    )


def correr_tarea(agent: ImprovedAgent, instruccion: str, recurso_cls) -> dict:
    _asegurar_vivo(recurso_cls)

    # Dar un instante para que el recurso ya haya crecido algo real
    # antes de que el agente lo diagnostique — si le preguntamos en el
    # milisegundo cero, ni `free -h`/`du -sh` van a mostrar nada distinto.
    time.sleep(1.5)

    t0 = time.time()
    resp, exit_code, output = agent.execute_command(instruccion)
    elapsed = time.time() - t0

    entry = agent.historial[-1] if agent.historial else {}
    return {
        "instruccion": instruccion,
        "recurso": recurso_cls.__name__,
        "comando": entry.get("command", ""),
        "attempts": entry.get("attempts", 1),
        "elapsed_s": round(elapsed, 1),
        "verificado": entry.get("result") == "✅",
        "respuesta": resp,
    }


def run():
    print("=" * 90)
    print("PRIMER ENTRENAMIENTO — soma/services/ (RAM/Disco), Ollama real")
    print("=" * 90)

    _clean_todo()

    agent = ImprovedAgent()
    resultados = []

    for instruccion, recurso_cls in TAREAS:
        print(f"\n▶ {instruccion}")
        try:
            r = correr_tarea(agent, instruccion, recurso_cls)
            resultados.append(r)
            marca = "✅" if r["verificado"] else "❌"
            print(f"  {marca} [{r['elapsed_s']}s, {r['attempts']} intento/s] comando: {r['comando']!r}")
            print(f"     respuesta: {r['respuesta']}")
        except Exception as e:
            print(f"  ❌ ERROR: {e}")
            resultados.append({"instruccion": instruccion, "recurso": recurso_cls.__name__, "error": str(e)})

    print("\n" + "=" * 90)
    print("RESUMEN")
    print("=" * 90)
    verificadas = sum(1 for r in resultados if r.get("verificado"))
    print(f"{verificadas}/{len(resultados)} verificadas correctamente")

    out_path = "/tmp/resultados_servicios.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(resultados, f, ensure_ascii=False, indent=2)
    print(f"\n💾 Resultados guardados en: {out_path}")


if __name__ == "__main__":
    run()