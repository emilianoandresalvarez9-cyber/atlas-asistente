"""Arranque: python -m atlas"""
import logging
import sys
import threading

from . import config


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    from .avisos import Avisos
    from .cerebro import Cerebro
    from . import telegram_bot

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
    else:
        print("ℹ  Telegram no configurado (TELEGRAM_BOT_TOKEN vacío): solo PC.")

    if voz_activa:
        from .voz import Oido
        threading.Thread(target=Oido(cerebro).ejecutar, daemon=True, name="voz").start()

    print(f"{config.NOMBRE} listo. También podés escribirle acá (salir con Ctrl+C).")
    try:
        while True:
            texto = input("Vos: ").strip()
            if texto:
                print(f"{config.NOMBRE}: {cerebro.responder(texto, 'consola')}")
    except (KeyboardInterrupt, EOFError):
        print(f"\nHasta luego, {config.TRATAMIENTO}.")


if __name__ == "__main__":
    main()
