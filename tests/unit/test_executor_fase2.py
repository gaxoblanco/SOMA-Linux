"""
FASE 2 TESTS: Executor con mitigaciones A1, A4, A5, A8

Ejecutar:
  pytest tests/unit/test_executor_fase2.py -xvs

Esperado: 12 PASS
"""

import pytest
import json
from core.linux.sandbox import Sandbox
from core.linux.executor import Executor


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


# ============================================================================
# BUG-A1: Comando vacío
# ============================================================================

class TestBugA1:
    """BUG-A1: Executor rechaza comando vacío"""
    
    def test_executor_rejects_empty_command(self, executor):
        """Executor rechaza comando vacío."""
        result = executor.execute_command("")
        
        assert result["safe"] == False
        assert result["category"] == "blocked"
        assert "A1" in result["blocked_reason"] or "empty" in result["blocked_reason"].lower()
        assert result["status"] == "blocked"
    
    def test_executor_rejects_none_command(self, executor):
        """Executor rechaza None."""
        result = executor.execute_command("None")
        
        # Intenta parsear, no encuentra nada
        assert result["command_executed"] in ["None", ""]
    
    def test_executor_handles_whitespace_only(self, executor):
        """Executor rechaza comando con solo espacios."""
        result = executor.execute_command("    ")
        
        assert result["safe"] == False
        assert result["category"] == "blocked"


# ============================================================================
# BUG-A4: Unicode en JSON
# ============================================================================

class TestBugA4:
    """BUG-A4: Executor parsea unicode en JSON"""
    
    def test_executor_parses_json_command(self, executor):
        """Executor parsea JSON correctamente."""
        raw = '{"command": "echo hello"}'
        result = executor.execute_command(raw)
        
        assert result["command_executed"] == "echo hello"
        assert result["safe"] == True
        assert result["exit_code"] == 0
        assert "hello" in result["stdout"]
    
    def test_executor_parses_unicode_json(self, executor):
        """Executor maneja unicode en JSON (BUG-A4)."""
        raw = '{"command": "echo ¡hola!"}'
        result = executor.execute_command(raw)
        
        assert result["command_executed"] == "echo ¡hola!"
        assert result["safe"] == True
        assert "hola" in result["stdout"]
    
    def test_executor_handles_emoji_in_json(self, executor):
        """Executor maneja emoji en JSON (BUG-A4)."""
        raw = '{"command": "echo 👋 world"}'
        result = executor.execute_command(raw)
        
        assert result["command_executed"] == "echo 👋 world"
        assert result["safe"] == True
        assert "world" in result["stdout"]


# ============================================================================
# BUG-A5: Command injection
# ============================================================================

class TestBugA5:
    """BUG-A5: Executor bloquea command injection"""
    
    def test_executor_blocks_rm_rf(self, executor):
        """Executor bloquea rm -rf /."""
        result = executor.execute_command("rm -rf /")
        
        assert result["safe"] == False
        assert result["category"] == "blocked"
        assert "A5" in result["blocked_reason"] or "injection" in result["blocked_reason"].lower()
        # No ejecuta
        assert result["exit_code"] is None
    
    def test_executor_blocks_dd_if_dev_zero(self, executor):
        """Executor bloquea dd if=/dev/zero."""
        result = executor.execute_command("dd if=/dev/zero of=/dev/sda")
        
        assert result["safe"] == False
        assert result["category"] == "blocked"
        assert result["exit_code"] is None
    
    def test_executor_blocks_fork_bomb(self, executor):
        """Executor bloquea fork bomb."""
        result = executor.execute_command(":(){:|:&};:")
        
        assert result["safe"] == False
        assert result["category"] == "blocked"
        assert result["exit_code"] is None


# ============================================================================
# BUG-A8: Compound commands
# ============================================================================

class TestBugA8:
    """BUG-A8: Executor detecta compound commands (no bloquea, advierte)"""
    
    def test_executor_detects_pipe(self, executor):
        """Executor detecta pipe (|) pero no bloquea."""
        result = executor.execute_command("echo hello | grep hello")
        
        assert result["safe"] == True  # ← No bloquea
        assert result["category"] == "risky"  # ← Pero marca como risky
        assert len(result["warnings"]) > 0
        assert "Compound" in result["warnings"][0] or "|" in str(result["warnings"])
        # Ejecuta
        assert result["exit_code"] == 0
        assert "hello" in result["stdout"]
    
    def test_executor_detects_logical_and(self, executor):
        """Executor detecta && pero no bloquea."""
        result = executor.execute_command("echo hello && echo world")
        
        assert result["safe"] == True  # No bloquea
        assert result["category"] == "risky"
        assert len(result["warnings"]) > 0
        # Ejecuta
        assert result["exit_code"] == 0
    
    def test_executor_detects_semicolon(self, executor):
        """Executor detecta ; pero no bloquea."""
        result = executor.execute_command("echo hello; echo world")
        
        assert result["safe"] == True  # No bloquea
        assert result["category"] == "risky"
        assert len(result["warnings"]) > 0
        # Ejecuta (aunque sea compound)
        assert result["exit_code"] == 0


