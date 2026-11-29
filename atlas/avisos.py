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
        self.sched.add_job(self.revisar_recordatorios, "interval", seconds=30, id="recordatorios",
                           max_instances=1, coalesce=True, next_run_time=db.ahora())
        for momento, hora in (("manana", config.AVISO_MANANA), ("tarde", config.AVISO_TARDE),
                              ("noche", config.AVISO_NOCHE)):
            hm = leer_hora(hora)
            if hm:
                # misfire_grace_time: si la PC estaba suspendida, lo manda igual dentro de los 30 minutos.
                self.sched.add_job(self.aviso, "cron", hour=hm[0], minute=hm[1], args=[momento], id=momento,
                                   misfire_grace_time=1800, coalesce=True)
            elif hora:
                log.warning("Horario inválido para el aviso %s: '%s' (usá HH:MM)", momento, hora)
        self.sched.start()
        log.info("Avisos programados.")

    def aviso(self, momento: str):
        try:
            texto = self.cerebro.generar(INSTRUCCIONES[momento])
        except Exception:
            log.exception("Falló el aviso %s", momento)
            texto = ""
        if not texto:  # sin Gemini (sin internet o sin cuota): resumen básico desde la base de datos
            texto = resumen_basico(momento)
        self.notificar(texto)

    def revisar_recordatorios(self):
        ahora = db.ahora()
        for r in db.consultar("SELECT * FROM recordatorios WHERE activo=1 AND cuando<=? ORDER BY cuando",
                              (ahora.strftime("%Y-%m-%d %H:%M"),)):
            atraso = ahora.replace(tzinfo=None) - datetime.strptime(r["cuando"], "%Y-%m-%d %H:%M")
            nota = f" (era para las {r['cuando'][11:]})" if atraso > timedelta(minutes=10) else ""
            # Primero se reprograma/desactiva, así un error al notificar no lo repite cada 30 segundos.
            siguiente = proxima_fecha(r["cuando"], r["repetir"])
            if siguiente:
                db.ejecutar("UPDATE recordatorios SET cuando=? WHERE id=?", (siguiente, r["id"]))
            else:
                db.ejecutar("UPDATE recordatorios SET activo=0 WHERE id=?", (r["id"],))
            try:
                self.notificar(f"⏰ Recordatorio, {config.TRATAMIENTO}: {r['texto']}{nota}")
            except Exception:
                log.exception("No pude notificar el recordatorio %s", r["id"])


def leer_hora(texto: str) -> tuple[int, int] | None:
    try:
        h, m = (int(x) for x in texto.strip().split(":"))
    except (ValueError, AttributeError):
        return None
    return (h, m) if 0 <= h < 24 and 0 <= m < 60 else None


def resumen_basico(momento: str) -> str:
    saludo = {"manana": "Buen día", "tarde": "Buenas tardes", "noche": "Buenas noches"}[momento]
    hoy = db.ahora().strftime("%Y-%m-%d")
    tareas = db.consultar("SELECT id, titulo, fecha_limite FROM tareas WHERE estado='pendiente' "
                          "ORDER BY fecha_limite IS NULL, fecha_limite LIMIT 5")
    recs = db.consultar("SELECT texto, cuando FROM recordatorios WHERE activo=1 AND substr(cuando,1,10)=? "
                        "ORDER BY cuando", (hoy,))
    lineas = [f"{saludo}, {config.TRATAMIENTO}. (Resumen sin conexión a Gemini.)"]
    if tareas:
        lineas.append("Pendientes: " + "; ".join(f"#{t['id']} {t['titulo']}" for t in tareas))
    if recs:
        lineas.append("Recordatorios de hoy: " + "; ".join(f"{r['cuando'][11:]} {r['texto']}" for r in recs))
    if len(lineas) == 1:
        lineas.append("No hay pendientes registrados.")
    return "\n".join(lineas)


def proxima_fecha(cuando: str, repetir: str) -> str | None:
    if repetir not in ("diario", "semanal", "laborables"):
        return None
    f = datetime.strptime(cuando, "%Y-%m-%d %H:%M")
    ahora = db.ahora().replace(tzinfo=None)
    paso = timedelta(days=7 if repetir == "semanal" else 1)
    while f <= ahora or (repetir == "laborables" and f.weekday() >= 5):
        f += paso
    return f.strftime("%Y-%m-%d %H:%M")
