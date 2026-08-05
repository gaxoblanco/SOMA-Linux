# Diseño — Memoria SOMA (R2-N1: memoria episódica externa)

## Decisión de arquitectura: un solo agente, no dos

Se evaluó separar "agente-maestro de memoria" vs. "agente que atiende al
usuario". Se descarta **para este nivel**, por los siguientes motivos:

1. **Es la capa del Nivel 2, no del Nivel 1.** El roadmap distingue a
   propósito memoria episódica *determinista* (N1, acá) de memoria
   *agéntica* donde un LLM decide qué guardar/actualizar/olvidar (N2,
   paradigma MemGPT). Un agente-maestro que decide qué memorizar ES esa
   capa. Meterla ahora rompe "una capa por nivel" y mezcla dos variables
   en la evaluación: si las 15 preguntas-recuerdo fallan, no se podría
   distinguir falla de *retrieval* (lo que mide R2-N1) de falla de
   *criterio del agente-maestro* (variable que no correspondía medir
   todavía).
2. **No hay nada no-determinista en las operaciones actuales.**
   "Guardar el historial al cerrar sesión" y "destilar un comando que
   tardó >1 intento" son reglas fijas, no juicios. Usar un LLM para
   decidir eso es latencia sin beneficio (con Ollama local 7-8B, un
   segundo agente duplica el tiempo de respuesta por interacción).
3. **Costo de coordinación** entre dos loops de LLM no se justifica
   para operaciones que hoy son funciones puras.

### Cómo queda preparado el terreno para el Nivel 2

Las funciones de `store.py` que hoy aplican una regla fija (ej.
`maybe_distill_skill`) están aisladas y devuelven decisiones explícitas,
para que en el Nivel 2 un agente-maestro pueda invocar la misma función
pero **reemplazando el criterio interno por su propio juicio**, sin
tocar el resto del sistema. Es decir: cambia *quién decide*, no *qué se
ejecuta*.

## Alcance de este nivel (R2-N1)

- **Estrategia de búsqueda:** grep/find sobre archivos de texto plano.
  Sin embeddings, sin ChromaDB (queda en `requirements.txt` sin usarse,
  reservado para una Estrategia 2 posterior que no debería romper esto).
- **Ubicación de los datos:** `/app/data/memory/` — reutiliza el volumen
  `./data:/app/data` que ya existe en `docker-compose.yml`, separado del
  workspace del usuario (que es sandbox, no memoria del agente) y del
  código fuente (`soma/`).

## Esquema de datos

```
data/memory/
├── episodes/
│   └── {YYYY-MM-DD}/
│       └── session_{NNN}.json
├── skills/
│   ├── {nombre}.sh
│   └── index.json
└── facts/
    └── {categoria}.json
```

### Tres capas, no dos: buffer → consolidación → mantenimiento

Guardar cada comando como memoria permanente genera un archivo
inmantenible y ruidoso (queries de lectura, archivos que se crean y se
borran en el mismo minuto, etc.). Se resuelve con tres capas de
frecuencia decreciente:

```
Capa 1 — buffer          cada comando            escritura barata, efímera
Capa 2 — consolidación   cada N comandos/segundos filtra y arma episodios
Capa 3 — mantenimiento   cada ~1 día              reorganiza lo ya consolidado
```

Es la misma lógica de "dos velocidades" que ya aparece en tu roadmap
para memoria procedimental (Rama 2, Nivel 3) y para el ciclo día/noche
de consolidación en pesos (Nivel 4) — acá se aplica un nivel más abajo,
sobre archivos de texto en vez de sobre gradientes.

#### Capa 1 — buffer (`buffer.py`)

Cada comando se apendea (`append`, no reescritura completa) a
`_buffer/{session_id}.jsonl`, con la misma entry que `agent.py` ya arma
hoy, sin transformar. **No es memoria consultable** — `recall.py` nunca
lee acá directamente. Es un scratchpad que la Capa 2 procesa y vacía.

