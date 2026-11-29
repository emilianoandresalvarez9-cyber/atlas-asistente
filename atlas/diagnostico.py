"""Revisa que todo esté bien configurado: python -m atlas.diagnostico"""
import json
import sys
import urllib.request

from . import config

OK, MAL, AVISO = "  [OK] ", "  [X]  ", "  [!]  "


def revisar() -> bool:
    todo_bien = True
    print(f"Diagnóstico de {config.NOMBRE}")

    v = sys.version_info
    print((OK if (3, 10) <= v[:2] <= (3, 13) else AVISO) + f"Python {v.major}.{v.minor}")

    if not config.GEMINI_API_KEY:
        print(MAL + "Falta GEMINI_API_KEY en .env (README, paso 3).")
        todo_bien = False
    else:
        try:
            from google import genai
            from .cerebro import elegir_modelo
            cliente = genai.Client(api_key=config.GEMINI_API_KEY)  # hay que guardarlo: si no, se cierra
            modelo = elegir_modelo(cliente, config.GEMINI_MODEL)
            r = cliente.models.generate_content(model=modelo, contents="Respondé solo: ok")
            print(OK + f"Gemini responde ({modelo}): {(r.text or '').strip()[:20]}")
        except Exception as e:
            from .cerebro import _error_legible
            print(MAL + f"Gemini no responde: {_error_legible(e)}")
            todo_bien = False

    if config.TELEGRAM_BOT_TOKEN:
        try:
            url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/getMe"
            with urllib.request.urlopen(url, timeout=10) as r:
                bot = json.load(r)["result"]["username"]
            print(OK + f"Telegram: bot @{bot}")
            if not config.TELEGRAM_CHAT_ID:
                print(AVISO + "Falta TELEGRAM_CHAT_ID: mandale /start al bot con Atlas abierto (README, paso 4).")
        except Exception:
            print(MAL + "El token de Telegram no funciona. Revisá TELEGRAM_BOT_TOKEN.")
            todo_bien = False
    else:
        print(AVISO + "Telegram sin configurar (opcional).")

    if config.VOZ_PC:
        modelo = next((p for p in config.MODELOS.glob("vosk-model-*") if p.is_dir()), None)
        print((OK + f"Modelo de voz: {modelo.name}") if modelo else (MAL + "Falta el modelo de voz (corré instalar.bat)."))
        try:
            import sounddevice as sd
            entrada = sd.query_devices(kind="input")
            print(OK + f"Micrófono: {entrada['name']}")
        except Exception:
            print(MAL + "No encontré micrófono. Revisá Configuración > Privacidad > Micrófono.")
            todo_bien = False

    if config.GOOGLE_TOKEN.exists():
        print(OK + "Google Calendar conectado.")
    elif config.GOOGLE_CREDENTIALS.exists():
        print(AVISO + "Hay credentials.json: corré  .venv\\Scripts\\python.exe -m atlas.conectar_calendario")
    else:
        print(AVISO + "Google Calendar sin configurar (opcional).")

    from .avisos import leer_hora
    for nombre, hora in (("AVISO_MANANA", config.AVISO_MANANA), ("AVISO_TARDE", config.AVISO_TARDE),
                         ("AVISO_NOCHE", config.AVISO_NOCHE)):
        if hora and not leer_hora(hora):
            print(MAL + f"{nombre}='{hora}' no es una hora válida (usá HH:MM).")
            todo_bien = False
    return todo_bien


if __name__ == "__main__":
    sys.exit(0 if revisar() else 1)
