"""Cerebro: conversación con Gemini con uso automático de herramientas."""
import logging
import re
import threading

from google import genai
from google.genai import types

from . import config, db, herramientas, persona
from .estado import estado

log = logging.getLogger("atlas.cerebro")

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MAX_TURNOS = 30  # se reinicia la conversación corta; la memoria larga queda en la base de datos


def contexto() -> str:
    """Fecha y hora, más pendientes urgentes, para que el asistente sea proactivo."""
    a = db.ahora()
    hoy = a.strftime("%Y-%m-%d")
    partes = [f"Ahora: {DIAS[a.weekday()]} {a.strftime('%Y-%m-%d %H:%M')}"]
    vencidas = db.consultar("SELECT count(*) AS n FROM tareas WHERE estado='pendiente' AND fecha_limite IS NOT NULL "
                            "AND substr(fecha_limite,1,10) < ?", (hoy,))[0]["n"]
    para_hoy = db.consultar("SELECT count(*) AS n FROM tareas WHERE estado='pendiente' AND substr(fecha_limite,1,10)=?",
                            (hoy,))[0]["n"]
    recs = db.consultar("SELECT count(*) AS n FROM recordatorios WHERE activo=1 AND substr(cuando,1,10)=?", (hoy,))[0]["n"]
    if vencidas:
        partes.append(f"tareas vencidas: {vencidas}")
    if para_hoy:
        partes.append(f"tareas para hoy: {para_hoy}")
    if recs:
        partes.append(f"recordatorios hoy: {recs}")
    return "[" + " | ".join(partes) + "]"


class Cerebro:
    def __init__(self):
        if not config.GEMINI_API_KEY:
            raise SystemExit("Falta GEMINI_API_KEY en el archivo .env (ver README, paso 3).")
        self.cliente = genai.Client(api_key=config.GEMINI_API_KEY)
        self.modelo = elegir_modelo(self.cliente, config.GEMINI_MODEL)
        log.info("Modelo de Gemini: %s", self.modelo)
        self._chats: dict[str, object] = {}
        self._turnos: dict[str, int] = {}
        self._lock = threading.Lock()

    def _config(self, canal: str, herramientas_on: bool = True) -> types.GenerateContentConfig:
        extra = {
            "voz": "\nEstás respondiendo por VOZ en la PC: frases cortas, sin símbolos ni listas.",
            "telegram": "\nEstás respondiendo por Telegram en el celular: podés usar listas simples.",
        }.get(canal, "\nEstás respondiendo por escrito en la consola de la PC.")
        return types.GenerateContentConfig(
            system_instruction=persona.instrucciones() + extra,
            tools=herramientas.TODAS if herramientas_on else None,
            temperature=0.6,
        )

    def _chat(self, canal: str):
        if estado.perfil_cambiado:
            self._chats.clear()  # las instrucciones incluyen el perfil: se reconstruyen
            estado.perfil_cambiado = False
        if canal not in self._chats or self._turnos.get(canal, 0) >= MAX_TURNOS:
            self._chats[canal] = self.cliente.chats.create(model=self.modelo, config=self._config(canal))
            self._turnos[canal] = 0
        return self._chats[canal]

    def responder(self, texto: str, canal: str = "telegram", audio: bytes | None = None,
                  mime: str = "audio/ogg") -> str:
        """Responde un mensaje. Si viene audio, primero lo transcribe (más barato que guardar audio en el historial)."""
        if audio:
            try:
                transcripcion = self.transcribir(audio, mime)
            except Exception as e:
                log.exception("Falló la transcripción")
                return f"Disculpe, {config.TRATAMIENTO}, no pude procesar el audio: {_error_legible(e)}"
            if not transcripcion:
                # Por voz suele ser una activación falsa (ruido): mejor quedarse callado.
                return "" if canal == "voz" else "No llegué a entender el audio. ¿Me lo repite?"
            texto = f"{texto}\n{transcripcion}".strip()
            if canal == "voz":
                print(f"Vos (voz): {transcripcion}")
        if not texto.strip():
            return "¿Sí?"
        with self._lock:
            estado.canal_actual = canal
            db.registrar_mensaje(canal, "usuario", texto)
            try:
                r = self._chat(canal).send_message(f"{contexto()} {texto}")
                respuesta = (r.text or "").strip() or "Hecho."
                self._turnos[canal] = self._turnos.get(canal, 0) + 1
            except Exception as e:  # red, cuota, clave inválida...
                log.exception("Falló Gemini")
                self._chats.pop(canal, None)
                respuesta = f"Disculpe, {config.TRATAMIENTO}, tuve un problema al pensar: {_error_legible(e)}"
            finally:
                estado.canal_actual = ""
            db.registrar_mensaje(canal, "asistente", respuesta)
        return respuesta

    def transcribir(self, audio: bytes, mime: str = "audio/wav") -> str:
        """Transcribe un audio en español, palabra por palabra."""
        r = self.cliente.models.generate_content(
            model=self.modelo,
            contents=["Transcribí este audio en español, textual, sin comentarios ni comillas. "
                      "Si no hay voz entendible, respondé exactamente: (vacío)",
                      types.Part.from_bytes(data=audio, mime_type=mime)])
        texto = (r.text or "").strip()
        return "" if texto.lower().strip("(). ") in ("vacío", "vacio", "") else texto

    def generar(self, instruccion: str, herramientas_on: bool = True) -> str:
        """Un pedido aislado (por ejemplo, el aviso de la mañana)."""
        r = self.cliente.models.generate_content(
            model=self.modelo,
            contents=f"{contexto()} {instruccion}",
            config=self._config("telegram", herramientas_on))
        return (r.text or "").strip()


