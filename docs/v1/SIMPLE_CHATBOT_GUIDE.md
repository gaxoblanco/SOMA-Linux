# 🤖 CHATBOT SIMPLE - GUÍA DE USO

---

## 🎯 QUÉ ES

Un chatbot simple que ejecuta comandos Linux en **tiempo real**. Tú controlas todo, sin testing automático.

---

## 🚀 SETUP (2 TERMINALES)

### Terminal 1: OLLAMA (dejar corriendo)

```bash
ollama serve
```

Déjalo corriendo para que el chatbot pueda usar el modelo.

### Terminal 2: CHATBOT

```bash
docker-compose run -it soma-linux python simple_chatbot.py
```

### Terminal 3: Para navegar por los archivos de Linux (opcional)
Por defecto los archivos se van a guardar en /app/workspace/

```bash
docker-compose exec soma-linux bash
```


Verás:

```
================================================================================
🤖 CHATBOT LINUX - SIMPLE
================================================================================

Soy un chatbot que ejecuta comandos Linux en tiempo real.

TODO se guarda en: /app/workspace/

Ejemplos de qué puedes pedir:
  • crea un archivo test.txt
  • crea test.txt con contenido hola
  • lista los archivos
  • borra test.txt

================================================================================

>
```

---

## 📱 FLUJO DE USO

### Paso 1: Escribes comando (natural)

```
> crea un archivo test.txt
```

### Paso 2: Agente genera comando bash

```
🔄 Generando comando...
🔧 Comando: touch /app/workspace/test.txt
⏳ Ejecutando...

✅ Éxito
```

### Paso 3: Ves resultado

```
📋 Resultado:
(vacío si todo bien)

>
```

### Paso 4: Verifica en otra terminal (TERMINAL 3)

```bash
# Terminal 3 (nueva)
docker-compose exec soma-linux bash

# Dentro del contenedor
cd /app/workspace
ls -la

# Resultado:
# -rw-r--r-- 1 root root    0 Jul 28 20:20 test.txt
```

---

## 📋 EJEMPLOS PRÁCTICOS

### CREAR ARCHIVOS

```
> crea un archivo test.txt
✅ Éxito

> crea config.json con contenido {"app": "soma"}
✅ Éxito

> crea data.txt con contenido hola mundo
✅ Éxito
```

### CREAR DIRECTORIOS

```
> crea un directorio proyecto
✅ Éxito

> crea un directorio proyecto/src
✅ Éxito
```

### LISTAR

```
> lista los archivos
✅ Éxito

📋 Resultado:
total 12
drwxr-xr-x 2 root root 4096 Jul 28 20:20 .
drwxr-xr-x 1 root root 4096 Jul 28 20:20 ..
-rw-r--r-- 1 root root    0 Jul 28 20:20 test.txt

> muestra el contenido de test.txt
✅ Éxito

📋 Resultado:
hola mundo
```

### BORRAR

```
> borra test.txt
✅ Éxito

> verifica que el archivo no existe
✅ Éxito

📋 Resultado:
ls: cannot access '/app/workspace/test.txt': No such file or directory
```

---

## 🔍 VERIFICAR EN OTRA TERMINAL

### Abrir Terminal 3

```bash
docker-compose exec soma-linux bash
```

### Navegar y ver archivos

```bash
cd /app/workspace
ls -la          # Ver listado
cat test.txt    # Ver contenido
```

### Modificar directamente (opcional)

```bash
# Puedes crear/borrar desde bash también
touch nuevarchivo.txt
rm test.txt
```

---

## 📊 FLUJO COMPLETO (3 TERMINALES)

```
TERMINAL 1 (OLLAMA):
  ollama serve
  
TERMINAL 2 (CHATBOT):
  > crea archivo1.txt
  ✅ Éxito
  
  > crea archivo2.txt
  ✅ Éxito
  
  > lista los archivos
  ✅ Éxito
  [muestra 2 archivos]

TERMINAL 3 (VERIFICACIÓN):
  cd /app/workspace
  ls -la
  
  # VES:
  archivo1.txt
  archivo2.txt
  
  # Puedes verificar manually
  cat archivo1.txt
  
TERMINAL 2 (CONTINUAR):
  > borra archivo1.txt
  ✅ Éxito
  
TERMINAL 3 (VER CAMBIO):
  ls -la
  
  # Ahora solo:
  archivo2.txt
```

---

## ✨ CARACTERÍSTICAS

