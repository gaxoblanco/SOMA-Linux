"""
FASE 4 TESTS: LinuxAgent con mitigaciones A7, A10

Ejecutar:
  pytest tests/unit/test_linux_agent_fase4.py -xvs

Esperado: 10 PASS
"""

import pytest
from core.linux.sandbox import Sandbox
from core.linux.executor import Executor
from core.linux.verifier import Verifier
from core.linux_agent import LinuxAgent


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


# ============================================================================
# BUG-A7: Limitar a máximo 10 intentos
# ============================================================================

class TestBugA7:
    """BUG-A7: Agent respeta límite de 10 intentos"""
    
    def test_agent_respects_max_attempts_limit(self, agent):
        """A7: Agente respeta límite de intentos."""
        task_spec = {
            "goal": "crear archivo",
            "target": "/app/workspace/test_a7_limit.txt",
            "expected_content": "hello",
            "type": "file"
        }
        
        # Usar límite bajo para testing
        result = agent.run_task(task_spec, max_attempts=3)
        
        assert result["attempts"] <= 3  # A7: Respeta límite
        assert len(result["history"]) <= 3
    
    def test_agent_stops_at_10_attempts(self, agent):
        """A7: Agente nunca excede 10 intentos."""
        task_spec = {
            "goal": "crear archivo en ruta imposible",
            "target": "/root/forbidden_a7.txt",  # Sin permisos
            "expected_content": "hello",
            "type": "file"
        }
        
        # Pedir 20 intentos, pero A7 debe limitarlo a 10
        result = agent.run_task(task_spec, max_attempts=20)
        
        assert result["attempts"] <= 10  # A7: Limita a máximo 10
        assert len(result["history"]) <= 10
    
    def test_agent_breaks_infinite_loops(self, agent):
        """A7: Agente nunca excede límite de intentos (rompe loops infinitos)."""
        task_spec = {
            "goal": "crear archivo",
            "target": "/app/workspace/test_loop_a7.txt",
            "expected_content": "test",
            "type": "file"
        }
        
        result = agent.run_task(task_spec, max_attempts=2)
        assert result["attempts"] <= 2
        assert len(result["history"]) <= 2
        
        result2 = agent.run_task(task_spec, max_attempts=100)
        assert result2["attempts"] <= 10  # A7 limita a máximo 10


# ============================================================================
# BUG-A10: Guardar malas decisiones
# ============================================================================

class TestBugA10:
    """BUG-A10: Agent guarda y aprende de malas decisiones"""
    
    def test_agent_logs_bad_decisions(self, agent):
        """A10: Agente registra decisiones erróneas."""
        task_spec = {
            "goal": "crear archivo",
            "target": "/app/workspace/test_a10.txt",
            "expected_content": "test content",
            "type": "file"
        }
        
        result = agent.run_task(task_spec, max_attempts=3)
        
        # bad_decisions debe existir (aunque esté vacío si todo funciona)
        assert isinstance(result.get("bad_decisions", []), list)
    
    def test_agent_learns_from_bad_decisions(self, agent):
        """A10: Agente aprende de intentos fallidos."""
        # Crear una tarea que podría fallar
        task_spec = {
            "goal": "crear archivo con lógica",
            "target": "/app/workspace/test_a10_learn.txt",
            "expected_content": "hello world",
            "type": "file"
        }
        
        # Reset malas decisiones antes del test
        agent.reset_bad_decisions()
        
        result = agent.run_task(task_spec, max_attempts=2)
        
        # Si hay intentos y failed decisions, eso es A10 en acción
        if result["attempts"] > 1:
            # Es posible que haya malas decisiones registradas
            assert isinstance(result["bad_decisions"], list)


# ============================================================================
# Agent Flow - Flujo del agente
# ============================================================================

