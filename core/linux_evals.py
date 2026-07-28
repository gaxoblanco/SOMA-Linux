"""
LinuxEvals: Ejecuta benchmarks y genera reportes de evaluación.

EVALUATION LAYER:
  - Recibe lista de tareas benchmark
  - Ejecuta simulación
  - Carga baseline anterior (C1)
  - Compara métricas (C2)
  - Calcula score (C3)
  - Genera reporte (C4)
  - Guarda baseline para futuras comparaciones

Mitigaciones implementadas:
  - BUG-C1: Guardar baseline para futuras comparaciones
  - BUG-C2: Comparar métricas (mejoras vs regresiones)
  - BUG-C3: Score numérico (0.0-1.0)
  - BUG-C4: Reportes con análisis detallado

Referencia: 01_PRE_IMPLEMENTACION_EXHAUSTIVA.md §8, Evals
"""

import logging
import json
from typing import Dict, List, Optional, Any
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


class LinuxEvals:
    """
    Ejecuta benchmarks y genera reportes de evaluación.
    
    Mitigaciones C1, C2, C3, C4:
      C1: Guardar baseline para futuras comparaciones
      C2: Comparar métricas (mejoras vs regresiones)
      C3: Score numérico (0.0-1.0)
      C4: Reportes con análisis detallado
    """
    
    def __init__(self, simulation, baseline_path: Optional[str] = None):
        """
        Inicializa LinuxEvals con LinuxSimulation.
        
        Args:
            simulation: Instancia de LinuxSimulation
            baseline_path: Ruta para guardar/cargar baseline (optional)
        """
        self.simulation = simulation
        self.baseline_path = baseline_path or "/tmp/soma_baseline.json"
        self.logger = logger
        
        self.logger.info(f"LinuxEvals initialized with baseline path: {self.baseline_path}")
    
    def run_benchmark(self, tasks: List[Dict], baseline: Optional[Dict] = None, 
                     timeout: int = 300, save_baseline: bool = True) -> Dict:
        """
        Ejecuta benchmark y compara contra baseline.
        
        Args:
            tasks: Lista de tareas benchmark
            baseline: Métricas baseline previas (optional, se carga si no se proporciona)
            timeout: Timeout para simulación
            save_baseline: Si guardar métricas actuales como nuevo baseline
        
        Returns (dict):
            {
                "status": "improved" | "stable" | "regressed",
                "current_metrics": {...},
                "baseline_metrics": {...},
                "comparison": {...},
                "overall_score": float (0.0-1.0),
                "report": str,
                "timestamp": str
            }
        """
        try:
            self.logger.info(f"run_benchmark: {len(tasks)} tasks (timeout={timeout}s)")
            
            # PASO 1: Cargar baseline si no se proporciona (C1)
            if baseline is None:
                baseline = self._load_baseline()
                if baseline:
                    self.logger.info("C1: Baseline loaded from disk")
            
            # PASO 2: Ejecutar simulación
            sim_result = self.simulation.run_simulation(tasks, timeout=timeout)
            current_metrics = sim_result.get("metrics", {})
            
            self.logger.info(f"Simulation complete: {sim_result['status']}")
            
            # PASO 3: Calcular score actual (C3)
            overall_score = self._calculate_score(current_metrics)
            self.logger.info(f"C3: Overall score = {overall_score:.2f}")
            
            # PASO 4: Comparar con baseline (C2)
            comparison = {}
            status = "stable"
            
            if baseline:
                comparison = self._compare_with_baseline(current_metrics, baseline)
                status = comparison.get("status", "stable")
                self.logger.info(f"C2: Comparison status = {status}")
            else:
                self.logger.info("No baseline found - first run")
                baseline = current_metrics.copy()
            
            # PASO 5: Generar reporte (C4)
            report = self._generate_report(current_metrics, baseline, comparison)
            self.logger.info("C4: Report generated")
            
            # PASO 6: Guardar nuevo baseline si se solicita (C1)
            if save_baseline:
                self._save_baseline(current_metrics)
                self.logger.info("C1: Baseline saved to disk")
            
            return {
                "status": status,
                "current_metrics": current_metrics,
                "baseline_metrics": baseline,
                "comparison": comparison,
                "overall_score": overall_score,
                "report": report,
                "timestamp": datetime.now().isoformat()
            }
        
        except Exception as e:
            self.logger.error(f"Error in run_benchmark: {e}")
            return {
                "status": "error",
                "current_metrics": {},
                "baseline_metrics": {},
                "comparison": {},
                "overall_score": 0.0,
                "report": f"Error: {str(e)}",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }
    
    def _calculate_score(self, metrics: Dict) -> float:
        """
        Calcula score (0.0-1.0) basado en métricas (C3).
        
        Score = 0.0: Completamente fallido
        Score = 0.5: Parcial
        Score = 1.0: Perfecto
        
        Args:
            metrics: Métricas de desempeño
        
        Returns:
            float: Score entre 0.0 y 1.0
        """
        success_rate = metrics.get("success_rate", 0.0)
        avg_attempts = metrics.get("avg_attempts", 10.0)
        avg_confidence = metrics.get("avg_confidence", 0.0)
        
        # Normalizar attempts (máximo 10)
        attempts_score = max(0.0, 1.0 - (avg_attempts / 10.0))
        
        # Score = promedio ponderado
        # 40% success_rate, 30% confidence, 30% efficiency
        score = (success_rate * 0.4) + (avg_confidence * 0.3) + (attempts_score * 0.3)
        
        self.logger.info(f"C3: Score calculation: success={success_rate:.2f}, confidence={avg_confidence:.2f}, efficiency={attempts_score:.2f} → score={score:.2f}")
        
        return min(1.0, max(0.0, score))  # Clamp a [0.0, 1.0]
    
    def _compare_with_baseline(self, current: Dict, baseline: Dict) -> Dict:
        """
        Compara métricas actuales con baseline (C2).
        
        Args:
            current: Métricas actuales
            baseline: Métricas baseline
        
        Returns:
            {
                "status": "improved" | "stable" | "regressed",
                "changes": {
                    "success_rate": {...},
                    "avg_attempts": {...},
                    "avg_confidence": {...},
                    "total_time": {...}
                }
            }
        """
        changes = {}
        improved_count = 0
        regressed_count = 0
        
        # Comparar success_rate (mayor es mejor)
        sr_current = current.get("success_rate", 0.0)
        sr_baseline = baseline.get("success_rate", 0.0)
        sr_change = ((sr_current - sr_baseline) / sr_baseline * 100) if sr_baseline > 0 else 0
        changes["success_rate"] = {
            "baseline": sr_baseline,
            "current": sr_current,
            "change_percent": sr_change,
            "direction": "improved" if sr_change >= 0 else "regressed"
        }
        if sr_change >= 1:
            improved_count += 1
        elif sr_change <= -1:
            regressed_count += 1
        
        # Comparar avg_attempts (menor es mejor)
        att_current = current.get("avg_attempts", 0.0)
        att_baseline = baseline.get("avg_attempts", 0.0)
        att_change = ((att_baseline - att_current) / att_baseline * 100) if att_baseline > 0 else 0
        changes["avg_attempts"] = {
            "baseline": att_baseline,
            "current": att_current,
            "change_percent": att_change,
            "direction": "improved" if att_change >= 0 else "regressed"
        }
        if att_change >= 1:
            improved_count += 1
        elif att_change <= -1:
            regressed_count += 1
        
        # Comparar avg_confidence (mayor es mejor)
        conf_current = current.get("avg_confidence", 0.0)
        conf_baseline = baseline.get("avg_confidence", 0.0)
        conf_change = ((conf_current - conf_baseline) / conf_baseline * 100) if conf_baseline > 0 else 0
        changes["avg_confidence"] = {
            "baseline": conf_baseline,
            "current": conf_current,
            "change_percent": conf_change,
            "direction": "improved" if conf_change >= 0 else "regressed"
        }
        if conf_change >= 1:
            improved_count += 1
        elif conf_change <= -1:
            regressed_count += 1
        
        # Comparar total_time (menor es mejor)
        time_current = current.get("total_time", 0.0)
        time_baseline = baseline.get("total_time", 0.0)
        time_change = ((time_baseline - time_current) / time_baseline * 100) if time_baseline > 0 else 0
        changes["total_time"] = {
            "baseline": time_baseline,
            "current": time_current,
            "change_percent": time_change,
            "direction": "improved" if time_change >= 0 else "regressed"
        }
        if time_change >= 1:
            improved_count += 1
        elif time_change <= -1:
            regressed_count += 1
        
        # Determinar status (C2)
        if regressed_count > improved_count:
            status = "regressed"
        elif improved_count > regressed_count:
            status = "improved"
        else:
            status = "stable"
        
        self.logger.info(f"C2: Comparison: {improved_count} improved, {regressed_count} regressed → {status}")
        
        return {
            "status": status,
            "improved_count": improved_count,
            "regressed_count": regressed_count,
            "changes": changes
        }
    
    def _generate_report(self, current: Dict, baseline: Dict, comparison: Dict) -> str:
        """
        Genera reporte legible con análisis (C4).
        
        Args:
            current: Métricas actuales
            baseline: Métricas baseline
            comparison: Resultado de comparación
        
        Returns:
            str: Reporte formateado
        """
        report = "\n" + "=" * 80 + "\n"
        report += "BENCHMARK EVALUATION REPORT\n"
        report += "=" * 80 + "\n\n"
        
        # Sección: Current Performance
        report += "CURRENT PERFORMANCE\n"
        report += "-" * 80 + "\n"
        report += f"  Success Rate:  {current.get('success_rate', 0.0):.1%}\n"
        report += f"  Avg Attempts:  {current.get('avg_attempts', 0.0):.1f}\n"
        report += f"  Avg Confidence: {current.get('avg_confidence', 0.0):.1%}\n"
        report += f"  Total Time:    {current.get('total_time', 0.0):.1f}s\n\n"
        
        # Sección: Baseline Performance (si existe)
        if baseline:
            report += "BASELINE PERFORMANCE\n"
            report += "-" * 80 + "\n"
            report += f"  Success Rate:  {baseline.get('success_rate', 0.0):.1%}\n"
            report += f"  Avg Attempts:  {baseline.get('avg_attempts', 0.0):.1f}\n"
            report += f"  Avg Confidence: {baseline.get('avg_confidence', 0.0):.1%}\n"
            report += f"  Total Time:    {baseline.get('total_time', 0.0):.1f}s\n\n"
        
        # Sección: Comparison (si hay)
        if comparison and comparison.get("changes"):
            report += "COMPARISON\n"
            report += "-" * 80 + "\n"
            
            for metric_name, metric_data in comparison.get("changes", {}).items():
                direction = metric_data.get("direction", "stable")
                change = metric_data.get("change_percent", 0)
                
                if direction == "improved":
                    emoji = "✅"
                elif direction == "regressed":
                    emoji = "❌"
                else:
                    emoji = "⚠️ "
                
                report += f"  {emoji} {metric_name}: {change:+.1f}%\n"
            
            report += "\n"
        
        # Sección: Analysis
        report += "ANALYSIS\n"
        report += "-" * 80 + "\n"
        
        if comparison:
            status = comparison.get("status", "stable")
            improved = comparison.get("improved_count", 0)
            regressed = comparison.get("regressed_count", 0)
            
            if status == "improved":
                report += f"✅ IMPROVED: {improved} metrics improved, {regressed} regressed.\n"
            elif status == "regressed":
                report += f"❌ REGRESSED: {regressed} metrics regressed, {improved} improved.\n"
            else:
                report += f"⚠️  STABLE: {improved} metrics improved, {regressed} regressed.\n"
        else:
            report += "⚠️  FIRST RUN: No baseline comparison available.\n"
        
        report += "\n" + "=" * 80 + "\n"
        
        return report
    
    def _load_baseline(self) -> Optional[Dict]:
        """
        Carga baseline desde disco (C1).
        
        Returns:
            Dict o None si no existe
        """
        try:
            path = Path(self.baseline_path)
            if path.exists():
                with open(path, 'r') as f:
                    baseline = json.load(f)
                    self.logger.info(f"C1: Baseline loaded from {self.baseline_path}")
                    return baseline
            return None
        except Exception as e:
            self.logger.warning(f"C1: Could not load baseline: {e}")
            return None
    
    def _save_baseline(self, metrics: Dict):
        """
        Guarda baseline en disco (C1).
        
        Args:
            metrics: Métricas a guardar como baseline
        """
        try:
            path = Path(self.baseline_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(path, 'w') as f:
                json.dump(metrics, f, indent=2)
            
            self.logger.info(f"C1: Baseline saved to {self.baseline_path}")
        except Exception as e:
            self.logger.error(f"C1: Could not save baseline: {e}")
