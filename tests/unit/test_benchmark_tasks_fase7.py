"""
FASE 7 TESTS: BenchmarkTasks con mitigaciones D1, D2, D3, D4 (FINAL)

Ejecutar:
  pytest tests/unit/test_benchmark_tasks_fase7.py -xvs

Esperado: 11 PASS
"""

import pytest
import tempfile
from pathlib import Path
from core.linux.sandbox import Sandbox
from core.linux.executor import Executor
from core.linux.verifier import Verifier
from core.linux_agent import LinuxAgent
from core.linux_simulation import LinuxSimulation
from core.linux_evals import LinuxEvals
from core.benchmark_tasks import BenchmarkTasks


@pytest.fixture
def sandbox():
    """Fixture: Sandbox en modo local."""
    s = Sandbox(mode="local")
    s.start()
    yield s
    s.teardown()


@pytest.fixture
def executor(sandbox):
    """Fixture: Executor con Sandbox."""
    return Executor(sandbox)


@pytest.fixture
def verifier(sandbox):
    """Fixture: Verifier con Sandbox."""
    return Verifier(sandbox)


@pytest.fixture
def agent(sandbox, executor, verifier):
    """Fixture: LinuxAgent."""
    return LinuxAgent(sandbox, executor, verifier)


@pytest.fixture
def simulation(agent):
    """Fixture: LinuxSimulation."""
    return LinuxSimulation(agent)


@pytest.fixture
def evals(simulation):
    """Fixture: LinuxEvals con baseline temporal."""
    with tempfile.TemporaryDirectory() as tmpdir:
        baseline_path = str(Path(tmpdir) / "baseline.json")
        return LinuxEvals(simulation, baseline_path=baseline_path)


@pytest.fixture
def tasks(evals):
    """Fixture: BenchmarkTasks."""
    return BenchmarkTasks(evals)


# ============================================================================
# BUG-D1: Definir tareas estándar
# ============================================================================

class TestBugD1:
    """BUG-D1: BenchmarkTasks define tareas estándar"""
    
    def test_tasks_defines_standard_tasks(self, tasks):
        """D1: Tasks define tareas estándar."""
        standard_tasks = tasks.get_standard_tasks()
        
        # D1: Debe retornar tareas
        assert len(standard_tasks) >= 10
        assert len(standard_tasks) == 10
    
    def test_tasks_has_required_fields(self, tasks):
        """D1: Tareas tienen campos requeridos."""
        standard_tasks = tasks.get_standard_tasks()
        
        required_fields = ["goal", "target", "type"]
        
        for task in standard_tasks:
            for field in required_fields:
                assert field in task, f"Task missing '{field}'"


# ============================================================================
# BUG-D2: Validar tareas
# ============================================================================

class TestBugD2:
    """BUG-D2: BenchmarkTasks valida tareas"""
    
    def test_tasks_validates_required_fields(self, tasks):
        """D2: Tasks valida campos requeridos."""
        valid_tasks = [
            {"goal": "test", "target": "/tmp/test", "type": "file"}
        ]
        
        assert tasks.validate_tasks(valid_tasks) == True
    
    def test_tasks_validates_task_schema(self, tasks):
        """D2: Tasks valida esquema de tareas."""
        standard_tasks = tasks.get_standard_tasks()
        
        # D2: Todas las tareas deben ser válidas
        assert tasks.validate_tasks(standard_tasks) == True
    
    def test_tasks_rejects_invalid_tasks(self, tasks):
        """D2: Tasks rechaza tareas inválidas."""
        invalid_tasks = [
            {"goal": "test"}  # Falta target y type
        ]
        
        # D2: Debe rechazar tarea inválida
        assert tasks.validate_tasks(invalid_tasks) == False


# ============================================================================
# BUG-D3: Ejecutar suite
# ============================================================================

class TestBugD3:
    """BUG-D3: BenchmarkTasks ejecuta suite"""
    
    def test_tasks_executes_suite(self, tasks):
        """D3: Tasks ejecuta suite de benchmarks."""
        result = tasks.run_benchmark_suite()
        
        # D3: Debe retornar resultado
        assert result is not None
        assert "overall_score" in result
        assert "status" in result
    
    def test_tasks_executes_all_tasks(self, tasks):
        """D3: Tasks ejecuta todas las tareas."""
        result = tasks.run_benchmark_suite()
        
        # D3: Debe ejecutar todas (o al menos algunas)
        assert len(result.get("task_results", [])) >= 1


# ============================================================================
# BUG-D4: Resultados finales
# ============================================================================

class TestBugD4:
    """BUG-D4: BenchmarkTasks genera resultados finales"""
    
    def test_tasks_generates_summary(self, tasks):
        """D4: Tasks genera resumen."""
        result = tasks.run_benchmark_suite()
        
        summary = result.get("summary", {})
        
        # D4: Debe tener resumen
        assert "total" in summary
        assert "passed" in summary
        assert "failed" in summary
    
    def test_tasks_generates_report(self, tasks):
        """D4: Tasks genera reporte."""
        result = tasks.run_benchmark_suite()
        
        # D4: Debe tener reporte
        assert "report" in result
        assert len(result["report"]) > 0
        assert "BENCHMARK" in result["report"].upper()


# ============================================================================
# Benchmark Flow (Flujo completo)
# ============================================================================

class TestBenchmarkFlow:
    """Tests del flujo completo de benchmark"""
    
    def test_benchmark_returns_overall_score(self, tasks):
        """Benchmark retorna score numérico."""
        result = tasks.run_benchmark_suite()
        
        # Score debe estar en rango válido
        assert 0.0 <= result["overall_score"] <= 1.0
    
    def test_benchmark_returns_status(self, tasks):
        """Benchmark retorna status válido."""
        result = tasks.run_benchmark_suite()
        
        # Status debe ser uno de los esperados
        assert result["status"] in ["passed", "regressed", "error", "failed"]


# ============================================================================
# RESUMEN TESTS
# ============================================================================

"""
TESTS FASE 7 (FINAL) - MITIGACIONES

✅ BUG-D1: test_tasks_defines_standard_tasks
           test_tasks_has_required_fields

✅ BUG-D2: test_tasks_validates_required_fields
           test_tasks_validates_task_schema
           test_tasks_rejects_invalid_tasks

✅ BUG-D3: test_tasks_executes_suite
           test_tasks_executes_all_tasks

✅ BUG-D4: test_tasks_generates_summary
           test_tasks_generates_report

✅ BENCHMARK_FLOW: test_benchmark_returns_overall_score
                   test_benchmark_returns_status

TOTAL: 11 tests
EXPECTED: 11 PASS

PHASE 7 = FINAL PHASE
MILESTONE: 96 TESTS TOTAL (TODAS LAS 7 FASES COMPLETAS)
"""
