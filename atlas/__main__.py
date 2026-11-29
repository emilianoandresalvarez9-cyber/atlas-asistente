"""Arranque: python -m atlas  (opciones: --sin-voz)"""
import logging
import socket
import sys
import threading

from . import config

PUERTO_UNICO = 47821  # evita que queden dos Atlas abiertos (se duplicarían recordatorios y Telegram)


def _instancia_unica() -> socket.socket | None:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", PUERTO_UNICO))
    except OSError:
        return None
    s.listen(1)
    return s


class _FormatoCorto(logging.Formatter):
    def format(self, record):
        copia = logging.makeLogRecord(record.__dict__)
        copia.exc_info = copia.exc_text = None
        return super().format(copia) + ("  (detalle en data\\atlas.log)" if record.exc_info else "")


def main():
    # Archivo: todo el detalle. Pantalla: solo avisos importantes, sin el rastro técnico.
    archivo = logging.FileHandler(config.DATA / "atlas.log", encoding="utf-8")
    archivo.setFormatter(logging.Formatter("%(asctime)s %(name)s %(levelname)s: %(message)s"))
    pantalla = logging.StreamHandler()
    pantalla.setLevel(logging.WARNING)
    pantalla.setFormatter(_FormatoCorto("%(asctime)s %(message)s", datefmt="%H:%M"))
    logging.basicConfig(level=logging.INFO, handlers=[archivo, pantalla])
    for ruidoso in ("httpx", "httpx2", "httpcore", "telegram", "apscheduler", "google_genai", "googleapiclient"):
        logging.getLogger(ruidoso).setLevel(logging.WARNING)

    candado = _instancia_unica()
    if not candado:
        print(f"{config.NOMBRE} ya está abierto en esta computadora. Cerrá la otra ventana primero.")
        return

    if not (config.RAIZ / ".env").exists():
        print("No encontré el archivo .env. Corré instalar.bat o copiá .env.example como .env.")
        return

    from . import telegram_bot
    from .avisos import Avisos
    from .cerebro import Cerebro
    cerebro = Cerebro()
    voz_activa = config.VOZ_PC and "--sin-voz" not in sys.argv

    def notificar(texto: str):
        print(f"\n🔔 {texto}\n")
        telegram_bot.enviar(texto)
        if voz_activa:
            from .voz import hablar
            threading.Thread(target=hablar, args=(texto,), daemon=True).start()

    Avisos(cerebro, notificar).iniciar()

    if config.TELEGRAM_BOT_TOKEN:
        threading.Thread(target=telegram_bot.ejecutar, args=(cerebro,), daemon=True, name="telegram").start()
        if not config.TELEGRAM_CHAT_ID:
            print("ℹ  Mandale /start a tu bot en Telegram para conocer tu TELEGRAM_CHAT_ID.")
    else:
        print("ℹ  Telegram no configurado (TELEGRAM_BOT_TOKEN vacío): solo PC.")

    if voz_activa:
        from .voz import Oido
        threading.Thread(target=Oido(cerebro).ejecutar, daemon=True, name="voz").start()

    print(f"{config.NOMBRE} listo. También podés escribirle acá (salir con Ctrl+C).")
    try:
        while True:
            texto = input("Vos: ").strip()
            if texto.lower() in ("salir", "exit", "quit"):
                break
            if texto:
                print(f"{config.NOMBRE}: {cerebro.responder(texto, 'consola')}")
    except EOFError:  # sin consola (por ejemplo, iniciado en segundo plano): sigue funcionando
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
    except KeyboardInterrupt:
        pass
    print(f"\nHasta luego, {config.TRATAMIENTO}.")


if __name__ == "__main__":
    main()
