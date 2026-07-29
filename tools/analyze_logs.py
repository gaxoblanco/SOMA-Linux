#!/usr/bin/env python3
"""
ANALYZE LOGS - Herramienta para revisar logs guardados
======================================================

Analiza logs, muestra errores, extrae métricas, compara resultados.

Uso:
  python analyze_logs.py                    # Último log
  python analyze_logs.py logs/run_*.txt     # Log específico
  python analyze_logs.py --compare          # Comparar múltiples runs
"""

import json
import sys
from pathlib import Path
from datetime import datetime
import re


def find_latest_log():
    """Encontrar el log más reciente"""
    log_dir = Path("logs")
    if not log_dir.exists():
        return None
    
    logs = sorted(log_dir.glob("*.txt"), key=lambda x: x.stat().st_mtime, reverse=True)
    return logs[0] if logs else None


def extract_score(log_content):
    """Extraer score del log"""
    patterns = [
        r"SCORE GENERAL: ([\d.]+)%",
        r"Score: ([\d.]+)%",
        r"📊 SCORE: ([\d.]+)%",
    ]
    
    for pattern in patterns:
        match = re.search(pattern, log_content)
        if match:
            return float(match.group(1)) / 100
    return None


def extract_metrics(log_content):
    """Extraer métricas del log"""
    metrics = {}
    
    patterns = {
        "success_rate": r"Success Rate:? ([\d.]+)%",
        "avg_attempts": r"Avg Attempts:? ([\d.]+)",
        "confidence": r"Confidence:? ([\d.]+)%",
        "total_time": r"Total Time:? ([\d.]+)s",
    }
    
    for key, pattern in patterns.items():
        match = re.search(pattern, log_content)
        if match:
            value = float(match.group(1))
            if "%" in pattern:
                value = value / 100
            metrics[key] = value
    
    return metrics


def extract_errors(log_content):
    """Extraer errores del log"""
    lines = log_content.split('\n')
    errors = [line for line in lines if 'ERROR' in line or 'error' in line.lower()]
    return errors


def extract_tasks(log_content):
    """Extraer información de tareas"""
    tasks = {}
    
    # Buscar resultados de tareas
    task_pattern = r"Task (\d+)/\d+: (.+?)(?:\n|$)"
    matches = re.findall(task_pattern, log_content)
    
    for task_num, task_goal in matches:
        tasks[task_num] = {
            "goal": task_goal,
            "status": "unknown"
        }
    
    return tasks


def print_summary(log_path):
    """Imprimir resumen de log"""
    
    print("\n" + "="*80)
    print(f"📋 ANÁLISIS DE LOG: {log_path}")
    print("="*80)
    
    # Leer log
    with open(log_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Información del archivo
    stat = log_path.stat()
    timestamp = datetime.fromtimestamp(stat.st_mtime)
    size_kb = stat.st_size / 1024
    
    print(f"\n📁 Archivo:")
    print(f"   Path: {log_path.absolute()}")
    print(f"   Tamaño: {size_kb:.1f} KB")
    print(f"   Fecha: {timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Score
    score = extract_score(content)
    if score is not None:
        print(f"\n📊 Score:")
        print(f"   {score:.1%}")
        
        if score >= 0.8:
            print("   ✅ Excelente")
        elif score >= 0.6:
            print("   🟢 Bueno")
        elif score >= 0.4:
            print("   🟡 Aceptable")
        else:
            print("   🔴 Bajo")
    
    # Métricas
    metrics = extract_metrics(content)
    if metrics:
        print(f"\n📈 Métricas:")
        for key, value in metrics.items():
            if isinstance(value, float):
                if "rate" in key or "confidence" in key:
                    print(f"   {key}: {value:.1%}")
                else:
                    print(f"   {key}: {value:.1f}")
    
    # Errores
    errors = extract_errors(content)
    if errors:
        print(f"\n❌ Errores ({len(errors)}):")
        for error in errors[:5]:  # Primeros 5
            print(f"   • {error.strip()[:70]}")
        if len(errors) > 5:
            print(f"   ... y {len(errors) - 5} más")
    else:
        print(f"\n✅ Sin errores detectados")
    
    # Tareas
    tasks = extract_tasks(content)
    if tasks:
        print(f"\n📋 Tareas ({len(tasks)}):")
        for task_num, task_info in tasks.items():
            print(f"   {task_num}. {task_info['goal'][:60]}")
    
    print("\n" + "="*80)


def compare_logs():
    """Comparar múltiples logs"""
    
    print("\n" + "="*80)
    print("📊 COMPARATIVA DE EJECUCIONES")
    print("="*80)
    
    log_dir = Path("logs")
    if not log_dir.exists():
        print("❌ No hay logs guardados")
        return
    
    logs = sorted(log_dir.glob("*.txt"), key=lambda x: x.stat().st_mtime)
    
    if not logs:
        print("❌ No hay logs")
        return
    
    print(f"\n📋 Logs encontrados: {len(logs)}")
    print("\nComparación:")
    print(f"{'Log':<40} {'Score':>10} {'Success':>10}")
    print("-" * 60)
    
    results = []
    
    for log_path in logs[-10:]:  # Últimos 10
        with open(log_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        score = extract_score(content)
        metrics = extract_metrics(content)
        success = metrics.get('success_rate', 0)
        
        timestamp = datetime.fromtimestamp(log_path.stat().st_mtime)
        time_str = timestamp.strftime('%m-%d %H:%M')
        
        results.append({
            "path": log_path,
            "time": time_str,
            "score": score,
            "success": success
        })
        
        score_str = f"{score:.1%}" if score else "N/A"
        success_str = f"{success:.1%}" if success else "N/A"
        
        print(f"{time_str:<40} {score_str:>10} {success_str:>10}")
    
    # Progreso
    if len(results) > 1:
        first = results[0]["score"]
        last = results[-1]["score"]
        
        if last and first:
            change = last - first
            sign = "+" if change > 0 else ""
            print(f"\nProgreso: {first:.1%} → {last:.1%} ({sign}{change:.1%})")
            
            if change > 0:
                print("✅ Mejorando")
            elif change < 0:
                print("❌ Empeorando")
            else:
                print("⚠️  Sin cambio")
    
    print("\n" + "="*80)


def main():
    print("\n" + "="*80)
    print("🔍 ANALIZADOR DE LOGS - SOMA LINUX")
    print("="*80)
    
    # Comprobar argumentos
    if "--compare" in sys.argv or "-c" in sys.argv:
        compare_logs()
        return
    
    # Log específico o el más reciente
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        log_path = Path(sys.argv[1])
    else:
        log_path = find_latest_log()
    
    if not log_path or not log_path.exists():
        print("❌ No hay logs para analizar")
        print("\nEsperado:")
        print("  python analyze_logs.py                    # Últi mo log")
        print("  python analyze_logs.py logs/run_*.txt     # Log específico")
        print("  python analyze_logs.py --compare          # Comparar runs")
        return
    
    print_summary(log_path)
    
    # Mostrar cómo leer el log completo
    print("""
📖 Para ver el log completo:

  # PowerShell:
  Get-Content "{}" | Out-Host
  
  # Bash:
  cat "{}"
  
  # Buscar errores:
  Get-Content "{}" | Select-String "ERROR"
  
  # Buscar score:
  Get-Content "{}" | Select-String "SCORE|Success"
    """.format(log_path, log_path, log_path, log_path))


if __name__ == "__main__":
    main()
