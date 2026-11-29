"""Canal del celular: bot privado de Telegram (texto y notas de voz)."""
import asyncio
import json
import logging
import urllib.parse
import urllib.request

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from . import config

log = logging.getLogger("atlas.telegram")


LIMITE = 4000  # Telegram corta en 4096 caracteres


def partir(texto: str, limite: int = LIMITE) -> list[str]:
    """Divide un texto largo en trozos aceptados por Telegram, cortando en saltos de línea si se puede."""
    texto = texto.strip() or "…"
    trozos = []
    while len(texto) > limite:
        corte = texto.rfind("\n", 0, limite)
        if corte < limite // 2:
            corte = texto.rfind(" ", 0, limite)
        if corte <= 0:
            corte = limite
        trozos.append(texto[:corte].rstrip())
        texto = texto[corte:].lstrip()
    trozos.append(texto)
    return trozos


def enviar(texto: str) -> bool:
    """Envía un mensaje al usuario (se puede llamar desde cualquier hilo). Devuelve True si salió."""
    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID):
        return False
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
    ok = True
    for trozo in partir(texto):
        datos = urllib.parse.urlencode({"chat_id": config.TELEGRAM_CHAT_ID, "text": trozo}).encode()
        for intento in range(3):
            try:
                with urllib.request.urlopen(url, datos, timeout=15) as r:
                    json.load(r)
                break
            except Exception:
                if intento == 2:
                    log.exception("No pude enviar el mensaje a Telegram")
                    ok = False
    return ok


async def _responder_largo(update: Update, texto: str):
    for trozo in partir(texto):
        await update.message.reply_text(trozo)


def _autorizado(update: Update) -> bool:
    return bool(config.TELEGRAM_CHAT_ID) and str(update.effective_chat.id) == config.TELEGRAM_CHAT_ID


def ejecutar(cerebro) -> None:
    """Corre el bot (bloquea). Pensado para un hilo aparte."""
    asyncio.set_event_loop(asyncio.new_event_loop())

    async def start(update: Update, _: ContextTypes.DEFAULT_TYPE):
        if not config.TELEGRAM_CHAT_ID:
            await update.message.reply_text(
                f"Hola. Tu id es {update.effective_chat.id}. Ponelo en TELEGRAM_CHAT_ID del archivo .env "
                "y reiniciá el asistente.")
        elif _autorizado(update):
            await update.message.reply_text(
                f"A sus órdenes, {config.TRATAMIENTO}. Soy {config.NOMBRE}. Escribime o mandame notas de voz.\n"
                "/hoy resumen del día · /tareas pendientes · /recordatorios activos")

    async def comando(update: Update, context: ContextTypes.DEFAULT_TYPE, pedido: str):
        if not _autorizado(update):
            return
        await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
        await _responder_largo(update, await asyncio.to_thread(cerebro.responder, pedido, "telegram"))

    async def hoy(update, context):
        await comando(update, context, "Dame el resumen de hoy: agenda, tareas pendientes, recordatorios y entrenamiento.")

    async def tareas(update, context):
        await comando(update, context, "Listame mis tareas pendientes ordenadas por prioridad.")

    async def recordatorios(update, context):
        await comando(update, context, "Listame mis recordatorios activos.")

    async def mensaje(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not _autorizado(update):
            return  # ignora a cualquier otra persona
        await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
        audio, mime = None, "audio/ogg"
        try:
            if update.message.voice or update.message.audio:
                adjunto = update.message.voice or update.message.audio
                if (adjunto.file_size or 0) > 20 * 1024 * 1024:
                    await update.message.reply_text("El audio es muy largo (máximo 20 MB).")
                    return
                archivo = await adjunto.get_file()
                audio = bytes(await archivo.download_as_bytearray())
                if adjunto.mime_type:
                    mime = adjunto.mime_type
            texto = update.message.text or update.message.caption or ""
            respuesta = await asyncio.to_thread(cerebro.responder, texto, "telegram", audio, mime)
        except Exception:
            log.exception("Error atendiendo un mensaje de Telegram")
            respuesta = "Tuve un problema con ese mensaje. ¿Lo probás de nuevo?"
        await _responder_largo(update, respuesta)

    app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("hoy", hoy))
    app.add_handler(CommandHandler("tareas", tareas))
    app.add_handler(CommandHandler("recordatorios", recordatorios))
    app.add_handler(MessageHandler((filters.TEXT & ~filters.COMMAND) | filters.VOICE | filters.AUDIO, mensaje))
    log.info("Bot de Telegram escuchando.")
    app.run_polling(stop_signals=None, close_loop=False)