PREFERIDOS = ("gemini-flash-latest",)
EXCLUIR = ("lite", "image", "tts", "live", "audio", "embedding", "thinking", "learnlm", "robotics", "computer")


def elegir_modelo(cliente, preferido: str = "") -> str:
    """Elige un modelo de Gemini que exista para esta clave.

    Google retira modelos cada tanto (por ejemplo gemini-2.5-flash): si el configurado ya no está,
    se usa el alias "gemini-flash-latest" o el Flash estable más nuevo disponible.
    """
    try:
        nombres = []
        for m in cliente.models.list():
            acciones = getattr(m, "supported_actions", None) or []
            if acciones and "generateContent" not in acciones:
                continue
            nombres.append((m.name or "").removeprefix("models/"))
    except Exception:
        log.warning("No pude listar los modelos de Gemini", exc_info=True)
        return preferido or PREFERIDOS[0]
    if preferido and preferido in nombres:
        return preferido
    if preferido:
        log.warning("El modelo '%s' no está disponible; elijo otro automáticamente.", preferido)
    for p in PREFERIDOS:
        if p in nombres:
            return p

    def version(n: str) -> float:
        m = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        return float(m.group(1)) if m else 0.0

    flash = [n for n in nombres if "flash" in n and not any(x in n for x in EXCLUIR)]
    estables = [n for n in flash if "preview" not in n and "exp" not in n]
    for grupo in (estables, flash):
        if grupo:
            return sorted(grupo, key=lambda n: (version(n), -len(n)), reverse=True)[0]
    return nombres[0] if nombres else (preferido or PREFERIDOS[0])


def _error_legible(e: Exception) -> str:
    t = str(e)
    if "API_KEY_INVALID" in t or "API key not valid" in t:
        return "la clave de Gemini no es válida. Revisá GEMINI_API_KEY en el archivo .env."
    if "RESOURCE_EXHAUSTED" in t or "429" in t:
        return "llegamos al límite de uso de Gemini. Probá en un rato."
    if "404" in t and "models/" in t:
        return "el modelo de Gemini no existe. Dejá GEMINI_MODEL vacío en .env para elegirlo solo."
    if "getaddrinfo" in t or "ConnectError" in t or "timed out" in t.lower():
        return "no hay conexión a internet."
    return t[:200]
