from datetime import datetime, timedelta

from atlas import avisos, db
from atlas import herramientas as h


class CerebroFalso:
    def __init__(self, texto="", falla=False):
        self.texto, self.falla = texto, falla

    def generar(self, instruccion, herramientas_on=True):
        if self.falla:
            raise RuntimeError("sin internet")
        return self.texto


def test_proxima_fecha():
    pasado = (db.ahora() - timedelta(days=3)).replace(tzinfo=None)
    p = datetime.strptime(avisos.proxima_fecha(pasado.strftime("%Y-%m-%d %H:%M"), "diario"), "%Y-%m-%d %H:%M")
    assert p > db.ahora().replace(tzinfo=None) and p - db.ahora().replace(tzinfo=None) <= timedelta(days=1)
    assert p.strftime("%H:%M") == pasado.strftime("%H:%M")
    s = datetime.strptime(avisos.proxima_fecha(pasado.strftime("%Y-%m-%d %H:%M"), "semanal"), "%Y-%m-%d %H:%M")
    assert s.weekday() == pasado.weekday()
    l = datetime.strptime(avisos.proxima_fecha(pasado.strftime("%Y-%m-%d %H:%M"), "laborables"), "%Y-%m-%d %H:%M")
    assert l.weekday() < 5
    assert avisos.proxima_fecha("2026-01-01 10:00", "no") is None


def test_leer_hora():
    assert avisos.leer_hora("07:30") == (7, 30)
    assert avisos.leer_hora(" 7:05 ") == (7, 5)
    for malo in ("", "25:00", "7", "siete", "07:60", None):
        assert avisos.leer_hora(malo) is None


def test_recordatorio_vencido_se_avisa_una_sola_vez():
    enviados = []
    a = avisos.Avisos(CerebroFalso(), enviados.append)
    db.ejecutar("INSERT INTO recordatorios (texto, cuando, repetir, creado) VALUES (?,?,?,?)",
                ("llamar", (db.ahora() - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M"), "no", db.ahora_iso()))
    a.revisar_recordatorios()
    a.revisar_recordatorios()
    assert len(enviados) == 1 and "llamar" in enviados[0] and "era para" not in enviados[0]
    assert h.listar_recordatorios() == []


def test_recordatorio_atrasado_aclara_la_hora_y_el_diario_se_reprograma():
    enviados = []
    a = avisos.Avisos(CerebroFalso(), enviados.append)
    cuando = (db.ahora() - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")
    db.ejecutar("INSERT INTO recordatorios (texto, cuando, repetir, creado) VALUES (?,?,?,?)",
                ("creatina", cuando, "diario", db.ahora_iso()))
    a.revisar_recordatorios()
    assert "era para las" in enviados[0]
    r = h.listar_recordatorios()
    assert len(r) == 1 and r[0]["cuando"] > db.ahora().strftime("%Y-%m-%d %H:%M")


def test_error_al_notificar_no_repite_en_bucle():
    llamadas = []

    def falla(texto):
        llamadas.append(texto)
        raise RuntimeError("telegram caído")

    a = avisos.Avisos(CerebroFalso(), falla)
    db.ejecutar("INSERT INTO recordatorios (texto, cuando, repetir, creado) VALUES (?,?,?,?)",
                ("x", (db.ahora() - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M"), "no", db.ahora_iso()))
    a.revisar_recordatorios()
    a.revisar_recordatorios()
    assert len(llamadas) == 1


def test_aviso_usa_gemini_y_si_falla_un_resumen_basico():
    enviados = []
    avisos.Avisos(CerebroFalso("Buen día, señor."), enviados.append).aviso("manana")
    assert enviados == ["Buen día, señor."]
    h.crear_tarea("Entregar informe")
    avisos.Avisos(CerebroFalso(falla=True), enviados.append).aviso("noche")
    assert "Buenas noches" in enviados[1] and "Entregar informe" in enviados[1]


def test_programador_registra_trabajos():
    a = avisos.Avisos(CerebroFalso(), print)
    a.iniciar()
    try:
        assert {j.id for j in a.sched.get_jobs()} == {"recordatorios", "manana", "tarde", "noche"}
    finally:
        a.sched.shutdown(wait=False)