✅ **Sin testing automático** - Tú decides qué verificar  
✅ **Sin scoring** - No calcula métricas  
✅ **Sin verificación automática** - Confía en el resultado  
✅ **Simple** - Solo: interpreta → ejecuta → muestra  
✅ **Interactivo** - Feedback inmediato  
✅ **Verificable** - Puedes ver archivos reales  

---

## 🔧 CÓMO FUNCIONA

```
TÚ ESCRIBES (Natural):
  "crea un archivo test.txt"
    ↓
OLLAMA INTERPRETA (LLM):
  "Esto es: touch /app/workspace/test.txt"
    ↓
SE EJECUTA (Bash):
  Corre el comando en /app/workspace/
    ↓
TÚ VES RESULTADO:
  ✅ Éxito
    ↓
TÚ VERIFICAS (en Terminal 3):
  docker-compose exec soma-linux bash
  ls -la /app/workspace/
```

---

## 🎯 VENTAJAS vs INTERACTIVE_AGENT.py

| Aspecto | Simple Chatbot | Interactive Agent |
|---|---|---|
| Setup | Super simple | Más código |
| Testing | Manual | Automático |
| Verificación | Tú lo haces | Agente verifica |
| Control | Total | Parcial |
| Complejidad | Mínima | Más |
| Para | Testing rápido | Validación formal |

---

## 📋 EJEMPLOS PASO A PASO

### Ejemplo 1: Crear y Verificar

**Terminal 2:**
```
> crea datos.txt
✅ Éxito
```

**Terminal 3:**
```
ls -la /app/workspace/datos.txt
# -rw-r--r-- 1 root root 0 Jul 28 20:20 datos.txt
```

✅ Confirmado: Archivo existe

---

### Ejemplo 2: Contenido

**Terminal 2:**
```
> crea config.json con contenido {"name": "test"}
✅ Éxito
```

**Terminal 3:**
```
cat /app/workspace/config.json
# {"name": "test"}
```

✅ Confirmado: Contenido correcto

---

### Ejemplo 3: Borrar y Verificar Falta

**Terminal 2:**
```
> borra config.json
✅ Éxito
```

**Terminal 3:**
```
ls /app/workspace/config.json
# ls: cannot access: No such file or directory
```

✅ Confirmado: Archivo borrado

---

## 🚫 SI ALGO FALLA

### Chatbot No Responde

```
❌ No pude generar un comando para esa solicitud.
```

**Solución:** Pide algo más específico

```
❌ "haz algo con archivos"
✅ "crea un archivo test.txt"
```

### Error: "OLLAMA not available"

**Solución:** Verificar Terminal 1

```bash
# Terminal 1
ollama serve

# Si error, reinstalar:
ollama pull mistral
```

### Comando da error pero agente dice OK

```
⚠️  Exit code: 1
```

**Solución:** Ver el resultado exacto

```
📋 Resultado:
mkdir: cannot create directory...
```

---

## 💡 TIPS

### Tip 1: Sé Específico

```
❌ "crea un archivo"
✅ "crea test.txt"
```

### Tip 2: Verifica Siempre

```
Terminal 2: > crea test.txt
Terminal 3: ls /app/workspace/test.txt
```

### Tip 3: Usa Contenido Simple

```
❌ JSON complejo
✅ "contenido hola"
```

### Tip 4: Limpia Después

```
> borra todos los archivos que creé
✅ Éxito

Terminal 3: ls (vacío)
```

---

## 📚 COMANDOS ÚTILES

```bash
# Terminal 3 - Ver workspace
docker-compose exec soma-linux bash
cd /app/workspace

# Ver archivos
ls -la

# Ver contenido
cat test.txt

# Crear manual (para probar si agente se confunde)
touch manual.txt

# Borrar manual
rm manual.txt

# Ver diferencias
# Crea algo con agente, verifica con ls
```

---

## ✅ RESUMEN

```
OBJETIVO:
  Chatbot simple que ejecuta comandos Linux

COMANDO:
  docker-compose run -it soma-linux python simple_chatbot.py

VERIFICACIÓN:
  Haces en otra terminal con bash interactivo

FLUJO:
  Terminal 1: ollama serve
  Terminal 2: chatbot
  Terminal 3: bash interactivo para verificar

USO:
  1. Escribe solicitud (lenguaje natural)
  2. Agente genera comando
  3. Se ejecuta automáticamente
  4. Tú verificas en Terminal 3

¡SIN TESTING, SIN SCORING, SOLO CONTROL MANUAL!
```

---

**¡A jugar!** 🚀