Trigger de consolidación (lo que ocurra primero):
```python
CONSOLIDATION_EVERY_N_COMMANDS = 10   # default, override por env
CONSOLIDATION_EVERY_N_SECONDS = 600   # 10 min, default, override por env
```
(Se traduce "tokens" del pedido original a "N comandos": hoy no hay
conteo de tokens del LLM disponible por entry; si se necesita medir en
tokens reales, es un campo a agregar a la entry antes de esto.)

#### Capa 2 — consolidación (`consolidate.py`, función `maybe_consolidate`)

Al dispararse el trigger, lee todo el buffer acumulado y aplica la
**regla de ciclo de vida de archivos**, reconstruyendo la timeline de
cada path tocado dentro de la ventana:

| Situación dentro de la ventana | ¿Se guarda? | Qué se guarda |
|---|---|---|
| Creado y borrado, ambos en la misma ventana | ❌ No | nada — fue scratch efímero |
| Creado, sigue existiendo al cierre de la ventana | ✅ Sí | evento de creación |
| Ya existía, se edita en esta ventana | ✅ Sí | evento de edición |
| Ya existía, se borra en esta ventana | ✅ Sí | evento de borrado, con timestamp |

El umbral "antes de X tiempo" es directamente el tamaño de la ventana:
no hace falta un segundo parámetro de TTL. Simplificación conocida: si
un archivo se crea, borra y vuelve a crear varias veces dentro de la
misma ventana, se trata como un solo ciclo (se mira solo si aparecen
`created` y `deleted` en la timeline, no el orden fino) — documentado
acá para no re-descubrirlo como bug.

Comandos que no tocan archivos (`ls`, `cat`, consultas) quedan sin
eventos de archivo sobrevivientes → se descartan del episodio
consolidado. Si uno de esos comandos ya fue destilado como skill (regla
aparte, `maybe_distill_skill`, evaluada por turno en el hook de
`agent.py`), esa skill persiste igual — no depende de esta capa.

El resultado se escribe con `store.save_episode(...)` (mismo formato de
episodio de siempre) y el buffer consolidado se vacía:

```json
{
  "session_id": "session_001",
  "started_at": "2026-08-03T10:00:00",
  "ended_at": "2026-08-03T10:15:00",
  "turns": [
    {
      "timestamp": "...",
      "command": "mkdir -p proyecto/web",
      "result": "✅",
      "attempts": 1,
      "files_created": ["proyecto/web"],
      "output": "..."
    }
  ]
}
```

#### Capa 3 — mantenimiento (`sleep.py`, futuro — arquitectura lista, sin implementar todavía)

Corre ~1 vez por día sobre lo que las Capas 1-2 ya consolidaron
(`episodes/`, `skills/index.json`, `facts/`), no sobre el buffer.
Analogía explícita: si las Capas 1-2 son la experiencia acumulada
mientras el agente está despierto, la Capa 3 es el sueño — reorganiza,
no acumula.

Tres tareas, no las tres con la misma dificultad:

1. **Skills redundantes** — Jaccard sobre tokens de `description` +
   `source_command` (mismo mecanismo que `recall.py`). Determinista.
2. **Facts contradictorios** — requiere que `store.save_fact` empiece a
   guardar un historial mínimo de cambios por clave (hoy sobreescribe
   sin rastro). Determinista.
3. **Resumen de episodios redundantes** — no es un problema de conteo
   de palabras, es un juicio semántico. Cruza la frontera a un LLM
   decidiendo sobre su propia memoria — la misma familia de decisión
   que se descartó para el hook por-turno (ver más arriba), pero acá el
   cálculo cambia: corre offline, poco frecuente, y el daño de un error
   es acotado (degrada recall, no rompe el loop del usuario). Se deja
   como **stub** ahora; implementación real queda condicionada a decidir
   explícitamente si se cruza esa frontera (documentado, no por default).

**Regla común a las tres tareas:** la Capa 3 solo **propone** cambios
(los deja marcados, ej. `skills/index.json` con un campo
`redundant_with: [...]`), nunca fusiona ni borra sola. No hay undo para
memoria todavía (ver siguiente sección) — auto-aplicar acá sería
irreversible sin red de seguridad.

### `skills/index.json`

```json
{
  "crear_estructura_web": {
    "file": "crear_estructura_web.sh",
    "description": "Crea carpeta con index.html, css/, js/",
    "source_command": "mkdir -p web/css web/js && touch web/index.html",
    "distilled_from": "2026-08-03/session_001",
    "times_used": 0
  }
}
```

