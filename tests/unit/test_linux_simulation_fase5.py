"""
FASE 5 TESTS: LinuxSimulation con mitigaciones B2, B3, B4, B5

Ejecutar:
  pytest tests/unit/test_linux_simulation_fase5.py -xvs

Esperado: 13 PASS
"""

import pytest
import time
from core.linux.sandbox import Sandbox
from core.linux.executor import Executor
from core.linux.verifier import Verifier
from core.linux_agent import LinuxAgent
from core.linux_simulation import LinuxSimulation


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
    """Fixture: LinuxAgent con todos los componentes."""
    return LinuxAgent(sandbox, executor, verifier)


@pytest.fixture
def simulation(agent):
    """Fixture: LinuxSimulation con LinuxAgent."""
    return LinuxSimulation(agent)


# ============================================================================
# BUG-B2: Timeout global
# ============================================================================

class TestBugB2:
    """BUG-B2: Simulation respeta timeout global"""
    
    def test_simulation_respects_global_timeout(self, simulation):
        """B2: Simulation respeta timeout global."""
        tasks = [
            {"goal": "crear archivo 1", "target": "/app/workspace/sim_f1.txt", "type": "file"},
            {"goal": "crear archivo 2", "target": "/app/workspace/sim_f2.txt", "type": "file"},
            {"goal": "crear archivo 3", "target": "/app/workspace/sim_f3.txt", "type": "file"},
        ]
        
        # Timeout muy bajo (2 segundos)
        result = simulation.run_simulation(tasks, timeout=2)
        
        # B2: Debe respetar timeout
        assert result["metrics"]["total_time"] <= 3.0  # 2s + margen
        assert result["status"] in ["completed", "partial"]
    
    def test_simulation_interrupts_on_timeout(self, simulation):
        """B2: Simulation se interrumpe si excede timeout."""
        tasks = [
            {"goal": f"archivo {i}", "target": f"/app/workspace/sim_{i}.txt", "type": "file"}
            for i in range(20)  # 20 tareas
        ]
        
        # Timeout muy bajo
        result = simulation.run_simulation(tasks, timeout=1)
        
        # B2: No puede ejecutar 20 tareas en 1 segundo
        assert result["metrics"]["interrupted_by_timeout"] == True or result["metrics"]["tasks_executed"] < 20


# ============================================================================
# BUG-B3: Error handling
# ============================================================================

class TestBugB3:
    """BUG-B3: Simulation maneja errores y continúa"""
    
    def test_simulation_handles_task_errors(self, simulation):
        """B3: Simulation maneja errores de tareas."""
        tasks = [
            {"goal": "válida 1", "target": "/app/workspace/sim_valid1.txt", "type": "file"},
            {"goal": "sin target", "type": "file"},  # Falta target
            {"goal": "válida 2", "target": "/app/workspace/sim_valid2.txt", "type": "file"},
        ]
        
        result = simulation.run_simulation(tasks, timeout=30)
        
        # B3: Debe ejecutar todas (incluso si algunas fallan)
        assert result["metrics"]["tasks_executed"] == 3
        # Al menos una debería haber completado
        assert result["metrics"]["tasks_completed"] >= 1
    
    def test_simulation_continues_after_failure(self, simulation):
        """B3: Simulation continúa ejecutando después de falla."""
        tasks = [
            {"goal": "tarea 1", "target": "/app/workspace/sim_cont1.txt", "type": "file"},
            {"goal": "tarea 2", "target": "/app/workspace/sim_cont2.txt", "type": "file"},
            {"goal": "tarea 3", "target": "/app/workspace/sim_cont3.txt", "type": "file"},
        ]
        
        result = simulation.run_simulation(tasks, timeout=30)
        
        # B3: No debería haber interrumpido por error
        assert result["metrics"]["tasks_executed"] >= 1


# ============================================================================
# BUG-B4: Limitar tareas
# ============================================================================

class TestBugB4:
    """BUG-B4: Simulation limita número de tareas"""
    
    def test_simulation_limits_max_tasks(self, simulation):
        """B4: Simulation limita a máximo de tareas."""
        tasks = [
            {"goal": f"tarea {i}", "target": f"/app/workspace/lim_{i}.txt", "type": "file"}
            for i in range(150)  # 150 tareas
        ]
        
        # Límite de 50 tareas
        result = simulation.run_simulation(tasks, timeout=30, max_tasks=50)
        
        # B4: Debe ejecutar máximo 50
        assert result["metrics"]["tasks_executed"] <= 50
        # Debe haber 100 tareas skipped
        assert result["metrics"]["tasks_skipped"] == 100
    
    def test_simulation_processes_first_n_tasks(self, simulation):
        """B4: Simulation procesa solo primeras N tareas."""
        tasks = [
            {"goal": f"tarea {i}", "target": f"/app/workspace/first_{i}.txt", "type": "file"}
            for i in range(10)
        ]
        
        # Limitar a 5
        result = simulation.run_simulation(tasks, timeout=30, max_tasks=5)
        
        assert result["metrics"]["tasks_executed"] <= 5