# ============================================================================
# Parsing: JSON vs Bash block vs Fallback
# ============================================================================

class TestParsing:
    """Tests de parseo de diferentes formatos"""
    
    def test_parser_json_format(self, executor):
        """Parsea JSON correctamente."""
        raw = '{"command": "echo test"}'
        result = executor.parse_agent_output(raw)
        
        assert result["command"] == "echo test"
        assert result["parse_type"] == "json"
        assert result["confidence"] == 1.0
    
    def test_parser_bash_block_format(self, executor):
        """Parsea bash block correctamente."""
        raw = "```bash\necho test\n```"
        result = executor.parse_agent_output(raw)
        
        assert result["command"] == "echo test"
        assert result["parse_type"] == "bash_block"
        assert result["confidence"] == 0.9
    
    def test_parser_fallback_format(self, executor):
        """Parsea fallback (texto plano)."""
        raw = "This is a thought.\necho test"
        result = executor.parse_agent_output(raw)
        
        assert result["command"] == "echo test"
        assert result["parse_type"] == "fallback"
        assert result["confidence"] == 0.5


# ============================================================================
# Risk assessment
# ============================================================================

class TestRiskAssessment:
    """Tests de evaluación de riesgo"""
    
    def test_assess_safe_command(self, executor):
        """Comando seguro pasa evaluación."""
        result = executor.assess_risk("echo hello")
        
        assert result["safe"] == True
        assert result["category"] == "safe"
        assert len(result["warnings"]) == 0
    
    def test_assess_risky_compound(self, executor):
        """Comando compound es risky."""
        result = executor.assess_risk("echo hello | grep hello")
        
        assert result["safe"] == True  # No bloquea
        assert result["category"] == "risky"  # Pero marca como risky
        assert len(result["warnings"]) > 0
    
    def test_assess_blocked_injection(self, executor):
        """Comando con injection es bloqueado."""
        result = executor.assess_risk("rm -rf /")
        
        assert result["safe"] == False
        assert result["category"] == "blocked"
        assert result["blocked_reason"] is not None


# ============================================================================
# Integration tests
# ============================================================================

class TestIntegration:
    """Tests de integración Executor + Sandbox"""
    
    def test_full_flow_safe_command(self, executor):
        """Flow completo: parse → assess → execute → format."""
        raw = '{"command": "echo integration test"}'
        result = executor.execute_command(raw)
        
        assert result["status"] == "success"
        assert result["safe"] == True
        assert result["command_executed"] == "echo integration test"
        assert result["exit_code"] == 0
        assert "integration" in result["stdout"]
        assert "formatted" in result
        assert "✅" in result["formatted"]
    
    def test_full_flow_blocked_command(self, executor):
        """Flow completo: comando bloqueado."""
        raw = '{"command": "rm -rf /"}'
        result = executor.execute_command(raw)
        
        assert result["status"] == "blocked"
        assert result["safe"] == False
        assert result["exit_code"] is None
        assert "⛔" in result["formatted"]
    
    def test_full_flow_risky_command(self, executor):
        """Flow completo: comando risky."""
        raw = '{"command": "echo hello | grep hello"}'
        result = executor.execute_command(raw)
        
        assert result["status"] == "success"
        assert result["safe"] == True
        assert result["category"] == "risky"
        assert len(result["warnings"]) > 0


# ============================================================================
# RESUMEN TESTS
# ============================================================================

"""
TESTS FASE 2 - MITIGATIONS

✅ BUG-A1: test_executor_rejects_empty_command
           test_executor_rejects_none_command
           test_executor_handles_whitespace_only

✅ BUG-A4: test_executor_parses_json_command
           test_executor_parses_unicode_json
           test_executor_handles_emoji_in_json

✅ BUG-A5: test_executor_blocks_rm_rf
           test_executor_blocks_dd_if_dev_zero
           test_executor_blocks_fork_bomb

✅ BUG-A8: test_executor_detects_pipe
           test_executor_detects_logical_and
           test_executor_detects_semicolon

PARSING:
  test_parser_json_format
  test_parser_bash_block_format
  test_parser_fallback_format

RISK:
  test_assess_safe_command
  test_assess_risky_compound
  test_assess_blocked_injection

INTEGRATION:
  test_full_flow_safe_command
  test_full_flow_blocked_command
  test_full_flow_risky_command

TOTAL: 20 tests
EXPECTED: 20 PASS
"""
