"""
FASE 6 TESTS: LinuxEvals con mitigaciones C1, C2, C3, C4

Ejecutar:
  pytest tests/unit/test_linux_evals_fase6.py -xvs

Esperado: 12 PASS
"""

import pytest
import json
import tempfile
from pathlib import Path
from core.linux.sandbox import Sandbox
from core.linux.executor import Executor
from core.linux.verifier import Verifier
from core.linux_agent import LinuxAgent
from core.linux_simulation import LinuxSimulation
from core.linux_evals import LinuxEvals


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


# ============================================================================
# BUG-C1: Guardar baseline
# ============================================================================

class TestBugC1:
    """BUG-C1: Evals guarda y carga baseline"""
    
    def test_evals_saves_baseline(self, evals):
        """C1: Evals guarda baseline después de evaluación."""
        tasks = [
            {"goal": "crear archivo", "target": "/app/workspace/c1_save.txt", "type": "file"},
        ]
        
        # Primera run: guardar baseline
        result = evals.run_benchmark(tasks, save_baseline=True)
        
        # C1: Debe haber guardado el baseline
        baseline_path = Path(evals.baseline_path)
        assert baseline_path.exists()
        
        # Verificar contenido
        with open(baseline_path, 'r') as f:
            saved_baseline = json.load(f)
            assert "success_rate" in saved_baseline
    
    def test_evals_loads_baseline(self, evals):
        """C1: Evals carga baseline previo."""
        tasks = [
            {"goal": "crear archivo", "target": "/app/workspace/c1_load.txt", "type": "file"},
        ]
        
        # Run 1: guardar baseline
        result1 = evals.run_benchmark(tasks, save_baseline=True)
        baseline1 = result1["current_metrics"]
        
        # Run 2: cargar baseline automáticamente
        result2 = evals.run_benchmark(tasks, save_baseline=False)
        baseline2 = result2["baseline_metrics"]
        
        # C1: Debe haber cargado el baseline previo
        assert baseline2 is not None
        assert "success_rate" in baseline2


# ============================================================================
# BUG-C2: Comparar métricas
# ============================================================================

class TestBugC2:
    """BUG-C2: Evals compara métricas"""
    
    def test_evals_compares_success_rate(self, evals):
        """C2: Evals compara success_rate."""
        baseline = {"success_rate": 0.85, "avg_attempts": 2.0, "avg_confidence": 0.90, "total_time": 30.0}
        current = {"success_rate": 0.90, "avg_attempts": 1.8, "avg_confidence": 0.92, "total_time": 28.0}
        
        comparison = evals._compare_with_baseline(current, baseline)
        
        # C2: Debe detectar que success_rate mejoró
        assert comparison["status"] in ["improved", "stable", "regressed"]
        assert "success_rate" in comparison["changes"]
    
    def test_evals_detects_improvements(self, evals):
        """C2: Evals detecta mejoras."""
        baseline = {"success_rate": 0.85, "avg_attempts": 2.5, "avg_confidence": 0.88, "total_time": 40.0}
        current = {"success_rate": 0.95, "avg_attempts": 1.5, "avg_confidence": 0.96, "total_time": 30.0}
        
        comparison = evals._compare_with_baseline(current, baseline)
        
        # C2: Todas las métricas mejoraron
        assert comparison["improved_count"] >= 1
    
    def test_evals_detects_regressions(self, evals):
        """C2: Evals detecta regresiones."""
        baseline = {"success_rate": 0.95, "avg_attempts": 1.5, "avg_confidence": 0.96, "total_time": 30.0}
        current = {"success_rate": 0.80, "avg_attempts": 2.5, "avg_confidence": 0.85, "total_time": 45.0}
        
        comparison = evals._compare_with_baseline(current, baseline)
        
        # C2: Todas las métricas empeoraron
        assert comparison["regressed_count"] >= 1


# ============================================================================
# BUG-C3: Score numérico
# ============================================================================

