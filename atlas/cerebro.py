"""Cerebro: conversación con Gemini con uso automático de herramientas."""
import threading

from google import genai
from google.genai import types

from . import config, db, herramientas, persona

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MAX_TURNOS = 30  # se reinicia la conversación corta; la memoria larga queda en la base de datos


class Cerebro:
    def __init__(self):
        if not config.GEMINI_API_KEY:
            raise SystemExit("Falta GEMINI_API_KEY en el archivo .env (ver README).")
        self.cliente = genai.Client(api_key=config.GEMINI_API_KEY)
        self._chats: dict[str, object] = {}
        self._turnos: dict[str, int] = {}
        self._lock = threading.Lock()

    def _config(self, canal: str) -> types.GenerateContentConfig:
        extra = ("\nEstás respondiendo por VOZ en la PC: frases cortas, sin símbolos."
                 if canal == "voz" else "\nEstás respondiendo por Telegram en el celular.")
        return types.GenerateContentConfig(
            system_instruction=persona.instrucciones() + extra,
            tools=herramientas.TODAS,
            temperature=0.6,
        )

    def _chat(self, canal: str):
        if canal not in self._chats or self._turnos.get(canal, 0) >= MAX_TURNOS:
            self._chats[canal] = self.cliente.chats.create(model=config.GEMINI_MODEL, config=self._config(canal))
            self._turnos[canal] = 0
        return self._chats[canal]

    @staticmethod
    def _contexto() -> str:
        a = db.ahora()
        return f"[Ahora: {DIAS[a.weekday()]} {a.strftime('%Y-%m-%d %H:%M')}]"

    def responder(self, texto: str, canal: str = "telegram", audio: bytes | None = None,
                  mime: str = "audio/ogg") -> str:
        """Envía un mensaje (texto y/o audio) y devuelve la respuesta del asistente."""
        partes: list = [f"{self._contexto()} {texto}".strip()]
        if audio:
            partes.append(types.Part.from_bytes(data=audio, mime_type=mime))
            if not texto:
                partes[0] += " (El usuario mandó un audio: escuchalo y respondé o actuá según lo que dice.)"
        with self._lock:
            db.registrar_mensaje(canal, "usuario", texto or "[audio]")
            try:
                r = self._chat(canal).send_message(partes)
                respuesta = (r.text or "").strip() or "Hecho."
            except Exception as e:  # red, cuota, etc.
                self._chats.pop(canal, None)
                respuesta = f"Disculpe, {config.TRATAMIENTO}, tuve un problema al pensar: {e}"
            self._turnos[canal] = self._turnos.get(canal, 0) + 1
            db.registrar_mensaje(canal, "asistente", respuesta)
        return respuesta

    def transcribir(self, audio: bytes, mime: str = "audio/wav") -> str:
        """Transcribe un audio en español, palabra por palabra."""
        r = self.cliente.models.generate_content(
            model=config.GEMINI_MODEL,
            contents=["Transcribí este audio en español, textual, sin comentarios. "
                      "Si no se entiende nada, devolvé vacío.",
                      types.Part.from_bytes(data=audio, mime_type=mime)])
        return (r.text or "").strip()

    def generar(self, instruccion: str) -> str:
        """Un pedido aislado (por ejemplo, el aviso de la mañana) con acceso a las herramientas."""
        r = self.cliente.models.generate_content(
            model=config.GEMINI_MODEL,
            contents=f"{self._contexto()} {instruccion}",
            config=self._config("telegram"))
        return (r.text or "").strip()
