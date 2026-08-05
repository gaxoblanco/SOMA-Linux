"""
soma/memory/tests/test_reports.py — Reportes de inconsistencia
(memoria vs. filesystem real). Ver DESIGN.md, sección "Reportes de
inconsistencia".

Mockeado, SIN Ollama — a propósito: reports.py es 100% determinista
(comparación de hashes y os.path.isfile()), el LLM no participa en
ninguna decisión acá. El único lugar donde entra Ollama en el flujo
real es generando el comando que crea/edita el archivo, y eso no es
lo que se está probando.

Mismo patrón que test_memoria_conversacional.py: cada test hace sus
propios asserts, el runner los corre todos y reporta, no corta en el
primer fallo.

Uso:
  docker exec -e MEMORY_DIR=/tmp/test_reports_mem -e WORKSPACE_DIR=/tmp/test_reports_ws \\
    soma-agent-app python3 soma/memory/tests/test_reports.py
"""

import os
import sys
import shutil
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))

from soma import config
from soma.agent import ImprovedAgent
from soma.memory import reports, store, sleep


# ==================== HELPERS ====================

def _clean_slate():
    for path in (config.WORKSPACE, store.MEMORY_ROOT):
        if os.path.isdir(path):
            shutil.rmtree(path)
        os.makedirs(path, exist_ok=True)


def _nuevo_agente_mockeado(respuestas_llm):
    agent = ImprovedAgent()
    captured = []

    def fake_call_llm(prompt, *a, **kw):
        captured.append(prompt)
        i = len(captured) - 1
        return respuestas_llm[i] if i < len(respuestas_llm) else "true"

    patches = [
        patch("soma.llm.call_llm", side_effect=fake_call_llm),
        patch("soma.llm.explain_result", return_value="listo"),
        patch("soma.verifier.verify", return_value={"verified": True, "confidence": 1.0}),
    ]
    for p in patches:
        p.start()

    return agent, captured, patches


def _stop(patches):
    for p in patches:
        p.stop()


# ==================== TESTS ====================

def test_e1_deteccion_de_edicion_externa():
    """Crear archivo, editarlo por fuera del agente, mencionarlo -> debe aparecer el aviso."""
    agent, captured, patches = _nuevo_agente_mockeado(["echo hola > nota.txt", "cat nota.txt"])
    try:
        agent.execute_command("crea un archivo nota.txt con el texto hola")
        assert agent.last_reportes_detectados == [], \
            f"no debería haber inconsistencia recién creado: {agent.last_reportes_detectados}"

        # Edición externa — simula alguien tocando el archivo por
        # fuera del agente (a mano, otro proceso)
        path = os.path.join(config.WORKSPACE, "nota.txt")
        with open(path, "w") as f:
            f.write("esto lo edité a mano, sin pasar por el agente")

        resp, exit_code, output = agent.execute_command("muestra el contenido de nota.txt")

        assert agent.last_reportes_detectados, "debería haber detectado la inconsistencia"
        assert agent.last_reportes_detectados[0]["tipo"] == "contenido_diferente"
        assert "inconsistencia" in resp.lower(), f"la respuesta debería mencionarlo: {resp!r}"
    finally:
        _stop(patches)


def test_e2_autoresolucion():
    """Una vez corregido, el reporte debe desaparecer solo — sin que nadie lo 'descarte' a mano."""
    agent, captured, patches = _nuevo_agente_mockeado(["echo hola > nota.txt", "echo arreglado > nota.txt"])
    try:
        agent.execute_command("crea un archivo nota.txt con el texto hola")

        path = os.path.join(config.WORKSPACE, "nota.txt")
        with open(path, "w") as f:
            f.write("edición externa")

        # Mención + ejecución del comando que corrige, en un solo turno:
        # el chequeo (temprano, antes del comando) SÍ va a encontrar la
        # inconsistencia todavía vigente en este turno puntual — la
        # autoresolución se confirma recién en el turno SIGUIENTE.
        agent.execute_command("arregla nota.txt")
        assert reports.get_reporte(path) is not None, \
            "el reporte tiene que seguir activo en el turno que recién corrigió"

        # Turno siguiente: ahora sí, ya consistente
        resp, exit_code, output = agent.execute_command("muestra el contenido de nota.txt")
        assert agent.last_reportes_detectados == [], \
            f"debería haberse autoresuelto: {agent.last_reportes_detectados}"
        assert reports.get_reporte(path) is None
        assert "inconsistencia" not in resp.lower()
    finally:
        _stop(patches)


def test_e3_sin_problemas_no_avisa():
    """Control negativo: mencionar un archivo que nunca tuvo problemas no debe generar ningún aviso."""
    agent, captured, patches = _nuevo_agente_mockeado(["echo hola > nota.txt", "cat nota.txt"])
    try:
        agent.execute_command("crea un archivo nota.txt con el texto hola")
        resp, exit_code, output = agent.execute_command("muestra el contenido de nota.txt")

        assert agent.last_reportes_detectados == [], agent.last_reportes_detectados
        assert "inconsistencia" not in resp.lower()
    finally:
        _stop(patches)


def test_e4_barrido_completo_sin_mencion():
    """sleep.check_integridad_archivos() debe encontrar la inconsistencia aunque nadie la haya mencionado en un turno puntual."""
    agent, captured, patches = _nuevo_agente_mockeado(["echo hola > nota.txt"])
    try:
        agent.execute_command("crea un archivo nota.txt con el texto hola")

        path = os.path.join(config.WORKSPACE, "nota.txt")
        with open(path, "w") as f:
            f.write("edición externa, nadie la menciona en ningún turno")

        # Sin ningún turno que mencione "nota.txt" — solo el barrido completo
        resultado = sleep.check_integridad_archivos()
        assert resultado["inconsistencias_encontradas"] == 1, resultado
        assert reports.get_reporte(path) is not None
    finally:
        _stop(patches)


# ==================== RUNNER ====================

TESTS = [
    ("E1", "Detección de edición externa", test_e1_deteccion_de_edicion_externa),
    ("E2", "Autoresolución", test_e2_autoresolucion),
    ("E3", "Sin problemas no avisa (control negativo)", test_e3_sin_problemas_no_avisa),
    ("E4", "Barrido completo sin mención puntual", test_e4_barrido_completo_sin_mencion),
]


def run():
    print("=" * 90)
    print("SUITE — Reportes de inconsistencia (memoria vs. filesystem real)")
    print("=" * 90)

    resultados = []
    for codigo, nombre, fn in TESTS:
        _clean_slate()
        try:
            fn()
            resultados.append((codigo, nombre, True, None))
        except AssertionError as e:
            resultados.append((codigo, nombre, False, str(e)))
        except Exception as e:
            resultados.append((codigo, nombre, False, f"{type(e).__name__}: {e}"))

    print()
    for codigo, nombre, ok, error in resultados:
        marca = "✅" if ok else "❌"
        print(f"{marca} {codigo}  {nombre}")
        if error:
            print(f"      {error}")

    total = len(resultados)
    pasaron = sum(1 for _, _, ok, _ in resultados if ok)
    print()
    print("=" * 90)
    print(f"RESULTADO: {pasaron}/{total} tests pasaron")
    print("=" * 90)

    return pasaron == total


if __name__ == "__main__":
    ok = run()
    sys.exit(0 if ok else 1)