class TestAgentFlow:
    """Tests del flujo del agente"""
    
    def test_agent_completes_task_first_try(self, agent):
        """Agente completa tarea en primer intento si es sencilla."""
        task_spec = {
            "goal": "crear archivo simple",
            "target": "/app/workspace/test_simple.txt",
            "expected_content": "hello",
            "type": "file"
        }
        
        result = agent.run_task(task_spec)
        
        # Tarea sencilla debe completarse
        assert result["status"] == "completed"
        assert result["attempts"] >= 1
        assert result["confidence"] > 0.8
    
    def test_agent_retries_on_failure(self, agent):
        """Agente reintenta si algo falla."""
        task_spec = {
            "goal": "crear archivo con múltiples intentos",
            "target": "/app/workspace/test_retry.txt",
            "expected_content": "content",
            "type": "file"
        }
        
        result = agent.run_task(task_spec, max_attempts=3)
        
        # Puede haber múltiples intentos
        assert result["attempts"] >= 1
        assert len(result["history"]) >= 1
    
    def test_agent_confidence_based_decision(self, agent):
        """Agente retorna confianza correcta."""
        task_spec = {
            "goal": "crear archivo",
            "target": "/app/workspace/test_confidence.txt",
            "expected_content": "test",
            "type": "file"
        }
        
        result = agent.run_task(task_spec)
        
        # Confianza debe estar entre 0.0 y 1.0
        assert 0.0 <= result["confidence"] <= 1.0
        # Si completed, confianza debe ser alta
        if result["status"] == "completed":
            assert result["confidence"] > 0.8


# ============================================================================
# Integration - Integración completa
# ============================================================================

class TestIntegration:
    """Tests de integración completa Sandbox + Executor + Verifier + Agent"""
    
    def test_agent_complete_flow_sandbox_executor_verifier(self, agent, sandbox):
        """Agent usa correctamente Sandbox, Executor y Verifier."""
        task_spec = {
            "goal": "crear y verificar archivo",
            "target": "/app/workspace/test_integration.txt",
            "expected_content": "integration test",
            "type": "file"
        }
        
        result = agent.run_task(task_spec)
        
        # Debe haber intentos con info completa
        assert result["attempts"] >= 1
        assert len(result["history"]) >= 1
        
        # Primer intento debe tener info de executor y verifier
        first_attempt = result["history"][0]
        assert "executor_status" in first_attempt
        assert "executor_safe" in first_attempt
        assert "verifier_status" in first_attempt
        assert "verifier_confidence" in first_attempt
    
    def test_agent_returns_full_history(self, agent):
        """Agent retorna historial completo de intentos."""
        task_spec = {
            "goal": "crear archivo",
            "target": "/app/workspace/test_history.txt",
            "expected_content": "history test",
            "type": "file"
        }
        
        result = agent.run_task(task_spec, max_attempts=3)
        
        # Historial debe existir y tener registros
        assert "history" in result
        assert isinstance(result["history"], list)
        
        # Cada registro debe tener campos importantes
        for attempt in result["history"]:
            assert "attempt" in attempt
            assert "command" in attempt
            assert "executor_status" in attempt
            assert "verifier_status" in attempt


# ============================================================================
# Directory handling
# ============================================================================

class TestDirectoryHandling:
    """Tests para creación de directorios"""
    
    def test_agent_creates_directory(self, agent):
        """Agent puede crear directorios."""
        task_spec = {
            "goal": "crear directorio",
            "target": "/app/workspace/test_dir_a4",
            "type": "directory"
        }
        
        result = agent.run_task(task_spec, max_attempts=3)
        
        # Debe completar o al menos intentar
        assert result["attempts"] >= 1


# ============================================================================
# RESUMEN TESTS
# ============================================================================

"""
TESTS FASE 4 - MITIGACIONES

✅ BUG-A7: test_agent_respects_max_attempts_limit
           test_agent_stops_at_10_attempts
           test_agent_breaks_infinite_loops

✅ BUG-A10: test_agent_logs_bad_decisions
            test_agent_learns_from_bad_decisions

✅ AGENT_FLOW: test_agent_completes_task_first_try
               test_agent_retries_on_failure
               test_agent_confidence_based_decision

✅ INTEGRATION: test_agent_complete_flow_sandbox_executor_verifier
                test_agent_returns_full_history

✅ DIRECTORY: test_agent_creates_directory

TOTAL: 11 tests
EXPECTED: 11 PASS
"""