Regla de destilación (determinista, ver punto 3 arriba):
`entry["attempts"] > 1 and entry["result"] == "✅"` → candidata a skill.

### `facts/{categoria}.json`

Clave-valor plano, sin expiración ni versionado (eso es Nivel 2):

```json
{ "hostname": "soma-agent-app", "os": "Linux" }
```

## Búsqueda (Estrategia 1 — grep/find)

`recall.py` (próximo módulo) tokeniza la query en palabras, y busca
coincidencia literal (case-insensitive) en `skills/index.json` y en el
contenido de `facts/*.json`. Limitación conocida y documentada: no
encuentra sinónimos ("crear página web" no matchea "montar sitio" salvo
que compartan palabras). Esto se mide explícitamente en las 15
preguntas-recuerdo, no se oculta.

## Almacén de contenido (`content.py`) — content-addressable, reemplaza `.soma_backups`

Hasta acá la memoria solo guarda **eventos sobre archivos** (paths,
metadata) — nunca el contenido en sí. Cuando `scaffold.py` (próximo
nivel) empiece a generar archivos con contenido real, y en general
para cualquier archivo que valga la pena poder recuperar, hace falta
separar "qué existe ahora" (el árbol, ya resuelto) de "qué decía cada
versión" (contenido, nuevo).

**Decisión de alcance**: no se limita a lo que genere `scaffold.py` —
cualquier archivo con contenido, sin importar qué lo creó
(`execute_command` normal incluido), pasa por acá. Un solo módulo, no
uno por productor.

**Decisión de mecanismo**: content-addressable por hash (`sha256`),
no un blob por evento. Ver comparación completa más arriba en el
historial de decisiones de este documento — resumen: hash dedupea
(el mismo boilerplate generado varias veces se guarda una sola vez) a
cambio de necesitar conteo de referencias, que de todos modos hace
falta para poder responder "¿qué versión tenía este path antes de
borrarse?".

### Por qué reemplaza a `.soma_backups`, no convive con él

`undo.py` hoy hace su propio backup preventivo (`save_backup`) ANTES
de cada comando, con su propia ventana de vida (dura hasta el próximo
`undo_last` o se acumula sin límite si nunca se deshace — un leak que
no habíamos notado hasta ahora). Mantener dos sistemas de backup en
paralelo (uno de undo, otro de memoria) es la misma clase de
duplicación que evitamos al no separar buffer/consolidación por
productor. `content.py` se vuelve la única fuente de verdad; `undo.py`
pasa a consultarlo en vez de gestionar sus propias copias.

### Por qué el contenido se escribe en Capa 1, no en Capa 2

Undo necesita poder deshacer el ÚLTIMO comando, con precisión de un
solo turno — pero la consolidación (Capa 2) corre cada N
comandos/segundos, más grueso que eso. Solución: el blob de contenido
se escribe apenas ocurre el evento (mismo momento que
`buffer.append_entry`, incluso para archivos que después la Capa 2
va a descartar por ser efímeros). Lo que la Capa 2 decide al
consolidar no es "se guarda o no el contenido" — eso ya pasó — sino
"se linkea en el episodio permanente, o el hash queda huérfano
esperando su ventana de gracia". Efecto secundario bueno: un archivo
creado y borrado en el mismo minuto (el caso "efímero" que ya
descartamos del episodio) sigue siendo recuperable un rato, porque
el blob existe aunque el episodio no lo mencione.

### La cadena de versiones: manifiesto append-only, nunca se pisa

La deduplicación de contenido idéntico ya viene gratis del hash (dos
versiones que terminan en el mismo contenido apuntan al mismo blob sin
que nadie lo decida). Lo que sí hay que garantizar explícitamente es
que el **manifiesto no pierda el hilo**: si `link()` sobreescribiera
la entrada de un path en vez de apendear, se perdería la cadena de
versiones —"recuperá la de ayer" se volvería imposible aunque el blob
siga existiendo en `content/`.

Regla: el manifiesto es `path → lista ordenada de eventos`,
**append-only**, nunca se pisa una entrada existente.

