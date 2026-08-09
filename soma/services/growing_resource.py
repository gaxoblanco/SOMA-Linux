"""
soma/services/growing_resource.py — Base compartida para "recursos que
crecen hacia un límite y alguien tiene que intervenir a tiempo".

Ver DESIGN.md, "Escenario 1 — Recurso que crece hacia un límite", para
el porqué de cada decisión de diseño (por qué no un archivo `release`,
por qué una sola fuente de aleatoriedad, por qué el objetivo se mide
una sola vez al lanzar).

Las subclases (RamHog, DiscoHog) SOLO definen:
  - disponible(): cuánto hay libre en este momento
  - crecer(paso): cómo dar un paso de crecimiento
  - medir_actual(): cuánto está usando esta instancia ahora mismo

Todo lo demás (cálculo de objetivo, loop de crecimiento, log de
incidentes, manejo de señales) vive acá, una sola vez.
"""

import os
import time
import random
import signal
import logging
import threading
import subprocess
import sys
from datetime import datetime
from typing import Optional

from soma.services import config, incidents, procesos

logger = logging.getLogger(__name__)


class RecursoCreciente:
    """
    Clase base — no se instancia directamente, cada subclase define
    TECHO_DURO_MB, PIDFILE, MODULO, y los tres métodos abstractos.
    """

    # Cada subclase pisa esto con su propio techo (ver config.py)
    TECHO_DURO_MB: float = 300.0

    # Dónde esta subclase guarda su PID, y qué módulo lanzar para
    # crear una instancia nueva — el supervisor usa esto sin conocer
    # nada específico de RamHog/DiscoHog.
    PIDFILE: str = ""
    MODULO: str = ""

    # Nombre legible para el log de incidentes — default: nombre de la
    # clase (RamHog, DiscoHog), pero una subclase podría pisarlo.
    @property
    def tipo(self) -> str:
        return self.__class__.__name__

    # ==================== INTERFAZ PARA EL SUPERVISOR ====================

    @classmethod
    def instancia_viva(cls) -> bool:
        """True si ya hay un proceso de esta subclase corriendo."""
        return procesos.pid_vivo(procesos.leer_pid(cls.PIDFILE))

    @classmethod
    def lanzar(cls) -> None:
        """
        Lanza una instancia nueva como proceso aparte (no en este
        mismo proceso — cada RamHog/DiscoHog vive en su propio PID,
        para que matarlo con kill/pkill sea posible de verdad).

        cwd fijado EXPLÍCITAMENTE (no heredado) — bug real encontrado:
        cuando esto lo llama el propio supervisor (proceso aparte, no
        el shell del usuario), depender de heredar el cwd correcto es
        frágil. Y el stderr del subproceso se redirige a un log en vez
        de silenciarlo (DEVNULL) — un fallo de arranque silencioso
        (ej. import roto) antes era invisible por completo: el pidfile
        simplemente nunca aparecía, sin ninguna pista de por qué.
        """
        raiz_repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        os.makedirs(config.SERVICES_DATA_DIR, exist_ok=True)
        log_path = os.path.join(config.SERVICES_DATA_DIR, f"{cls.__name__.lower()}_lanzamiento.log")

        logger.info(f"🚀 Lanzando nueva instancia de {cls.__name__} ({cls.MODULO}) — cwd={raiz_repo}")
        with open(log_path, "a") as log_f:
            subprocess.Popen(
                [sys.executable, "-m", cls.MODULO],
                cwd=raiz_repo,
                stdout=log_f,
                stderr=log_f,
            )

    def __init__(self):
        disponible_al_lanzar = self.disponible()
        # Objetivo responsivo al entorno (mitad de lo disponible),
        # acotado por un techo duro — ver DESIGN.md, "Objetivo
        # responsivo al entorno, con techo duro".
        self.limite_mb = min(disponible_al_lanzar / 2, self.TECHO_DURO_MB)

        # Única fuente de aleatoriedad del sistema — ver DESIGN.md.
        self.velocidad_mb_s = random.uniform(
            config.VELOCIDAD_MIN_MB_S, config.VELOCIDAD_MAX_MB_S
        )

        self.inicio = time.time()
        self._detenido = threading.Event()
        self._resuelto_a_tiempo: Optional[bool] = None  # se fija al terminar

        logger.info(
            f"🚀 {self.tipo} iniciado — límite={self.limite_mb:.1f}MB "
            f"(disponible al lanzar={disponible_al_lanzar:.1f}MB, "
            f"techo duro={self.TECHO_DURO_MB}MB), "
            f"velocidad={self.velocidad_mb_s:.2f}MB/s"
        )

    # ==================== MÉTODOS ABSTRACTOS (cada subclase los define) ====================

    def disponible(self) -> float:
        """Cuánto hay libre en este momento, en MB."""
        raise NotImplementedError

    def crecer(self, paso_mb: float) -> None:
        """Da un paso de crecimiento de paso_mb megabytes."""
        raise NotImplementedError

    def medir_actual(self) -> float:
        """Cuánto está usando ESTA instancia ahora mismo, en MB."""
        raise NotImplementedError

    # ==================== LOOP PRINCIPAL (compartido) ====================

    def correr(self) -> None:
        """
        Loop de crecimiento — dispara un paso cada PASO_INTERVALO_S,
        hasta llegar al límite (incidente NO resuelto a tiempo) o
        hasta que algo externo pida detenerse (self._detenido, seteado
        por _on_sigterm en RamHog, o por el propio DiscoHog al notar
        que alguien le vació la carpeta).
        """
        while not self._detenido.is_set():
            actual = self.medir_actual()
            if actual >= self.limite_mb:
                logger.warning(
                    f"⏰ {self.tipo} llegó al límite ({actual:.1f}MB >= "
                    f"{self.limite_mb:.1f}MB) sin intervención."
                )
                self._finalizar(resuelto_a_tiempo=False)
                return

            self.crecer(self.velocidad_mb_s * config.PASO_INTERVALO_S)
            time.sleep(config.PASO_INTERVALO_S)

        # Si salió del loop por _detenido (no por el return de arriba),
        # fue una intervención a tiempo.
        self._finalizar(resuelto_a_tiempo=True)

    def detener(self) -> None:
        """Señal interna de 'algo externo resolvió esto a tiempo'."""
        self._detenido.set()

    # ==================== LOG DE INCIDENTES ====================

    def _finalizar(self, resuelto_a_tiempo: bool) -> None:
        if self._resuelto_a_tiempo is not None:
            return  # ya se finalizó una vez, no duplicar el log
        self._resuelto_a_tiempo = resuelto_a_tiempo

        incidents.registrar({
            "tipo": self.tipo,
            "limite_mb": round(self.limite_mb, 2),
            "valor_al_terminar_mb": round(self.medir_actual(), 2),
            "resuelto_a_tiempo": resuelto_a_tiempo,
            "velocidad_mb_por_seg": round(self.velocidad_mb_s, 3),
            "duracion_s": round(time.time() - self.inicio, 1),
            "timestamp": datetime.now().isoformat(),
        })