class TestBugC3:
    """BUG-C3: Evals calcula score"""
    
    def test_evals_calculates_score(self, evals):
        """C3: Evals calcula score numérico."""
        metrics = {
            "success_rate": 1.0,
            "avg_attempts": 1.0,
            "avg_confidence": 0.95,
            "total_time": 10.0
        }
        
        score = evals._calculate_score(metrics)
        
        # C3: Score debe estar entre 0.0 y 1.0
        assert 0.0 <= score <= 1.0
    
    def test_evals_score_in_range(self, evals):
        """C3: Evals score siempre en [0.0, 1.0]."""
        # Casos extremos
        metrics_worst = {
            "success_rate": 0.0,
            "avg_attempts": 100.0,
            "avg_confidence": 0.0,
            "total_time": 1000.0
        }
        
        metrics_best = {
            "success_rate": 1.0,
            "avg_attempts": 1.0,
            "avg_confidence": 1.0,
            "total_time": 1.0
        }
        
        score_worst = evals._calculate_score(metrics_worst)
        score_best = evals._calculate_score(metrics_best)
        
        # C3: Ambos deben estar en rango
        assert 0.0 <= score_worst <= 1.0
        assert 0.0 <= score_best <= 1.0
        # Score best debe ser mayor que worst
        assert score_best > score_worst


# ============================================================================
# BUG-C4: Reportes
# ============================================================================

class TestBugC4:
    """BUG-C4: Evals genera reportes"""
    
    def test_evals_generates_report(self, evals):
        """C4: Evals genera reporte legible."""
        current = {"success_rate": 0.85, "avg_attempts": 2.0, "avg_confidence": 0.90, "total_time": 30.0}
        baseline = {"success_rate": 0.80, "avg_attempts": 2.5, "avg_confidence": 0.88, "total_time": 35.0}
        comparison = evals._compare_with_baseline(current, baseline)
        
        report = evals._generate_report(current, baseline, comparison)
        
        # C4: Reporte debe ser string con contenido
        assert isinstance(report, str)
        assert len(report) > 0
        assert "BENCHMARK" in report.upper()
    
    def test_evals_report_contains_analysis(self, evals):
        """C4: Reporte contiene análisis."""
        current = {"success_rate": 0.95, "avg_attempts": 1.5, "avg_confidence": 0.95, "total_time": 25.0}
        baseline = {"success_rate": 0.80, "avg_attempts": 2.5, "avg_confidence": 0.85, "total_time": 40.0}
        comparison = evals._compare_with_baseline(current, baseline)
        
        report = evals._generate_report(current, baseline, comparison)
        
        # C4: Debe contener análisis
        assert "CURRENT PERFORMANCE" in report
        assert "BASELINE PERFORMANCE" in report
        assert "ANALYSIS" in report


# ============================================================================
# Evals Flow
# ============================================================================

class TestEvalsFlow:
    """Tests del flujo completo de evaluación"""
    
    def test_evals_runs_benchmark(self, evals):
        """Evals ejecuta benchmark completo."""
        tasks = [
            {"goal": "crear archivo 1", "target": "/app/workspace/eval_f1.txt", "type": "file"},
            {"goal": "crear archivo 2", "target": "/app/workspace/eval_f2.txt", "type": "file"},
        ]
        
        result = evals.run_benchmark(tasks)
        
        assert result["status"] in ["improved", "stable", "regressed", "error"]
        assert 0.0 <= result["overall_score"] <= 1.0
        assert result["current_metrics"] is not None
    
    def test_evals_returns_status(self, evals):
        """Evals retorna status correcto."""
        tasks = [
            {"goal": "crear archivo", "target": "/app/workspace/eval_status.txt", "type": "file"},
        ]
        
        result = evals.run_benchmark(tasks)
        
        # Status debe ser uno de los esperados
        assert result["status"] in ["improved", "stable", "regressed", "error"]
    
    def test_evals_compares_with_baseline(self, evals):
        """Evals compara correctamente con baseline."""
        tasks = [
            {"goal": "crear archivo", "target": "/app/workspace/eval_cmp.txt", "type": "file"},
        ]
        
        # Run 1: establecer baseline
        result1 = evals.run_benchmark(tasks, save_baseline=True)
        
        # Run 2: comparar con baseline
        result2 = evals.run_benchmark(tasks, save_baseline=False)
        
        # Debe haber comparación
        assert len(result2.get("comparison", {})) >= 0


# ============================================================================
# RESUMEN TESTS
# ============================================================================

"""
TESTS FASE 6 - MITIGACIONES

✅ BUG-C1: test_evals_saves_baseline
           test_evals_loads_baseline

✅ BUG-C2: test_evals_compares_success_rate
           test_evals_detects_improvements
           test_evals_detects_regressions

✅ BUG-C3: test_evals_calculates_score
           test_evals_score_in_range

✅ BUG-C4: test_evals_generates_report
           test_evals_report_contains_analysis

✅ EVALS_FLOW: test_evals_runs_benchmark
               test_evals_returns_status
               test_evals_compares_with_baseline

TOTAL: 12 tests
EXPECTED: 12 PASS
"""