```python
def link(path: str, hash: str, event: str, timestamp: str) -> None:
    """
    Apendea (NUNCA sobreescribe) un evento a la historia de un path.
    Es lo que permite que get_history() reconstruya todas las
    versiones, no solo la última.
    """
    manifest = _load_manifest()
    manifest.setdefault(path, []).append({
        "hash": hash, "event": event, "timestamp": timestamp
    })
    _save_manifest(manifest)


def get_current_hash(path: str) -> str | None:
    """Último hash de la cadena — None si el último evento fue 'deleted'."""
    history = get_history(path)
    if not history or history[-1]["event"] == "deleted":
        return None
    return history[-1]["hash"]
```

### Filtrado de no-ops: un evento sin cambio real no se linkea

Un comando puede "tocar" un path (aparece en `files_modified` por
mtime) sin que el contenido cambie de verdad — reescribir el mismo
texto, o un falso positivo de `filesystem.py`. Guardar eso como
evento ensuciaría la cadena sin aportar nada. Se filtra comparando
el hash nuevo contra el vivo ANTES de linkear:

```python
new_hash = save_blob(content)
if new_hash != get_current_hash(path):   # contenido realmente cambió
    link(path, new_hash, "modified", timestamp)
# si es igual, no se linkea nada — no fue un evento, fue un no-op
```

### Plomería pendiente: hoy nadie lee los bytes reales

`filesystem.py` calcula un hash MD5 solo para DETECTAR cambio
(`diff_modified`) — nunca guarda el contenido en sí. Para que
`content.py` funcione, `agent.py` tiene que leer el archivo del disco
en el momento del evento (justo después de `executor.run_command`,
para cada path en `files_created`/`files_modified`) y pasarle esos
bytes a `save_blob()` antes de `link()`. Es un cambio puntual pero
real en `agent.py` — hoy solo pasa paths a `buffer.append_entry`, va
a necesitar leer contenido ahí también. Nota: archivos borrados
(`files_deleted`) no tienen bytes que leer en ese momento — su evento
se linkea con el hash que YA tenían (el último vivo de la cadena),
marcado como `event="deleted"`, sin blob nuevo.

```python
# content.py (interfaz, sin implementar todavía)

def save_blob(content: bytes) -> str:
    """Escribe content/<hash> si no existe (dedup automático). Devuelve el hash."""

def load_blob(hash: str) -> bytes:
    """Lee un blob por su hash."""

def link(path: str, hash: str, event: str, timestamp: str) -> None:
    """
    Registra en el manifiesto que 'path' tuvo este evento
    (created/modified/deleted) apuntando a este hash. Se llama desde
    buffer.append_entry (Capa 1) para created/modified, y otra vez al
    borrarse (deleted, sin hash nuevo — apunta al último hash vivo).
    """

def get_history(path: str) -> list[dict]:
    """Todos los eventos conocidos de un path, en orden — de acá sale recover.py."""

def get_current_hash(path: str) -> str | None:
    """Último hash vivo de un path, o None si está borrado."""
```

### Capa 3 gana una cuarta tarea (determinista — se puede implementar ya)

**Garbage collection de blobs huérfanos**, con la misma lógica de dos
triggers que ya usa `buffer.py` (lo que ocurra primero):

```python
RECOVERY_GRACE_SECONDS = ...  # ventana de tiempo
RECOVERY_GRACE_COMMANDS = ... # ventana de "trabajo" (pedido explícito: no solo tiempo)
```

Un blob se borra cuando NINGÚN path lo referencia como hash vivo, Y
el evento de borrado (si lo hay) ya superó la ventana de gracia. A
diferencia de la tarea 3 de Capa 3 (resumen semántico, bloqueada
hasta decisión sobre LLM), esta es puramente determinista — mismo
tipo de regla que `_survives()` en `consolidate.py` — y puede
implementarse en el mismo paso que `content.py`, no hace falta
esperar la decisión de LLM+memoria.

### `recover.py` (nuevo módulo) — disparo en lenguaje natural

