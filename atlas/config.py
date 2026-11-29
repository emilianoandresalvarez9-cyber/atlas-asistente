import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")


def _get(nombre: str, defecto: str = "") -> str:
    return os.getenv(nombre, defecto).strip()


GEMINI_API_KEY = _get("GEMINI_API_KEY")
GEMINI_MODEL = _get("GEMINI_MODEL")  # vacío = se elige solo el mejor disponible
NOMBRE = _get("ASISTENTE_NOMBRE", "Atlas")
TRATAMIENTO = _get("TRATAMIENTO", "señor")
VOZ = _get("VOZ", "es-AR-TomasNeural")
TZ = ZoneInfo(_get("ZONA_HORARIA", "America/Argentina/Buenos_Aires"))

TELEGRAM_BOT_TOKEN = _get("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = _get("TELEGRAM_CHAT_ID")

AVISO_MANANA = _get("AVISO_MANANA", "07:30")
AVISO_TARDE = _get("AVISO_TARDE", "14:00")
AVISO_NOCHE = _get("AVISO_NOCHE", "21:30")

VOZ_PC = _get("VOZ_PC", "1") == "1"
PALABRA_ACTIVACION = _get("PALABRA_ACTIVACION", NOMBRE).lower()

DATA = Path(os.getenv("ATLAS_DATA") or RAIZ / "data")
DATA.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA / "atlas.db"
MODELOS = RAIZ / "modelos"
GOOGLE_CREDENTIALS = RAIZ / "credentials.json"
GOOGLE_TOKEN = RAIZ / "token.json"
