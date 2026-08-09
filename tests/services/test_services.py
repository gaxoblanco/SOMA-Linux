"""
tests/services/test_services.py — Suite del subsistema soma/services/
(RecursoCreciente, RamHog, DiscoHog, supervisor, incidentes, y su
integración con executor.py A10 y verifier.py). Ver soma/services/DESIGN.md.

Dos estrategias de aislamiento, según qué necesita cada test:

  1. SUBPROCESS REAL (RamHog, DiscoHog, supervisor) — soma/services/
     config.py calcula sus constantes al IMPORTAR (mismo patrón que ya
     mordió una vez con MEMORY_DIR en soma/memory/store.py) — pasarle
     env vars a un os.environ ya importado no sirve. La única forma
     confiable de configurar un techo/velocidad distinto por test es
     lanzar el proceso de verdad con env= explícito en subprocess.Popen.

  2. MONKEYPATCH DE MÓDULO (incidentes, verifier, A10, el marcador de
     sleep.py) — estas funciones leen sus rutas de config/módulo en
     cada llamada (no las capturan en una constante al importar), así
     que reasignar el atributo del módulo desde el test SÍ tiene
     efecto — mucho más rápido que un subprocess por caso.

Uso:
    python3 tests/services/test_services.py
"""

import os
import sys
import time
import json
import shutil
import subprocess
import tempfile

from soma.services import incidents

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

PYTHON = sys.executable
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ==================== HELPERS ====================

def _tmp_dir(nombre: str) -> str:
    d = os.path.join(tempfile.gettempdir(), f"test_servicios_{nombre}")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    return d


def _leer_incidentes(services_data_dir: str) -> list:
    path = os.path.join(services_data_dir, "incidentes.jsonl")
    if not os.path.isfile(path):
        return []
    with open(path) as f:
        return [json.loads(l) for l in f if l.strip()]


