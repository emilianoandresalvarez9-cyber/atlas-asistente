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


def enviar(texto: str) -> None:
    """Envía un mensaje al usuario (se puede llamar desde cualquier hilo)."""
    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID):
        return
    datos = urllib.parse.urlencode({"chat_id": config.TELEGRAM_CHAT_ID, "text": texto[:4000]}).encode()
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        with urllib.request.urlopen(url, datos, timeout=15) as r:
            json.load(r)
    except Exception:
        log.exception("No pude enviar el mensaje a Telegram")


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
            await update.message.reply_text(f"A sus órdenes, {config.TRATAMIENTO}. Soy {config.NOMBRE}.")

    async def mensaje(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not _autorizado(update):
            return  # ignora a cualquier otra persona
        await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
        audio, mime = None, "audio/ogg"
        if update.message.voice or update.message.audio:
            archivo = await (update.message.voice or update.message.audio).get_file()
            audio = bytes(await archivo.download_as_bytearray())
            if update.message.audio and update.message.audio.mime_type:
                mime = update.message.audio.mime_type
        texto = update.message.text or update.message.caption or ""
        respuesta = await asyncio.to_thread(cerebro.responder, texto, "telegram", audio, mime)
        await update.message.reply_text(respuesta)

    app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT | filters.VOICE | filters.AUDIO, mensaje))
    log.info("Bot de Telegram escuchando.")
    app.run_polling(stop_signals=None, close_loop=False)
