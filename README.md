# Atlas · tu asistente personal por voz

Atlas vive en tu computadora, te escucha cuando decís **"Atlas"**, te responde hablando, y te acompaña en el celular por Telegram.

**Qué hace**
- 🏋️ **Gimnasio:** registra tus series hablando ("Atlas, hice 3 de 8 en banca con 80"), calcula tu 1RM estimado, detecta récords, guarda tus rutinas y te sugiere cuánto subir según tu historial.
- ✅ **Tareas y proyectos:** crea, prioriza y completa tareas, agrupadas por proyecto.
- ⏰ **Recordatorios:** puntuales o repetidos (diario, semanal, días laborables). Te llegan al celular y te los dice en voz alta en la PC.
- 📝 **Notas y modo escucha:** "Atlas, anotá que…" o "Atlas, modo escucha": transcribe todo lo que decís hasta "fin del dictado" y guarda la transcripción y un resumen.
- 📅 **Google Calendar:** lee tu agenda y crea eventos.
- ☀️ **Avisos diarios:** resumen de la mañana, control de la tarde y cierre de la noche, en los horarios que elijas.
- 🧠 **Memoria:** recuerda datos tuyos (peso, objetivos, lesiones, días de entrenamiento). Todo se guarda en `data/atlas.db`, en tu PC.

---

## Instalación (Windows, unos 15 minutos)

### 1. Descargar
En GitHub: botón verde **Code → Download ZIP**, y descomprimilo en una carpeta, por ejemplo `Documentos\atlas`.
(O con Git: `git clone https://github.com/emilianoandresalvarez9-cyber/atlas-asistente`.)

### 2. Instalar
Doble clic en **`instalar.bat`**. Instala Python si falta, las librerías y el modelo de voz. Al final abre el archivo `.env` en el Bloc de notas.

### 3. Clave de Gemini (obligatoria)
1. Entrá a https://aistudio.google.com/apikey con tu cuenta de Google.
2. **Create API key** y copiala.
3. Pegala en `.env` después de `GEMINI_API_KEY=` y guardá.

> 🔒 La clave queda solo en tu PC. No la pegues en chats ni la subas a GitHub (el archivo `.env` ya está excluido).
> 💲 La suscripción Gemini Pro de la app no incluye la API, pero el plan gratuito de AI Studio alcanza para uso personal. Si lo superás, el costo es de pocos dólares al mes.

Ya podés probar: doble clic en **`iniciar.bat`**, decí "Atlas" y hablale, o escribile en la ventana.

### 4. Celular con Telegram (recomendado)
1. En Telegram buscá **@BotFather**, mandale `/newbot`, elegí un nombre (ej. "Atlas") y un usuario terminado en `bot`.
2. Copiá el token que te da y pegalo en `.env` en `TELEGRAM_BOT_TOKEN=`.
3. Reiniciá Atlas, abrí tu bot en Telegram y mandale `/start`. Te responde con tu id.
4. Pegá ese número en `TELEGRAM_CHAT_ID=` y reiniciá Atlas. Desde ahí solo te responde a vos.

Ahora podés mandarle texto o **notas de voz** desde cualquier lado, y te llegan los recordatorios y avisos con notificación. Atajos: `/hoy` (resumen del día), `/tareas` y `/recordatorios`.
> El celular funciona mientras la PC esté prendida con Atlas abierto.

### 5. Google Calendar (opcional)
1. Entrá a https://console.cloud.google.com/ y creá un proyecto (ej. "Atlas").
2. **APIs y servicios → Biblioteca**: buscá **Google Calendar API** y activala.
3. **APIs y servicios → Pantalla de consentimiento de OAuth**: tipo *Externo*, completá nombre y tu correo, y en *Usuarios de prueba* agregá tu propio correo.
4. **Credenciales → Crear credenciales → ID de cliente de OAuth → App de escritorio**. Descargá el JSON, renombralo a **`credentials.json`** y ponelo en la carpeta de Atlas.
5. En la carpeta de Atlas, abrí una terminal y corré:
   ```
   .venv\Scripts\python.exe -m atlas.conectar_calendario
   ```
   Se abre el navegador, autorizás, y listo (queda guardado en `token.json`). Google va a mostrar "Google no verificó esta app": tocá **Configuración avanzada → Ir a Atlas**, es tu propia app.