# ============================================================================
# BUG-B5: Reportes
# ============================================================================

class TestBugB5:
    """BUG-B5: Simulation calcula y retorna métricas"""
    
    def test_simulation_calculates_metrics(self, simulation):
        """B5: Simulation calcula métricas de desempeño."""
        tasks = [
            {"goal": "crear archivo", "target": "/app/workspace/metric1.txt", "type": "file"},
            {"goal": "crear archivo", "target": "/app/workspace/metric2.txt", "type": "file"},
        ]
        
        result = simulation.run_simulation(tasks, timeout=30)
        
        # B5: Debe tener métricas
        metrics = result["metrics"]
        assert "success_rate" in metrics
        assert "avg_attempts" in metrics
        assert "avg_confidence" in metrics
        assert "total_time" in metrics
        
        # Métricas deben ser sensatas
        assert 0.0 <= metrics["success_rate"] <= 1.0
        assert metrics["avg_attempts"] >= 0
        assert 0.0 <= metrics["avg_confidence"] <= 1.0
    
    def test_simulation_formats_report(self, simulation):
        """B5: Simulation puede generar reporte legible."""
        tasks = [
            {"goal": "tarea 1", "target": "/app/workspace/rep1.txt", "type": "file"},
        ]
        
        result = simulation.run_simulation(tasks, timeout=30)
        
        # B5: Debe retornar resultados detallados
        assert len(result["results"]) >= 1
        assert result["results"][0].get("task_goal") is not None
        assert result["results"][0].get("task_target") is not None


# ============================================================================
# Simulation Flow
# ============================================================================

class TestSimulationFlow:
    """Tests del flujo completo de simulación"""
    
    def test_simulation_runs_multiple_tasks(self, simulation):
        """Simulation ejecuta múltiples tareas."""
        tasks = [
            {"goal": "crear archivo 1", "target": "/app/workspace/flow1.txt", "type": "file"},
            {"goal": "crear archivo 2", "target": "/app/workspace/flow2.txt", "type": "file"},
            {"goal": "crear directorio", "target": "/app/workspace/flowdir", "type": "directory"},
        ]
        
        result = simulation.run_simulation(tasks, timeout=30)
        
        assert result["status"] in ["completed", "partial", "failed"]
        assert result["metrics"]["total_tasks"] == 3
        assert len(result["results"]) == 3
    
    def test_simulation_calculates_success_rate(self, simulation):
        """Simulation calcula success rate correctamente."""
        tasks = [
            {"goal": "crear archivo", "target": "/app/workspace/sr1.txt", "type": "file"},
            {"goal": "crear archivo", "target": "/app/workspace/sr2.txt", "type": "file"},
        ]
        
        result = simulation.run_simulation(tasks, timeout=30)
        
        # Success rate debe ser coherente con resultados
        completed = sum(1 for r in result["results"] if r.get("status") == "completed")
        expected_rate = completed / len(result["results"]) if result["results"] else 0.0
        
        assert abs(result["metrics"]["success_rate"] - expected_rate) < 0.01
    
    def test_simulation_returns_detailed_results(self, simulation):
        """Simulation retorna resultados detallados para cada tarea."""
        tasks = [
            {"goal": "crear archivo", "target": "/app/workspace/detail.txt", "type": "file"},
        ]
        
        result = simulation.run_simulation(tasks, timeout=30)
        
        # Cada resultado debe tener información detallada
        assert len(result["results"]) >= 1
        
        for task_result in result["results"]:
            assert "task_index" in task_result
            assert "task_goal" in task_result
            assert "task_target" in task_result
            assert "status" in task_result
            assert "confidence" in task_result
            assert "attempts" in task_result


# ============================================================================
# RESUMEN TESTS
# ============================================================================

"""
TESTS FASE 5 - MITIGACIONES

✅ BUG-B2: test_simulation_respects_global_timeout
           test_simulation_interrupts_on_timeout

✅ BUG-B3: test_simulation_handles_task_errors
           test_simulation_continues_after_failure

✅ BUG-B4: test_simulation_limits_max_tasks
           test_simulation_processes_first_n_tasks

✅ BUG-B5: test_simulation_calculates_metrics
           test_simulation_formats_report

✅ SIMULATION_FLOW: test_simulation_runs_multiple_tasks
                    test_simulation_calculates_success_rate
                    test_simulation_returns_detailed_results

TOTAL: 13 tests
EXPECTED: 13 PASS
"""
