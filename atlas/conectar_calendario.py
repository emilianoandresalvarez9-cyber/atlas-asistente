"""Autoriza Google Calendar una vez: python -m atlas.conectar_calendario"""
from . import calendario, config

if not config.GOOGLE_CREDENTIALS.exists():
    raise SystemExit(f"Falta {config.GOOGLE_CREDENTIALS.name} en la carpeta del asistente (ver README, paso 4).")
print("Se va a abrir el navegador para que autorices tu Google Calendar...")
eventos = calendario.eventos(dias=7)  # abre el navegador la primera vez
print(f"¡Conectado! Tenés {len(eventos)} eventos en los próximos 7 días.")
for e in eventos[:5]:
    print(f"  - {e['inicio']}: {e['titulo']}")
