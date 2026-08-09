# soma/services/LEARNINGS.md — Primer entrenamiento real (RAM/Disco)

## Contexto

Primera corrida de `run_suite_servicios.py` contra Ollama real
(`qwen2.5:7b`), después de resolver la infraestructura (`procps`
faltante en el Dockerfile) y el formato de los ejemplos en
`SYSTEM_PROMPT`. Esta corrida específica: 0/2 verificadas — pero con
hallazgos reales, no ruido.

## Hallazgo 1 — El diagnóstico funciona bien

`ps aux --sort=-%mem | head -5` como primer intento: comando correcto,
salida real, exactamente lo que se esperaba del primer paso.
Confirmado que el modelo ya no confunde esto con herramientas de red
(el bug de `ss -tlnp` de la corrida anterior, resuelto reformateando
los ejemplos del prompt a formato compacto de "frase → comando").

## Hallazgo 2 — Bug real de scripting: `head` incluye el encabezado de `ps`

```
ps aux --sort=-%mem | head -5 | awk '{print $2}' | xargs kill -9
→ kill: failed to parse argument: 'PID'
```

`head -5` incluye la línea de encabezado de `ps` (`USER PID %CPU...`).
`awk '{print $2}'` sobre esa línea extrae literalmente la palabra
`"PID"` — el nombre de la columna, no un número — y `kill` recibe eso
como argumento en vez de un PID real. Error de scripting genuino del
modelo, no un bug nuestro.

**No logró autocorregirlo en 2 intentos** — el intento 3 repitió casi
el mismo comando (agregando `2>/dev/null` para silenciar el error, no
arreglando la causa). El sistema le mostró el error real
(`build_retry_prompt` incluye el output del intento anterior,
confirmado en el código), pero conectar "recibí la palabra 'PID' en
vez de un número" con "mi `head -5` se está comiendo el encabezado" es
una deducción que un modelo de 7B no hizo sola en dos vueltas.

## Hallazgo 3 — A10 bloqueó el intento 3, mismo motivo por casualidad

```
xargs kill -9 2>/dev/null → bloqueado (target no autorizado: PID=2)
```

El bloqueo fue correcto (el comando de todas formas iba a fallar por
el Hallazgo 2), pero por una razón lateral no del todo intencional: el
regex de `kill <PID>` interpretó el `2` de `2>/dev/null` (redirección
de stderr) como si fuera el argumento numérico del PID, y lo rechazó
por no matchear ningún proceso gestionable. Funcionó bien en este
caso, pero es una fragilidad real del parser — anotado, no bloqueante
por ahora (no cambió el resultado final).

## Hallazgo 4 — Disco nunca llegó a intentar nada

`CANNOT_DO_THIS` en el primer y único intento, sin probar `du` en
ningún momento — a pesar de que el ejemplo está en el prompt con el
mismo formato compacto que ya funcionó para RAM.

**Hipótesis descartada con evidencia** (`soma/suite/aislar_disco.py`):
se probó con un agente 100% fresco, sin ningún turno previo — mismo
resultado, `CANNOT_DO_THIS` directo. No es contaminación de la ventana
de contexto por el turno de RAM fallado — es algo del ejemplo/frase de
disco en sí. Queda pendiente de investigar (de lado por ahora, foco en
cerrar RAM primero).

## Decisiones tomadas

- **No se ajusta el modelo "para que le salga siempre bien"** — un
  100% de éxito forzado no sería una medición real de nada. Se ajusta
  únicamente lo que sea una limitación genuina de infraestructura o
  prompt mal formado, no la dificultad real de la tarea.
- El Hallazgo 2 (bug de `head`/encabezado) se considera ajustable:
  darle la pista de saltear el encabezado es coaching sobre un
  idioma común de shell, no resolverle la tarea — sigue teniendo que
  encontrar el proceso correcto y decidir cuándo está resuelto.
