"""Recordatorios y avisos de mañana, tarde y noche."""
import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler

from . import config, db

log = logging.getLogger("atlas.avisos")

INSTRUCCIONES = {
    "manana": ("Es el aviso de la MAÑANA. Saludá con energía. Mirá la agenda de hoy, las tareas pendientes "
               "(destacá las vencidas o de hoy), los recordatorios de hoy y, si hoy le toca entrenar según su "
               "perfil o rutinas, decile qué rutina toca y una meta concreta según su historial. Máximo 8 líneas."),
    "tarde": ("Es el control de la TARDE. Preguntá cómo va el día, recordá lo pendiente de hoy y lo que queda "
              "en la agenda. Si hoy entrenaba y no registró series, preguntá cómo le fue. Máximo 5 líneas."),
    "noche": ("Es el cierre de la NOCHE. Hacé un balance breve: tareas completadas hoy, lo que quedó pendiente, "
              "entrenamiento del día, y la agenda de mañana. Proponé las 3 prioridades de mañana y preguntá si "
              "quiere agregar algo. Máximo 8 líneas."),
}


class Avisos:
    def __init__(self, cerebro, notificar):
        """notificar(texto) envía el mensaje al celular y/o lo dice en voz alta."""
        self.cerebro = cerebro
        self.notificar = notificar
        self.sched = BackgroundScheduler(timezone=config.TZ)

    def iniciar(self):
        self.sched.add_job(self.revisar_recordatorios, "interval", seconds=30, id="recordatorios")
        for momento, hora in (("manana", config.AVISO_MANANA), ("tarde", config.AVISO_TARDE),
                              ("noche", config.AVISO_NOCHE)):
            if hora:
                h, m = hora.split(":")
                self.sched.add_job(self.aviso, "cron", hour=int(h), minute=int(m), args=[momento], id=momento)
        self.sched.start()
        log.info("Avisos programados.")

    def aviso(self, momento: str):
        try:
            self.notificar(self.cerebro.generar(INSTRUCCIONES[momento]))
        except Exception:
            log.exception("Falló el aviso %s", momento)

    def revisar_recordatorios(self):
        ahora = db.ahora().strftime("%Y-%m-%d %H:%M")
        for r in db.consultar("SELECT * FROM recordatorios WHERE activo=1 AND cuando<=?", (ahora,)):
            self.notificar(f"⏰ Recordatorio, {config.TRATAMIENTO}: {r['texto']}")
            siguiente = proxima_fecha(r["cuando"], r["repetir"])
            if siguiente:
                db.ejecutar("UPDATE recordatorios SET cuando=? WHERE id=?", (siguiente, r["id"]))
            else:
                db.ejecutar("UPDATE recordatorios SET activo=0 WHERE id=?", (r["id"],))


def proxima_fecha(cuando: str, repetir: str) -> str | None:
    if repetir not in ("diario", "semanal", "laborables"):
        return None
    f = datetime.strptime(cuando, "%Y-%m-%d %H:%M")
    ahora = db.ahora().replace(tzinfo=None)
    paso = timedelta(days=7 if repetir == "semanal" else 1)
    while f <= ahora or (repetir == "laborables" and f.weekday() >= 5):
        f += paso
    return f.strftime("%Y-%m-%d %H:%M")
