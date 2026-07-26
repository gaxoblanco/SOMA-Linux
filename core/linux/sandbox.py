"""
Sandbox: Contenedor descartable para ejecutar comandos aislados.

DUAL MODE:
  - mode='local': Ejecuta en máquina local (desarrollo rápido, sin Docker)
  - mode='docker': Ejecuta en contenedor Docker (producción/aislamiento)

Mitigaciones implementadas:
  - BUG-A2: Validar permisos de escritura en start()
  - BUG-A3: Health check del Docker daemon (si modo=docker)
  - BUG-A6: Timeout por operación
  - BUG-A9: Reset limpia solo /workspace (no global /tmp)

Referencia: 01_PRE_IMPLEMENTACION_EXHAUSTIVA.md §3, Sandbox
"""

import os
import subprocess
import shutil
import logging
import time
from typing import Optional, Dict, Literal
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)


class Sandbox:
    """
    Abstracción de un sandbox Linux con DUAL MODE.
    
    - mode='local': Ejecuta en directorio local ~/soma-workspace (desarrollo)
    - mode='docker': Ejecuta en contenedor Docker (producción/aislamiento)
    
    Garantías (ambos modos):
      - Reset limpio entre intentos (filesystem descartable)
      - Observables accesibles (pwd, ls, env) para el agente
    
    BUG MITIGATIONS:
      A2: Permisos de escritura validados en start()
      A3: Docker daemon health check (modo docker)
      A6: Timeout por operación respetado
      A9: Reset limpia SOLO /workspace, no global
    """
    
    def __init__(
        self,
        mode: Literal["local", "docker"] = "local",
        image: str = "ubuntu:24.04",
        name: Optional[str] = None,
        workdir: str = "/workspace"
    ):
        """
        Inicializa sandbox (no arranca aún).
        
        Args:
            mode: 'local' para desarrollo (sin Docker), 'docker' para producción
            image: imagen Docker a usar (solo si mode='docker')
            name: nombre del container/directorio (auto-generado si None)
            workdir: ruta dentro del sandbox (ignorado en favor de rutas automáticas)
        
        Atributos:
            self.mode: str ('local' o 'docker')
            self.image: str (imagen Docker)
            self.workdir: str (~/soma-workspace en local, /app/workspace en docker)
            self.name: str (nombre único auto-generado)
            self.container: docker.Container | None (None hasta start())
            self.local_path: Path | None (para modo local)
            self.logger: logging.Logger
        """
        self.mode = mode
        self.image = image
        # IMPORTANTE: 
        # - mode="docker": usa /app/workspace
        # - mode="local": usa ~/soma-workspace
        if mode == "docker":
            self.workdir = "/app/workspace"
        else:
            self.workdir = os.path.expanduser("~/soma-workspace")
        
        # Auto-genera nombre único
        if name is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            name = f"soma_{self.mode}_{timestamp}"
        self.name = name
        
        self.container = None  # Para Docker
        self.local_path = None  # Para local
        self.logger = logger
        
        self.logger.info(f"Sandbox initialized: mode={self.mode}, name={self.name}, workdir={self.workdir}")
    
    def start(self):
        """
        Crea y arranca el sandbox (local o Docker).
        
        BUG-A2: Valida permisos de escritura
        BUG-A3: Health check del daemon (modo docker)
        """
        if self.mode == "local":
            self._start_local()
        else:
            self._start_docker()
    
    def _start_local(self):
        """Arranca sandbox LOCAL en ~/soma-workspace/[name]."""
        try:
            # Crear directorio
            self.local_path = Path(self.workdir) / self.name
            self.local_path.mkdir(parents=True, exist_ok=True)
            
            # Validar permisos (BUG-A2)
            test_file = self.local_path / ".write_test"
            try:
                test_file.touch()
                test_file.unlink()
            except PermissionError:
                raise RuntimeError(f"❌ No write permission to {self.local_path}")
            
            self.logger.info(f"✅ Local sandbox started: {self.local_path}")
        
        except Exception as e:
            self.logger.error(f"❌ Failed to start local sandbox: {e}")
            raise
    
    def _start_docker(self):
        """Arranca sandbox DOCKER (BUG-A3 health check)."""
        try:
            import docker
            
            # Health check: Docker daemon disponible (BUG-A3)
            client = docker.from_env()
            try:
                client.ping()
            except Exception:
                raise RuntimeError(
                    "❌ Docker daemon not available. "
                    "Try: docker ps, docker info, or systemctl start docker"
                )
            
            # Crear container
            self.container = client.containers.run(
                self.image,
                command="sleep 3600",
                name=self.name,
                detach=True,
                remove=False,
                volumes={str(Path.home() / "soma-workspace"): {"bind": "/workspace", "mode": "rw"}},
            )
            
            # Validar permisos (BUG-A2)
            result = self.container.exec_run("touch /workspace/.write_test")
            if result.exit_code != 0:
                self.container.stop()
                self.container.remove()
                raise RuntimeError(f"❌ Cannot write to {self.workdir}")
            
            self.container.exec_run("rm /workspace/.write_test")
            self.logger.info(f"✅ Docker sandbox started: {self.name}")
        
        except Exception as e:
            self.logger.error(f"❌ Failed to start Docker sandbox: {e}")
            raise
    
    def observe(self) -> Dict:
        """
        Captura estado actual del sandbox sin modificarlo.
        
        Returns (dict):
            {
                "timestamp": datetime ISO 8601,
                "pwd": salida de pwd,
                "ls": salida de ls -lA,
                "mode": 'local' o 'docker'
            }
        
        Raises:
            RuntimeError: si sandbox no está disponible
        """
        if self.mode == "local":
            return self._observe_local()
        else:
            return self._observe_docker()
    
    def _observe_local(self) -> Dict:
        """Observar sandbox LOCAL."""
        try:
            pwd = str(self.local_path)
            
            # ls
            ls_output = subprocess.run(
                ["ls", "-lA", str(self.local_path)],
                capture_output=True, text=True, timeout=5
            ).stdout
            
            return {
                "timestamp": datetime.now().isoformat(),
                "pwd": pwd,
                "ls": ls_output,
                "mode": "local"
            }
        except Exception as e:
            self.logger.error(f"❌ observe() failed: {e}")
            return {"error": str(e), "mode": "local"}
    
    def _observe_docker(self) -> Dict:
        """Observar sandbox DOCKER."""
        try:
            pwd_result = self.container.exec_run("pwd")
            pwd = pwd_result.output.decode().strip()
            
            ls_result = self.container.exec_run("ls -lA /workspace")
            ls = ls_result.output.decode()
            
            return {
                "timestamp": datetime.now().isoformat(),
                "pwd": pwd,
                "ls": ls,
                "mode": "docker"
            }
        except Exception as e:
            self.logger.error(f"❌ observe() failed: {e}")
            return {"error": str(e), "mode": "docker"}
    
    def execute(self, command: str, timeout: int = 30) -> Dict:
        """
        Ejecuta UN comando dentro del sandbox y retorna resultado.
        
        Precondición: start() debe haber sido llamado
        
        Args:
            command: string con comando bash a ejecutar
            timeout: segundos máximo que puede tardar (BUG-A6)
        
        Returns (dict):
            {
                "command_executed": str,
                "exit_code": int (0-255),
                "stdout": str,
                "stderr": str,
                "duration_seconds": float,
                "timestamp": datetime ISO,
                "mode": 'local' o 'docker'
            }
        
        Raises:
            RuntimeError: si sandbox no está disponible
            TimeoutError: si tarda más de timeout segundos (BUG-A6)
        """
        if self.mode == "local":
            return self._execute_local(command, timeout)
        else:
            return self._execute_docker(command, timeout)
    
    def _execute_local(self, command: str, timeout: int = 30) -> Dict:
        """Ejecutar comando LOCAL (BUG-A6 timeout)."""
        try:
            start_time = time.time()
            
            result = subprocess.run(
                ["bash", "-c", command],
                cwd=str(self.local_path),
                capture_output=True,
                text=True,
                timeout=timeout
            )
            
            duration = time.time() - start_time
            
            return {
                "command_executed": command,
                "exit_code": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "duration_seconds": duration,
                "timestamp": datetime.now().isoformat(),
                "mode": "local"
            }
        
        except subprocess.TimeoutExpired:
            self.logger.warning(f"⏱️  Command timed out after {timeout}s: {command}")
            raise
        except Exception as e:
            self.logger.error(f"❌ execute() failed: {e}")
            raise
    
    def _execute_docker(self, command: str, timeout: int = 30) -> Dict:
        """Ejecutar comando DOCKER (BUG-A6 timeout)."""
        try:
            start_time = time.time()
            
            result = self.container.exec_run(
                ["bash", "-c", command],
                stdout=True,
                stderr=True,
                timeout=timeout
            )
            
            duration = time.time() - start_time
            
            return {
                "command_executed": command,
                "exit_code": result.exit_code,
                "stdout": result.output.decode('utf-8', errors='replace') if result.output else "",
                "stderr": "",
                "duration_seconds": duration,
                "timestamp": datetime.now().isoformat(),
                "mode": "docker"
            }
        
        except Exception as e:
            self.logger.error(f"❌ execute() failed: {e}")
            raise
    
    def reset(self):
        """
        Limpia filesystem del sandbox, vuelve a estado inicial.
        
        BUG-A9: Solo limpia /workspace, NUNCA limpia /tmp ni otros directorios
        
        Raises:
            RuntimeError: si sandbox no está disponible
        """
        if self.mode == "local":
            self._reset_local()
        else:
            self._reset_docker()
    
    def _reset_local(self):
        """Reset LOCAL: rm -rf ~/soma-workspace/[name]/* (BUG-A9)."""
        try:
            if self.local_path.exists():
                # Limpiar contenido, no el directorio
                for item in self.local_path.iterdir():
                    if item.is_dir():
                        shutil.rmtree(item)
                    else:
                        item.unlink()
            self.logger.info(f"✅ Local sandbox reset: {self.local_path}")
        except Exception as e:
            self.logger.error(f"❌ Reset failed: {e}")
            raise
    
    def _reset_docker(self):
        """Reset DOCKER: rm -rf /workspace/* (BUG-A9)."""
        try:
            self.container.exec_run("rm -rf /workspace/*")
            self.container.exec_run("mkdir -p /workspace")
            self.logger.info(f"✅ Docker sandbox reset: {self.name}")
        except Exception as e:
            self.logger.error(f"❌ Reset failed: {e}")
            raise
    
    def teardown(self):
        """
        Detiene y elimina el sandbox. Limpieza final (idempotente).
        
        Raises:
            RuntimeError: si algo falla (pero intenta best-effort cleanup)
        """
        if self.mode == "local":
            self._teardown_local()
        else:
            self._teardown_docker()
    
    def _teardown_local(self):
        """Teardown LOCAL: elimina ~/soma-workspace/[name]."""
        try:
            if self.local_path and self.local_path.exists():
                shutil.rmtree(self.local_path)
            self.logger.info(f"✅ Local sandbox destroyed: {self.local_path}")
        except Exception as e:
            self.logger.warning(f"⚠️  Teardown error: {e}")
    
    def _teardown_docker(self):
        """Teardown DOCKER: docker stop + rm."""
        try:
            if self.container:
                self.container.stop(timeout=10)
                self.container.remove()
                self.logger.info(f"✅ Docker sandbox destroyed: {self.name}")
        except Exception as e:
            self.logger.warning(f"⚠️  Teardown error: {e}")
    
    def __enter__(self):
        """Context manager: arranca sandbox."""
        self.start()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager: limpia sandbox."""
        self.teardown()
        return False
