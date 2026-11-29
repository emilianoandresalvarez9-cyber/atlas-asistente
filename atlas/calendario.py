"""Conexión con Google Calendar (opcional)."""
from datetime import datetime, timedelta

from . import config

SCOPES = ["https://www.googleapis.com/auth/calendar"]
_servicio = None


class CalendarioDesconectado(Exception):
    pass


def disponible() -> bool:
    """Conectado = ya se autorizó una vez (token.json). La autorización se hace con conectar_calendario."""
    return config.GOOGLE_TOKEN.exists()


def servicio():
    """Devuelve el cliente de Calendar. La primera vez abre el navegador para autorizar."""
    global _servicio
    if _servicio:
        return _servicio
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    from google.auth.exceptions import RefreshError

    creds = None
    if config.GOOGLE_TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(config.GOOGLE_TOKEN), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError:
                config.GOOGLE_TOKEN.unlink(missing_ok=True)
                raise CalendarioDesconectado(
                    "El permiso de Google Calendar venció. Corré conectar_calendario de nuevo "
                    "(y publicá la app en Google Cloud para que no vuelva a vencer, ver README).")
        elif not config.GOOGLE_CREDENTIALS.exists():
            raise CalendarioDesconectado("Falta credentials.json para conectar Google Calendar.")
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(config.GOOGLE_CREDENTIALS), SCOPES)
            creds = flow.run_local_server(port=0)
        config.GOOGLE_TOKEN.write_text(creds.to_json())
    _servicio = build("calendar", "v3", credentials=creds, cache_discovery=False)
    return _servicio


def eventos(dias: int = 1, desde: datetime | None = None) -> list[dict]:
    desde = desde or datetime.now(config.TZ)
    hasta = desde + timedelta(days=dias)
    res = servicio().events().list(
        calendarId="primary", timeMin=desde.isoformat(), timeMax=hasta.isoformat(),
        singleEvents=True, orderBy="startTime", maxResults=50).execute()
    salida = []
    for e in res.get("items", []):
        inicio = e["start"].get("dateTime", e["start"].get("date"))
        salida.append({"titulo": e.get("summary", "(sin título)"), "inicio": inicio,
                       "lugar": e.get("location", "")})
    return salida


def crear(titulo: str, inicio: datetime, duracion_min: int = 60, descripcion: str = "") -> str:
    fin = inicio + timedelta(minutes=duracion_min)
    tz = str(config.TZ)
    ev = servicio().events().insert(calendarId="primary", body={
        "summary": titulo, "description": descripcion,
        "start": {"dateTime": inicio.isoformat(), "timeZone": tz},
        "end": {"dateTime": fin.isoformat(), "timeZone": tz},
    }).execute()
    return ev.get("htmlLink", "")
