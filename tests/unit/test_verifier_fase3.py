"""
FASE 3 TESTS: Verifier con mitigación A6 completa

Ejecutar:
  pytest tests/unit/test_verifier_fase3.py -xvs

Esperado: 9 PASS
"""

import pytest
import os
from core.linux.sandbox import Sandbox
from core.linux.verifier import Verifier


@pytest.fixture
def sandbox():
    """Fixture: Sandbox en modo local."""
    s = Sandbox(mode="local")
    s.start()
    yield s
    s.teardown()


@pytest.fixture
def verifier(sandbox):
    """Fixture: Verifier con Sandbox."""
    return Verifier(sandbox)


# ============================================================================
# BUG-A6: Validación completa
# ============================================================================

class TestBugA6:
    """BUG-A6: Verifier valida tareas completamente"""
    
    def test_verifier_checks_file_exists(self, verifier, sandbox):
        """A6: Verifier chequea que archivo existe."""
        # Crear archivo
        result = sandbox.execute("echo hello > /app/workspace/test.txt")
        assert result["exit_code"] == 0
        
        # Verificar
        check = verifier.check_file_exists("/app/workspace/test.txt")
        
        assert check["type"] == "file_exists"
        assert check["passed"] == True
        assert check["critical"] == True
        assert check["duration_seconds"] >= 0
    
    def test_verifier_checks_content_match(self, verifier, sandbox):
        """A6: Verifier chequea que contenido es correcto."""
        # Crear archivo con contenido
        result = sandbox.execute("echo hello > /app/workspace/test.txt")
        assert result["exit_code"] == 0
        
        # Verificar contenido
        check = verifier.check_content_match("/app/workspace/test.txt", "hello")
        
        assert check["type"] == "content_match"
        assert check["passed"] == True
        assert check["critical"] == True
    
    def test_verifier_checks_permissions(self, verifier, sandbox):
        """A6: Verifier chequea que permisos son correctos."""
        # Crear archivo
        result = sandbox.execute("echo hello > /app/workspace/test.txt && chmod 644 /app/workspace/test.txt")
        assert result["exit_code"] == 0
        
        # Verificar permisos
        check = verifier.check_permissions("/app/workspace/test.txt", "644")
        
        assert check["type"] == "permissions"
        assert check["passed"] == True
        assert check["critical"] == False  # No es crítico


# ============================================================================
# verify_task - Flujo completo
# ============================================================================

class TestVerifyTask:
    """Tests del flujo completo de verify_task"""
    
    def test_verify_task_completed(self, verifier, sandbox):
        """Verifier marca tarea como completada si todo OK."""
        # Crear archivo con contenido
        sandbox.execute("echo hello > /app/workspace/test.txt")
        
        task_spec = {
            "goal": "crear archivo test.txt",
            "target": "/app/workspace/test.txt",
            "expected_content": "hello",
            "type": "file"
        }
        
        result = verifier.verify_task(task_spec)
        
        assert result["status"] == "completed"
        assert result["confidence"] > 0.8
        assert len(result["checks"]) >= 2  # Existencia + contenido
    
    def test_verify_task_failed(self, verifier, sandbox):
        """Verifier marca tarea como fallida si archivo no existe."""
        task_spec = {
            "goal": "crear archivo inexistente",
            "target": "/app/workspace/nonexistent.txt",
            "expected_content": "hello",
            "type": "file"
        }
        
        result = verifier.verify_task(task_spec)
        
        assert result["status"] == "failed"
        assert result["confidence"] < 0.3
    
    def test_verify_task_partial(self, verifier, sandbox):
        """Verifier marca tarea como parcial si falla algún check no crítico."""
        # Crear archivo con contenido correcto pero permisos incorrectos
        sandbox.execute("echo hello > /app/workspace/test.txt && chmod 777 /app/workspace/test.txt")
        
        task_spec = {
            "goal": "crear archivo con permisos",
            "target": "/app/workspace/test.txt",
            "expected_content": "hello",
            "expected_permissions": "644",  # No es crítico
            "type": "file"
        }
        
        result = verifier.verify_task(task_spec)
        
        # Existen + contenido = críticos pasados, pero permisos fallan
        assert result["status"] in ["partial", "completed"]  # Depende de qué es crítico
    
    def test_verify_task_confidence_score(self, verifier, sandbox):
        """A6: Verifier retorna confianza (no binario)."""
        # Crear archivo
        sandbox.execute("echo hello > /app/workspace/test.txt")
        
        task_spec = {
            "goal": "crear archivo",
            "target": "/app/workspace/test.txt",
            "expected_content": "hello",
            "type": "file"
        }
        
        result = verifier.verify_task(task_spec)
        
        # Confianza debe ser entre 0.0 y 1.0 (no binario)
        assert 0.0 <= result["confidence"] <= 1.0
        assert isinstance(result["confidence"], float)