def _lanzar_modulo(modulo: str, env_extra: dict, timeout: float = None) -> subprocess.Popen:
    env = {**os.environ, **{k: str(v) for k, v in env_extra.items()}}
    return subprocess.Popen(
        [PYTHON, "-m", modulo],
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


# ==================== SECCIÓN A: RamHog (subprocess real) ====================

def test_a1_ram_sin_intervencion_llega_al_limite():
    """Nadie mata el proceso -> debe llegar solo al techo, resuelto_a_tiempo=False."""
    d = _tmp_dir("a1")
    env = {
        "SERVICES_DATA_DIR": d,
        "RAM_HOG_PIDFILE": os.path.join(d, "pid"),
        "RAM_HOG_TECHO_MB": "5",
        "SERVICIOS_PASO_INTERVALO_S": "0.1",
        "SERVICIOS_VELOCIDAD_MIN_MB_S": "3",
        "SERVICIOS_VELOCIDAD_MAX_MB_S": "3",
    }
    proc = _lanzar_modulo("soma.services.ram_hog", env)
    proc.wait(timeout=5)

    incidentes = _leer_incidentes(d)
    assert len(incidentes) == 1, f"esperaba 1 incidente, hay {len(incidentes)}"
    assert incidentes[0]["tipo"] == "RamHog"
    assert incidentes[0]["resuelto_a_tiempo"] is False


def test_a2_ram_con_intervencion_kill():
    """Matar el proceso a tiempo (SIGTERM) -> resuelto_a_tiempo=True, y RSS real subió antes de matar."""
    d = _tmp_dir("a2")
    pidfile = os.path.join(d, "pid")
    env = {
        "SERVICES_DATA_DIR": d,
        "RAM_HOG_PIDFILE": pidfile,
        "RAM_HOG_TECHO_MB": "500",  # alto, para que dé tiempo a matarlo antes
        "SERVICIOS_PASO_INTERVALO_S": "0.2",
        "SERVICIOS_VELOCIDAD_MIN_MB_S": "5",
        "SERVICIOS_VELOCIDAD_MAX_MB_S": "5",
    }
    proc = _lanzar_modulo("soma.services.ram_hog", env)
    time.sleep(1.2)  # dejar crecer un poco (RAM real)

    assert os.path.isfile(pidfile), "el proceso no escribió su pidfile"

    proc.terminate()  # SIGTERM
    proc.wait(timeout=5)

    incidentes = _leer_incidentes(d)
    assert len(incidentes) == 1, f"esperaba 1 incidente, hay {len(incidentes)}"
    assert incidentes[0]["resuelto_a_tiempo"] is True
    assert incidentes[0]["valor_al_terminar_mb"] > 0, "no reservó nada de RAM real antes de morir"

    assert not os.path.isfile(pidfile), "el pidfile debería haberse borrado al morir"


# ==================== SECCIÓN B: DiscoHog (subprocess real) ====================

def test_b1_disco_sin_intervencion_llega_al_limite():
    """Nadie limpia la carpeta -> debe llegar sola al techo, resuelto_a_tiempo=False."""
    d = _tmp_dir("b1")
    carpeta = os.path.join(d, "basura")
    env = {
        "SERVICES_DATA_DIR": d,
        "DISK_HOG_CARPETA": carpeta,
        "DISK_HOG_PIDFILE": os.path.join(d, "pid"),
        "DISK_HOG_TECHO_MB": "5",
        "SERVICIOS_PASO_INTERVALO_S": "0.1",
        "SERVICIOS_VELOCIDAD_MIN_MB_S": "3",
        "SERVICIOS_VELOCIDAD_MAX_MB_S": "3",
    }
    proc = _lanzar_modulo("soma.services.disco_hog", env)
    proc.wait(timeout=5)

    incidentes = _leer_incidentes(d)
    assert len(incidentes) == 1, f"esperaba 1 incidente, hay {len(incidentes)}"
    assert incidentes[0]["tipo"] == "DiscoHog"
    assert incidentes[0]["resuelto_a_tiempo"] is False


def test_b2_disco_con_intervencion_limpieza():
    """
    Limpiar la carpeta (borrar los archivos) mientras el proceso sigue
    vivo -> resuelto_a_tiempo=True. A diferencia de RAM, acá NO se mata
    el proceso — se interviene sobre los archivos, el proceso detecta
    la limpieza solo (polling, no señal).
    """
    d = _tmp_dir("b2")
    carpeta = os.path.join(d, "basura")
    env = {
        "SERVICES_DATA_DIR": d,
        "DISK_HOG_CARPETA": carpeta,
        "DISK_HOG_PIDFILE": os.path.join(d, "pid"),
        "DISK_HOG_TECHO_MB": "10",
        "SERVICIOS_PASO_INTERVALO_S": "0.15",
        "SERVICIOS_VELOCIDAD_MIN_MB_S": "2",
        "SERVICIOS_VELOCIDAD_MAX_MB_S": "2",
    }
    proc = _lanzar_modulo("soma.services.disco_hog", env)

    # Dejar crecer por encima del 30% del límite (umbral real que exige
    # el código para no marcar "limpiado" en el primerísimo paso —
    # bug encontrado y arreglado en la sesión de diseño, ver
    # growing_resource.py / disco_hog.py). Con velocidad=2MB/s y
    # techo=10MB, el umbral real es 3MB — 2s de espera da ~4MB, con
    # margen cómodo por encima del umbral, no al límite exacto.
    time.sleep(2.0)
    assert os.path.isdir(carpeta), "la carpeta de basura no se creó"
    tamano_antes = sum(os.path.getsize(os.path.join(carpeta, f)) for f in os.listdir(carpeta))
    assert tamano_antes >= 3.0 * 1024 * 1024, (
        f"no llegó al umbral del 30%% antes de limpiar — el test necesita "
        f"más margen de tiempo (creció {tamano_antes / 1024 / 1024:.1f}MB, "
        f"hacía falta >=3MB)"
    )

    # "El agente" limpia
    for f in os.listdir(carpeta):
        os.remove(os.path.join(carpeta, f))

    proc.wait(timeout=8)  # el proceso termina SOLO al detectar la limpieza

    incidentes = _leer_incidentes(d)
    assert len(incidentes) == 1, f"esperaba 1 incidente, hay {len(incidentes)}"
    assert incidentes[0]["resuelto_a_tiempo"] is True


# ==================== SECCIÓN C: objetivo responsivo al entorno ====================

def test_c1_limite_es_mitad_de_disponible_con_techo():
    """
    El límite real que usó la instancia (visible en el incidente) tiene
    que ser min(disponible/2, techo_duro) — con un techo bajo, el techo
    debería ganar siempre en esta máquina de test (tiene de sobra más
    del doble del techo disponible).
    """
    d = _tmp_dir("c1")
    env = {
        "SERVICES_DATA_DIR": d,
        "RAM_HOG_PIDFILE": os.path.join(d, "pid"),
        "RAM_HOG_TECHO_MB": "8",
        "SERVICIOS_PASO_INTERVALO_S": "0.1",
        "SERVICIOS_VELOCIDAD_MIN_MB_S": "4",
        "SERVICIOS_VELOCIDAD_MAX_MB_S": "4",
    }
    proc = _lanzar_modulo("soma.services.ram_hog", env)
    proc.wait(timeout=5)

    incidentes = _leer_incidentes(d)
    assert incidentes[0]["limite_mb"] == 8.0, (
        f"esperaba que el techo duro (8MB) ganara sobre la mitad de lo "
        f"disponible (mucho mayor en esta máquina): {incidentes[0]['limite_mb']}"
    )


# ==================== SECCIÓN D: supervisor (subprocess real) ====================

def test_d1_supervisor_relanza_tras_matar():
    """El supervisor detecta que RamHog murió y lo relanza con un PID distinto."""
    d = _tmp_dir("d1")
    ram_pidfile = os.path.join(d, "ram_pid")
    disco_carpeta = os.path.join(d, "disco")
    env = {
        "SERVICES_DATA_DIR": d,
        "RAM_HOG_PIDFILE": ram_pidfile,
        "DISK_HOG_CARPETA": disco_carpeta,
        "DISK_HOG_PIDFILE": os.path.join(d, "disco_pid"),
        "SUPERVISOR_PIDFILE": os.path.join(d, "sup_pid"),
        "SUPERVISOR_INTERVALO_S": "1",
        "RAM_HOG_TECHO_MB": "500",
        "DISK_HOG_TECHO_MB": "500",
        "SERVICIOS_PASO_INTERVALO_S": "0.5",
        "SERVICIOS_VELOCIDAD_MIN_MB_S": "0.2",
        "SERVICIOS_VELOCIDAD_MAX_MB_S": "0.2",
    }
    sup = _lanzar_modulo("soma.services.supervisor", env)
    try:
        # Margen generoso: en Docker, arrancar Python + importar psutil
        # + lanzar el subproceso puede tardar bastante más que en un
        # sandbox local — esto es margen de entorno, no lógica.
        _esperar_archivo(ram_pidfile, timeout=12)
        pid_original = int(open(ram_pidfile).read().strip())

        os.kill(pid_original, 15)  # SIGTERM directo, sin pasar por A10 (es el test del supervisor, no de A10)
        time.sleep(0.5)

        # Esperar a que el supervisor note la ausencia y relance
        pid_nuevo = None
        for _ in range(60):
            if os.path.isfile(ram_pidfile):
                candidato = int(open(ram_pidfile).read().strip())
                if candidato != pid_original:
                    pid_nuevo = candidato
                    break
            time.sleep(0.3)

        assert pid_nuevo is not None, "el supervisor no relanzó RamHog a tiempo"
        assert pid_nuevo != pid_original
    finally:
        sup.terminate()
        try:
            sup.wait(timeout=3)
        except subprocess.TimeoutExpired:
            sup.kill()
        # Limpieza de lo que el supervisor haya dejado vivo
        for pf in (ram_pidfile, os.path.join(d, "disco_pid")):
            if os.path.isfile(pf):
                try:
                    os.kill(int(open(pf).read().strip()), 9)
                except (ProcessLookupError, ValueError):
                    pass


def _esperar_archivo(path: str, timeout: float) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout:
        if os.path.isfile(path):
            return
        time.sleep(0.1)
    raise TimeoutError(f"{path} no apareció en {timeout}s")


# ==================== SECCIÓN E: incidentes.py (monkeypatch, in-process) ====================

def test_e1_registrar_y_listar():
    from soma.services import config

    d = _tmp_dir("e1")
    config.SERVICES_DATA_DIR = d
    config.INCIDENTES_PATH = os.path.join(d, "incidentes.jsonl")

    incidents.registrar({"tipo": "RamHog", "resuelto_a_tiempo": True, "timestamp": "2026-08-08T09:00:00"})
    incidents.registrar({"tipo": "RamHog", "resuelto_a_tiempo": False, "timestamp": "2026-08-08T10:00:00"})
    incidents.registrar({"tipo": "DiscoHog", "resuelto_a_tiempo": True, "timestamp": "2026-08-08T11:00:00"})

    assert len(incidents.listar_incidentes()) == 3
    assert len(incidents.listar_incidentes(tipo="RamHog")) == 2
    assert len(incidents.listar_incidentes(desde_timestamp="2026-08-08T10:00:00")) == 2
    assert incidents.leer_ultimo_incidente()["tipo"] == "DiscoHog"
    assert incidents.leer_ultimo_incidente(tipo="RamHog")["resuelto_a_tiempo"] is False


def test_e2_incidentes_desde_mantenimiento_sin_marcador():
    """Si el mantenimiento nunca corrió, se tratan TODOS los incidentes como 'desde siempre', no ninguno."""
    from soma.services import config
    from soma.memory import sleep

    d = _tmp_dir("e2")
    config.SERVICES_DATA_DIR = d
    config.INCIDENTES_PATH = os.path.join(d, "incidentes.jsonl")
    sleep.ULTIMO_MANTENIMIENTO_PATH = os.path.join(d, "nunca_existe.json")

    incidents.registrar({"tipo": "RamHog", "resuelto_a_tiempo": True, "timestamp": "2026-08-08T09:00:00"})

    assert sleep.ultimo_mantenimiento() is None
    resultado = incidents.incidentes_desde_mantenimiento()
    assert len(resultado) == 1, "sin marcador, debería devolver todos los incidentes, no ninguno"


def test_e3_incidentes_desde_mantenimiento_filtra():
    from soma.services import config
    from soma.memory import sleep

    d = _tmp_dir("e3")
    config.SERVICES_DATA_DIR = d
    config.INCIDENTES_PATH = os.path.join(d, "incidentes.jsonl")
    sleep.ULTIMO_MANTENIMIENTO_PATH = os.path.join(d, "marcador.json")

    incidents.registrar({"tipo": "RamHog", "resuelto_a_tiempo": True, "timestamp": "2026-08-08T09:00:00"})
    sleep._marcar_mantenimiento_corrido()
    marca = sleep.ultimo_mantenimiento()
    assert marca is not None

    incidents.registrar({"tipo": "DiscoHog", "resuelto_a_tiempo": False, "timestamp": marca})

    resultado = incidents.incidentes_desde_mantenimiento()
    assert len(resultado) == 1, f"esperaba solo el incidente posterior al mantenimiento, hay {len(resultado)}"
    assert resultado[0]["tipo"] == "DiscoHog"


# ==================== SECCIÓN F: verifier.py — check_recurso_resuelto_a_tiempo ====================

def test_f1_verifier_ram_resuelto():
    from soma.services import config
    from soma import verifier

    d = _tmp_dir("f1")
    config.SERVICES_DATA_DIR = d
    config.INCIDENTES_PATH = os.path.join(d, "incidentes.jsonl")

    incidents.registrar({"tipo": "RamHog", "resuelto_a_tiempo": True, "timestamp": "2026-08-08T09:00:00"})
    incidents.registrar({"tipo": "DiscoHog", "resuelto_a_tiempo": False, "timestamp": "2026-08-08T10:00:00"})

    r_ram = verifier.verify("libera la ram", "x")
    r_disco = verifier.verify("limpia el disco", "x")

    assert r_ram["verified"] is True, r_ram
    assert r_disco["verified"] is False, r_disco


def test_f2_verifier_sin_incidentes_no_verifica():
    from soma.services import config
    from soma import verifier

    d = _tmp_dir("f2")
    config.SERVICES_DATA_DIR = d
    config.INCIDENTES_PATH = os.path.join(d, "incidentes.jsonl")

    r = verifier.verify("libera memoria", "x")
    assert r["verified"] is False, "sin ningún incidente registrado, no debería verificar"


# ==================== SECCIÓN G: A10 en executor.py ====================

def test_g1_pkill_permitido_y_denegado():
    from soma import executor

    permitido = executor.assess_risk("pkill -f ram_hog")
    denegado = executor.assess_risk("pkill -f streamlit")

    assert permitido["safe"] is True, permitido
    assert denegado["safe"] is False, denegado


def test_g2_kill_pid_resuelve_proceso_real():
    """kill <PID> se autoriza SOLO si el PID resuelve a un proceso realmente en la lista blanca."""
    from soma import executor

    proc = subprocess.Popen([PYTHON, "-c", "import time; time.sleep(10)"])
    try:
        # Un sleep cualquiera nunca va a estar en SERVICIOS_MATABLES
        r = executor.assess_risk(f"kill {proc.pid}")
        assert r["safe"] is False, r
    finally:
        proc.kill()
        proc.wait()

    r_inexistente = executor.assess_risk("kill 999999999")
    assert r_inexistente["safe"] is False


def test_g3_rm_traversal_bloqueado():
    from soma import executor
    from soma.services import config as services_config

    carpeta = _tmp_dir("g3")
    services_config.CARPETAS_LIMPIABLES = {carpeta}

    permitido = executor.assess_risk(f"rm {carpeta}/basura.log")
    traversal = executor.assess_risk(f"rm {carpeta}/../fuera_de_la_carpeta.txt")
    sistema = executor.assess_risk("rm /etc/passwd")

    assert permitido["safe"] is True, permitido
    assert traversal["safe"] is False, traversal
    assert sistema["safe"] is False, sistema


def test_g4_compuesto_con_segmento_malo_bloquea_todo():
    from soma import executor

    r = executor.assess_risk("pkill -f ram_hog && rm -rf /etc")
    assert r["safe"] is False, "un segundo segmento peligroso debe bloquear el comando completo"


# ==================== RUNNER ====================

TESTS = [
    ("A1", "RAM sin intervención llega al límite", test_a1_ram_sin_intervencion_llega_al_limite),
    ("A2", "RAM con kill a tiempo", test_a2_ram_con_intervencion_kill),
    ("B1", "Disco sin intervención llega al límite", test_b1_disco_sin_intervencion_llega_al_limite),
    ("B2", "Disco con limpieza a tiempo", test_b2_disco_con_intervencion_limpieza),
    ("C1", "Límite = mitad disponible con techo duro", test_c1_limite_es_mitad_de_disponible_con_techo),
    ("D1", "Supervisor relanza tras matar", test_d1_supervisor_relanza_tras_matar),
    ("E1", "Incidentes: registrar y listar/filtrar", test_e1_registrar_y_listar),
    ("E2", "Incidentes sin marcador de mantenimiento", test_e2_incidentes_desde_mantenimiento_sin_marcador),
    ("E3", "Incidentes filtrados por mantenimiento", test_e3_incidentes_desde_mantenimiento_filtra),
    ("F1", "verifier: RAM resuelto / Disco no resuelto", test_f1_verifier_ram_resuelto),
    ("F2", "verifier: sin incidentes no verifica", test_f2_verifier_sin_incidentes_no_verifica),
    ("G1", "A10: pkill permitido/denegado", test_g1_pkill_permitido_y_denegado),
    ("G2", "A10: kill <PID> resuelve proceso real", test_g2_kill_pid_resuelve_proceso_real),
    ("G3", "A10: rm con traversal bloqueado", test_g3_rm_traversal_bloqueado),
    ("G4", "A10: compuesto con segmento malo bloquea todo", test_g4_compuesto_con_segmento_malo_bloquea_todo),
]


def run():
    print("=" * 90)
    print("SUITE — soma/services/ (RecursoCreciente, supervisor, A10, verificación)")
    print("=" * 90)
    print()

    resultados = []
    for codigo, nombre, fn in TESTS:
        t0 = time.time()
        try:
            fn()
            resultados.append((codigo, nombre, True, None, time.time() - t0))
        except AssertionError as e:
            resultados.append((codigo, nombre, False, str(e), time.time() - t0))
        except Exception as e:
            resultados.append((codigo, nombre, False, f"{type(e).__name__}: {e}", time.time() - t0))

    print()
    for codigo, nombre, ok, error, dt in resultados:
        marca = "✅" if ok else "❌"
        print(f"{marca} {codigo}  [{dt:5.1f}s] {nombre}")
        if error:
            print(f"      {error}")

    total = len(resultados)
    pasaron = sum(1 for _, _, ok, _, _ in resultados if ok)
    print()
    print("=" * 90)
    print(f"RESULTADO: {pasaron}/{total} tests pasaron")
    print("=" * 90)
    return pasaron == total


if __name__ == "__main__":
    ok = run()
    sys.exit(0 if ok else 1)