Igual que `undo` se detecta hoy por regex en `agent.py`
(`\bdeshacer\b`, `\brecupera\b`, etc.), un pedido de recuperación
("recuperá el archivo X", "volvé atrás con Y") necesita su propia
detección — pero a diferencia de undo (que siempre opera sobre "el
último comando"), recover necesita identificar QUÉ archivo, que puede
no ser el último tocado. Combina detección de intención (regex, como
undo) con `recall.search()` (para ubicar el path si el usuario no lo
nombra exacto) y `content.get_history()` (para ofrecer qué versión
restaurar, si hay más de una dentro de la ventana de gracia).

Queda para implementar junto con `content.py` — no tiene sentido el
uno sin el otro.

Si el usuario deshace el último comando, ese comando no debe dejar
rastro en memoria — es la misma regla de "efímero → se descarta" de la
Capa 2, pero aplicada de inmediato en vez de esperar la ventana de
consolidación. `buffer.py` expone `invalidate_last(session_id)` para
esto: `undo_module.undo_last()` (en `agent.py`) va a necesitar llamarla
además de lo que ya hace hoy (restaurar/eliminar archivos).

Caso borde no resuelto todavía: si el undo llega **después** de que la
Capa 2 ya consolidó ese comando (ventana ya cerrada), `invalidate_last`
no alcanza — el comando ya está en `episodes/`. Para ese caso, la opción
más simple es que `undo_last` marque el episodio afectado para revisión
de la Capa 3, en vez de intentar reescribir un episodio ya cerrado. Se
deja anotado como pendiente de decisión explícita cuando se implemente
el hook (no bloquea Capas 1-2, que es lo que se construye ahora).

## Memoria conversacional (turnos que no tocan archivos, ventana de contexto)

Hasta acá toda la memoria (episodios, skills, facts) está diseñada
para **acciones sobre archivos** — `consolidate.py` descarta cualquier
turno que no toque el filesystem, y el contexto que se le inyecta al
LLM solo mira el último turno. Esto generó dos problemas reales
encontrados en producción:

1. Un turno puramente conversacional ("¿te parece bien este nombre?")
   no deja NINGÚN rastro — ni se registra, ni se puede recuperar
   después.
2. El contexto de "último turno" no alcanza si hay una consulta en el
   medio: crear `landing_svg/` → preguntar algo → pedir `index.html`
   pierde la referencia a `landing_svg/`, porque el "último turno" ya
   no es el que la creó.

### Pregunta que motivó el rediseño: ¿el LLM tiene contexto real de la conversación?

Respuesta honesta: **no**. Cada llamada a `llm.call_llm()` es
esencialmente sin estado — recibe el `SYSTEM_PROMPT`, el pedido
actual, y como mucho un fragmento curado a mano (contexto de último
turno, o lo que `recall.search()` encontró si matcheó algo). No hay
transcripción de la conversación. Se diseñó así por costo (modelo
local 7B, cada turno ya tarda 3-10s) — pero significa que cada patrón
de continuidad no anticipado se sigue descubriendo como bug, uno por
uno (el caso de `landing_svg` es el segundo así).

### Decisión: ventana deslizante (Opción B), no fragmentos curados a mano

Tres opciones evaluadas — seguir parchando caso por caso (barato, pero
cada patrón nuevo es un bug a cazar), ventana de los últimos N turnos
(costo medio, cubre continuidad reciente sin crecer sin límite), o
sesión completa (cubre todo, pero el costo por turno crece sin límite
a medida que avanza la sesión). Se elige **ventana deslizante**.

```python
CONTEXT_WINDOW_TURNS = int(os.getenv("CONTEXT_WINDOW_TURNS", "3"))
```

Se arma como mini-transcripción clara (no como el fragmento ambiguo
`"(El comando anterior tocó: X)"` de antes — ese formato fue parte de
lo que confundió al modelo en el bug de `CANNOT_DO_THIS` documentado
más arriba):

```
Contexto de los últimos turnos:
  Usuario: crea la carpeta landing_svg con subcarpetas images y styles
  Vos: Listo, ya tenés landing_svg/images y landing_svg/styles creadas.
  Usuario: ¿está bien ese nombre?
  Vos: Sí, es un nombre claro para el proyecto.

Pedido actual: ahora crea el index.html con contenido minimo
```

**Se mantiene el gate de pronombre/escritura-vs-consulta** (ya probado,
evitó una regresión real) para decidir SI se inyecta esta
mini-transcripción — lo que cambia es el CONTENIDO (ventana de N
turnos con texto real, en vez de un fragmento de un solo turno con
solo nombres de archivo).

### Extracción de palabras clave → amplía recall.search()

Además de mostrarle la ventana al LLM, las palabras de esos mismos N
turnos se usan para ENRIQUECER la búsqueda en memoria de más atrás —
si el pedido actual es corto ("agregale un poco más"), solo no tiene
palabras suficientes para que `recall.search()` encuentre algo; las
palabras de la ventana (ej. "landing_svg", "blog") sí pueden.

```python
def _build_recall_query(user_input: str, window_turns: list) -> str:
    """
    Combina el pedido actual con el texto de los últimos N turnos
    para buscar en memoria — reusa recall.tokenize() internamente
    (ya filtra stopwords), así que alcanza con concatenar texto.
    """
    contexto = " ".join(
        f"{t.get('user_input', '')} {t.get('respuesta', '')}"
        for t in window_turns
    )
    return f"{contexto} {user_input}"
```

A diferencia de la mini-transcripción (gateada), esto se aplica
**siempre**, incluso en consultas — ampliar qué tan atrás busca
`recall.search()` no tiene el mismo riesgo de confundir al modelo que
mostrarle texto ambiguo de un turno anterior, porque el resultado pasa
por `inject.py` (ya formatea con un rótulo claro, "Contexto de tu
memoria: ...", separado del pedido).

### Conservar turnos conversacionales (para que la ventana tenga algo que mostrar)

Sin esto, la ventana de los últimos N turnos estaría casi siempre
vacía de conversación real — `agent.py` corta antes de crear una
entry cuando el LLM responde `CANNOT_DO_THIS`, así que hoy ni
`self.historial` (en memoria, vive mientras corre la sesión) tiene
registro de turnos puramente conversacionales.

Cambios:
- `agent.py`: `CANNOT_DO_THIS` (y cualquier respuesta sin comando
  bash real) arma una entry liviana (`user_input` + `respuesta`, sin
  `command`/`files_*`) en vez de cortar antes de registrar nada.
- `consolidate.py`: nuevo campo `entry["kind"]`
  (`"accion"` / `"consulta"` / `"conversacion"`). La regla de
  supervivencia de la Capa 2 pasa de "sobrevivió un archivo" a
  "sobrevivió un archivo, **o** es conversación" — las consultas
  puras (`ls`, `cat`) siguen descartándose, no cambia eso.

### Extracción de facts desde la conversación (Opción A — determinista)

Mismo dilema que la tarea 3 de Capa 3 (resumen semántico): un LLM
decidiendo qué vale la pena recordar de la charla cruza la frontera
que venimos cuidando. Para v1: patrones regex explícitos
("siempre...", "de ahora en más...", "mi proyecto se llama...") —
mismo mecanismo ya probado que detecta `undo`. Cobertura acotada pero
predecible; guardar vía LLM (Opción B, no implementada) queda anotado
para cuando se decida cruzar esa frontera en general, junto con la
tarea 3 de Capa 3 — es la misma decisión de fondo, tiene sentido
resolverlas juntas y no por separado.

### Orden de implementación (esta sección)

1. `consolidate.py` + `agent.py` — conservar turnos conversacionales
   (`entry["kind"]`, `CANNOT_DO_THIS` registra en vez de cortar)
2. `agent.py` — ventana deslizante reemplaza el contexto de "último
   turno" (mismo gate de pronombre/escritura, contenido nuevo)
3. `agent.py` — `_build_recall_query()`, aplicado siempre (sin gate)
4. Facts automáticos (Opción A, regex) — el más independiente de los
   cuatro, se puede hacer en cualquier momento

## Reportes de inconsistencia (memoria vs. filesystem real)

`content.py` guarda qué CREE la memoria que tiene cada archivo (su
cadena de hashes) — pero nada garantiza que coincida con la realidad:
alguien puede editar/borrar un archivo por fuera del agente (a mano,
otro proceso), y la memoria queda desactualizada sin que nadie se
entere hasta que ya es tarde.

### Alcance: solo archivos, no memoria conversacional

Esto valida específicamente lo que `content.py` trackea (archivos con
hash) contra el filesystem real — no toca episodios, facts, ni turnos
conversacionales. Es determinista, sin LLM, mismo espíritu que el GC
de Capa 3.

### `soma/memory/reportes.py` — nuevo módulo, nueva carpeta en el árbol

```
data/memory/
├── ... (episodes/, skills/, facts/, content/, _buffer/)
└── reportes/
    └── index.json   ← {path: {tipo, detectado_en, detalle}}
```

Tres tipos de inconsistencia:
- `borrado_externo` — memoria dice vivo, no existe en disco
- `aparecio_externo` — memoria dice borrado, existe en disco
- `contenido_diferente` — existe, pero el hash real no coincide con
  el último que la memoria registró (se editó por fuera del agente)

**Se autoresuelve**: si en un chequeo posterior el path vuelve a estar
consistente, el reporte se borra solo — sin esto, quedarían reportes
viejos colgados para siempre, y alguien tendría que "descartarlos" a
mano.

### Una sola función de chequeo, dos frecuencias de uso

`reportes.check_path(path)` es la pieza compartida — chequea UN path
puntual, guarda o resuelve el reporte según corresponda. La reusan:

1. **`sleep.py` (Capa 3, diario)** — `check_all_tracked()` recorre
   TODOS los paths que `content.py` trackea, llamando a `check_path()`
   por cada uno. Cubre todo lo que nadie tocó recientemente.
2. **`agent.py` (en vivo, cada turno)** — chequea solo el/los paths
   relevantes a ESE turno, bajo dos criterios (heurística, no
   perfecta):
   - **Tocado**: aparece en `files_created`/`modified`/`deleted` de
     este turno.
   - **Mencionado**: el nombre del archivo aparece en el pedido o en
     el comando, aunque no haya diff (ej. una lectura pura con `cat`).
     El costo de un falso positivo acá es bajo (un aviso de más, no
     una acción rota), así que la heurística floja es aceptable.

   Si `check_path()` encuentra algo, se suma a la respuesta natural
   del turno — el usuario lo ve en el momento en que está trabajando
   con ese archivo, no como una lista separada que tiene que ir a
   revisar aparte. El chequeo en vivo es MÁS oportuno que esperar el
   barrido diario, pero no lo reemplaza: un archivo que nadie
   menciona ni toca solo se detecta en el barrido de `sleep.py`.

### Reporta, no corrige sola

Mismo principio que el resto de Capa 3: esto **propone** información,
no actúa. Si la memoria y el disco no coinciden, es una señal de que
pasó algo raro — corregir el hash guardado automáticamente estaría
tapando esa señal en vez de mostrarla. El usuario decide qué hacer.

## Integración con `agent.py`

Un solo punto de inyección, sin alterar el resto del loop:

```python
# antes de: command = llm.call_llm(prompt_for_llm)
recall_context = memory.recall.search(user_input)
if recall_context:
    prompt_for_llm = memory.inject.build_context(user_input, recall_context)
```

## Orden de implementación

1. ✅ Este documento
2. ✅ `store.py` — guardar/cargar episodios, skills, facts
3. ✅ `recall.py` — grep/find sobre lo que `store.py` escribe
4. ✅ `buffer.py` — Capa 1, apéndice barato por comando
5. ✅ `consolidate.py` — Capa 2, filtra el buffer y arma episodios reales
6. ✅ `sleep.py` — stub de Capa 3 (interfaz lista, tareas 1-2 sin
   implementar, tarea 3 explícitamente fuera de alcance hasta decisión)
7. ✅ Hook en `agent.py` (buffer por turno + `maybe_consolidate` +
   `invalidate_last` en el flujo de undo) — probado en entorno real
8. ✅ `inject.py` — recall antes de generar; bug de facts empatados
   encontrado y corregido durante la propia evaluación
9. ✅ 15 preguntas-recuerdo + `LEARNINGS_R2N1.md` — 14/15 (93%),
   reproducido en docker real