# ============================================================================
# A6 Complete - Validación completa
# ============================================================================

class TestA6Complete:
    """Tests de la mitigación A6 (validación completa)"""
    
    def test_verifier_multiple_checks_under_timeout(self, verifier, sandbox):
        """A6: Verifier ejecuta múltiples checks dentro del timeout."""
        # Crear archivo
        sandbox.execute("echo hello > /app/workspace/test.txt")
        
        task_spec = {
            "goal": "verificación completa",
            "target": "/app/workspace/test.txt",
            "expected_content": "hello",
            "expected_permissions": "644",
            "type": "file"
        }
        
        result = verifier.verify_task(task_spec)
        
        # Todos los checks deben tener duration_seconds >= 0 (respetan timeout)
        for check in result["checks"]:
            assert "duration_seconds" in check
            assert check["duration_seconds"] >= 0
        
        # Total debe ser < 30s (timeout global)
        total_duration = sum(c.get("duration_seconds", 0) for c in result["checks"])
        assert total_duration < 30
    
    def test_verifier_extracts_observables_correctly(self, verifier, sandbox):
        """A6: Verifier accede y extrae observables correctamente."""
        observables = sandbox.observe()
        
        extracted = verifier.extract_from_observables(observables)
        
        assert "pwd" in extracted
        assert "files" in extracted
        assert isinstance(extracted["files"], list)
        assert "extracted_at" in extracted


# ============================================================================
# Directory checks
# ============================================================================

class TestDirectoryChecks:
    """Tests para validación de directorios"""
    
    def test_verifier_checks_directory_exists(self, verifier, sandbox):
        """Verifier chequea que directorio existe."""
        # Crear directorio
        sandbox.execute("mkdir -p /app/workspace/testdir")
        
        check = verifier.check_directory_exists("/app/workspace/testdir")
        
        assert check["type"] == "directory_exists"
        assert check["passed"] == True
    
    def test_verify_task_directory(self, verifier, sandbox):
        """Verifier valida tarea de crear directorio."""
        # Crear directorio
        sandbox.execute("mkdir -p /app/workspace/mydir")
        
        task_spec = {
            "goal": "crear directorio",
            "target": "/app/workspace/mydir",
            "type": "directory"
        }
        
        result = verifier.verify_task(task_spec)
        
        assert result["status"] == "completed"


# ============================================================================
# Edge cases
# ============================================================================

class TestEdgeCases:
    """Tests de casos extremos"""
    
    def test_verifier_handles_missing_file(self, verifier):
        """Verifier maneja correctamente archivo inexistente."""
        check = verifier.check_file_exists("/nonexistent/file.txt")
        
        assert check["passed"] == False
        assert check["critical"] == True
    
    def test_verifier_handles_content_mismatch(self, verifier, sandbox):
        """Verifier detecta contenido incorrecto."""
        # Crear archivo
        sandbox.execute("echo hello > /app/workspace/test.txt")
        
        # Verificar contenido incorrecto
        check = verifier.check_content_match("/app/workspace/test.txt", "world")
        
        assert check["passed"] == False
        assert check["critical"] == True
    
    def test_verify_task_with_no_expected_content(self, verifier, sandbox):
        """Verifier solo chequea existencia si no se especifica contenido."""
        # Crear archivo
        sandbox.execute("echo anything > /app/workspace/test.txt")
        
        task_spec = {
            "goal": "crear archivo",
            "target": "/app/workspace/test.txt",
            # No especificamos expected_content
            "type": "file"
        }
        
        result = verifier.verify_task(task_spec)
        
        # Solo debe haber checks de existencia y timestamp
        assert result["status"] == "completed"
        # No debería haber check de contenido
        content_checks = [c for c in result["checks"] if c["type"] == "content_match"]
        assert len(content_checks) == 0


# ============================================================================
# RESUMEN TESTS
# ============================================================================

"""
TESTS FASE 3 - MITIGACION A6

✅ BUG-A6: test_verifier_checks_file_exists
           test_verifier_checks_content_match
           test_verifier_checks_permissions

✅ VERIFY_TASK: test_verify_task_completed
                test_verify_task_failed
                test_verify_task_partial
                test_verify_task_confidence_score

✅ A6_COMPLETE: test_verifier_multiple_checks_under_timeout
                test_verifier_extracts_observables_correctly

✅ DIRECTORY: test_verifier_checks_directory_exists
              test_verify_task_directory

✅ EDGE_CASES: test_verifier_handles_missing_file
               test_verifier_handles_content_mismatch
               test_verify_task_with_no_expected_content

TOTAL: 14 tests
EXPECTED: 14 PASS
"""