6. Importante: en **Pantalla de consentimiento de OAuth** tocá **Publicar app**. Si queda "En prueba", Google corta el permiso cada 7 días y hay que repetir el paso 5.

### 6. Revisar que todo esté bien
En la carpeta de Atlas, abrí una terminal y corré `.venv\Scripts\python.exe -m atlas.diagnostico`. Te dice qué está bien y qué falta (clave, Telegram, micrófono, Calendar). El instalador lo corre solo al final.

### 7. Que arranque solo con Windows (opcional)
Clic derecho en **`inicio-automatico.ps1` → Ejecutar con PowerShell**.

---

## Cómo hablarle

| Decís | Atlas hace |
|---|---|
| "Atlas, ¿qué tengo hoy?" | Lee agenda, tareas y recordatorios |
| "Atlas, recordame mañana a las 8 llamar al contador" | Crea el recordatorio |
| "Atlas, todos los días a las 9 recordame tomar creatina" | Recordatorio diario |
| "Atlas, hice press banca 3 series de 8 con 80 kilos" | Registra las series |
| "Atlas, ¿cuánto debería meter hoy en sentadilla?" | Mira tu historial y sugiere |
| "Atlas, guardá mi rutina de lunes: …" | Guarda la rutina |
| "Atlas, nueva tarea para el proyecto Alverde: revisar fotos, prioridad alta" | Crea la tarea |
| "Atlas, anotá que tengo que comprar proteína" | Guarda una nota |
| "Atlas, modo escucha" … "fin del dictado" | Transcribe y resume todo |
| "Atlas, agendame el jueves a las 18 dentista" | Crea el evento en Calendar |
| "Atlas, borrá la última serie, me equivoqué" | Corrige el registro |
| "Atlas, pasá la tarea 4 a prioridad alta para el viernes" | Modifica la tarea |

Después de que responde, te sigue escuchando unos segundos para que sigas la conversación sin repetir "Atlas".

## Ajustes (`.env`)
- `ASISTENTE_NOMBRE`, `PALABRA_ACTIVACION`: cambiar el nombre y la palabra para despertarlo.
- `TRATAMIENTO`: cómo te llama ("señor", "jefe", tu nombre).
- `VOZ`: voz de Edge, por ejemplo `es-AR-TomasNeural`, `es-AR-ElenaNeural`, `es-MX-JorgeNeural`, `es-ES-AlvaroNeural`.
- `AVISO_MANANA`, `AVISO_TARDE`, `AVISO_NOCHE`: horarios (HH:MM, vacío para desactivar).
- `VOZ_PC=0` o `iniciar.bat --sin-voz`: sin micrófono, solo consola y Telegram.
- `GEMINI_MODEL`: modelo de Gemini. Dejalo vacío y Atlas elige solo el mejor disponible (Google retira modelos viejos cada tanto).

## Estructura
```
atlas/
  cerebro.py        conversación con Gemini y uso de herramientas
  persona.py        personalidad
  herramientas.py   tareas, notas, recordatorios, gimnasio, calendario
  avisos.py         recordatorios y avisos de mañana/tarde/noche
  voz.py            palabra de activación, escucha y voz
  telegram_bot.py   canal del celular
  calendario.py     Google Calendar
  db.py             memoria local (SQLite)
  diagnostico.py    revisa la configuración
tests/              pruebas automáticas
```

## Pruebas
`python -m pytest` corre las pruebas automáticas (también corren en GitHub en Windows y Linux con cada cambio).

## Problemas comunes
- **Para ver qué pasó:** el registro completo queda en `data\atlas.log`.
- **Sin internet:** la voz pasa a la voz integrada de Windows y los avisos diarios llegan como resumen básico.
- **"Atlas ya está abierto":** hay otra ventana de Atlas (por ejemplo, la del inicio automático). Se permite una sola para no duplicar recordatorios.
- **No me escucha:** revisá en Windows *Configuración → Privacidad → Micrófono* que las apps de escritorio tengan permiso, y que el micrófono correcto sea el predeterminado.
- **Se activa solo o no se activa:** probá otra `PALABRA_ACTIVACION` con sonido marcado (ej. "atlas", "orión").
- **Error de cuota de Gemini:** llegaste al límite gratuito del día; esperá o activá facturación en AI Studio.
- **El calendario dejó de andar después de una semana:** falta "Publicar app" (paso 5.6). Corré `conectar_calendario` otra vez.
