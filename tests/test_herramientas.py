from datetime import timedelta

import pytest

from atlas import config, db
from atlas import herramientas as h
from atlas.estado import estado


def en(minutos: int) -> str:
    return (db.ahora() + timedelta(minutes=minutos)).strftime("%Y-%m-%d %H:%M")


# ---------- fechas ----------

@pytest.mark.parametrize("texto,esperado", [
    ("2026-12-01 08:30", "2026-12-01 08:30"),
    ("2026-12-01T08:30:00-03:00", "2026-12-01 08:30"),
    ("2026-12-01 08:30:15", "2026-12-01 08:30"),
    ("2026-12-01", "2026-12-01 00:00"),
])
def test_fecha_formatos(texto, esperado):
    assert h._fecha(texto).strftime("%Y-%m-%d %H:%M") == esperado
    assert h._fecha(texto).tzinfo == config.TZ


@pytest.mark.parametrize("texto", ["mañana", "01/12/2026", "", "2026-13-01"])
def test_fecha_invalida(texto):
    with pytest.raises(ValueError):
        h._fecha(texto)


# ---------- tareas ----------

def test_tareas_ciclo_completo():
    assert "Tarea #" in h.crear_tarea("Llamar al contador", "Alverde", "2026-12-01", "ALTA")
    h.crear_tarea("Comprar proteína", prioridad="inventada")
    tareas = h.listar_tareas()
    assert [t["titulo"] for t in tareas] == ["Llamar al contador", "Comprar proteína"]
    assert tareas[0]["proyecto"] == "Alverde" and tareas[0]["prioridad"] == "alta"
    assert tareas[1]["prioridad"] == "media"
    tid = tareas[1]["id"]
    assert "actualizada" in h.modificar_tarea(tid, prioridad="alta", fecha_limite="2026-12-02 10:00")
    assert h.listar_tareas()[1]["fecha_limite"] == "2026-12-02 10:00"
    assert "completada" in h.completar_tarea(tid)
    assert len(h.listar_tareas()) == 1
    assert len(h.listar_tareas("hecha")) == 1
    assert len(h.listar_tareas("todas")) == 2
    assert "eliminada" in h.borrar_tarea(tid)
    assert len(h.listar_tareas("todas")) == 1


def test_tarea_inexistente():
    assert "No existe" in h.completar_tarea(999)
    assert "No existe" in h.modificar_tarea(999, titulo="x")
    assert "No existe" in h.borrar_tarea(999)


def test_tarea_fecha_invalida_no_crea_nada():
    with pytest.raises(ValueError):
        h.crear_tarea("x", fecha_limite="el viernes")
    assert h.listar_tareas("todas") == []


def test_proyecto_no_se_duplica_por_mayusculas():
    h.crear_tarea("a", "Gimnasio")
    h.crear_tarea("b", "gimnasio")
    h.crear_proyecto("GIMNASIO", "ponerse fuerte")
    proyectos = h.listar_proyectos()
    assert len(proyectos) == 1
    assert proyectos[0]["pendientes"] == 2
    assert proyectos[0]["descripcion"] == "ponerse fuerte"
    assert len(h.listar_tareas(proyecto="GIMNASIO")) == 2


# ---------- notas y perfil ----------

def test_notas_y_busqueda():
    h.guardar_nota("Idea: app para el gimnasio", "ideas")
    h.guardar_nota("Comprar creatina")
    assert len(h.buscar_notas()) == 2
    assert len(h.buscar_notas("ideas")) == 1
    assert len(h.buscar_notas("creatina", dias=1)) == 1


def test_perfil_marca_cambio():
    estado.perfil_cambiado = False
    h.recordar_dato_personal("pesa 80 kg")
    assert estado.perfil_cambiado
    from atlas import persona
    assert "pesa 80 kg" in persona.instrucciones()
    pid = db.consultar("SELECT id FROM perfil")[0]["id"]
    assert "borrado" in h.olvidar_dato_personal(pid)
    assert "pesa 80 kg" not in persona.instrucciones()


# ---------- recordatorios ----------

def test_recordatorio_futuro():
    assert "Recordatorio #" in h.crear_recordatorio("tomar agua", en(30))
    assert h.listar_recordatorios()[0]["texto"] == "tomar agua"


def test_recordatorio_pasado_se_rechaza():
    assert "ya pasó" in h.crear_recordatorio("tarde", en(-60))
    assert h.listar_recordatorios() == []


def test_recordatorio_diario_en_el_pasado_pasa_a_mañana():
    h.crear_recordatorio("creatina", en(-60), "diario")
    r = h.listar_recordatorios()[0]
    assert r["cuando"] > db.ahora().strftime("%Y-%m-%d %H:%M")


def test_recordatorio_laborables_no_cae_en_fin_de_semana():
    for dias in range(7):
        db.ejecutar("DELETE FROM recordatorios")
        cuando = (db.ahora() + timedelta(days=dias, hours=1)).strftime("%Y-%m-%d %H:%M")
        h.crear_recordatorio("trabajo", cuando, "laborables")
        fecha = h._fecha(h.listar_recordatorios()[0]["cuando"])
        assert fecha.weekday() < 5


def test_recordatorio_repeticion_invalida_y_cancelar():
    assert "inválida" in h.crear_recordatorio("x", en(10), "cada tanto")
    h.crear_recordatorio("y", en(10), "SEMANAL")
    rid = h.listar_recordatorios()[0]["id"]
    assert "cancelado" in h.cancelar_recordatorio(rid)
    assert h.listar_recordatorios() == []
    assert "No existe" in h.cancelar_recordatorio(12345)


def test_recordatorio_solo_fecha_va_a_las_9():
    manana = (db.ahora() + timedelta(days=1)).strftime("%Y-%m-%d")
    h.crear_recordatorio("pagar", manana)
    assert h.listar_recordatorios()[0]["cuando"] == f"{manana} 09:00"


# ---------- gimnasio ----------

def test_series_records_y_normalizacion():
    r = h.registrar_series("Press  Banca", 80, 8, 3, 8)
    assert "3x8" in r and "press banca" in r and "Nuevo récord" not in r
    assert "Nuevo récord" in h.registrar_series("press banca", 85, 6)
    assert "Nuevo récord" not in h.registrar_series("press banca", 60, 5)
    assert h.listar_ejercicios() == ["press banca"]
    hist = h.historial_ejercicio("banca")
    assert len(hist) == 1 and hist[0]["e1rm"] == 102.0
    rec = h.records_personales()[0]
    assert rec["peso_maximo"] == 85 and rec["e1rm"] == 102.0
    resumen = h.resumen_entrenamientos()
    assert resumen[0]["series"] == 5
    assert resumen[0]["volumen_kg"] == 80 * 8 * 3 + 85 * 6 + 60 * 5


def test_series_valores_que_llegan_como_float():
    # Gemini a veces manda los enteros como 3.0
    assert "3x10" in h.registrar_series("sentadilla", 100.0, 10.0, 3.0)


def test_series_peso_corporal_y_fuera_de_rango():
    assert "dominadas" in h.registrar_series("Dominadas", 0, 10)
    assert "fuera de rango" in h.registrar_series("x", 50, 0)
    assert "fuera de rango" in h.registrar_series("x", -5, 5)


def test_borrar_ultima_serie():
    assert "No hay" in h.borrar_ultima_serie()
    h.registrar_series("remo", 60, 10)
    h.registrar_series("curl", 15, 12)
    assert "remo" in h.borrar_ultima_serie("Remo")
    assert "curl" in h.borrar_ultima_serie()
    assert h.records_personales() == []


def test_rutinas_se_reemplazan():
    h.guardar_rutina("Lunes - Empuje", "banca 4x8")
    h.guardar_rutina("lunes - empuje", "banca 5x5")
    assert h.ver_rutinas() == [{"nombre": "lunes - empuje", "detalle": "banca 5x5"}]


# ---------- calendario y modo escucha ----------

def test_calendario_sin_conectar():
    assert "no está conectado" in h.ver_agenda()
    assert "no está conectado" in h.crear_evento("x", "2026-12-01 10:00")


def test_modo_escucha_solo_por_voz():
    estado.voz_activa, estado.canal_actual = False, "voz"
    assert "solo funciona" in h.activar_modo_escucha()
    estado.voz_activa, estado.canal_actual = True, "telegram"
    assert "celular" in h.activar_modo_escucha()
    assert not estado.modo_escucha
    estado.canal_actual = "voz"
    assert "activado" in h.activar_modo_escucha("reunión")
    assert estado.modo_escucha and estado.tema_escucha == "reunión"
    estado.modo_escucha, estado.voz_activa, estado.canal_actual = False, False, ""


def test_todas_las_herramientas_se_pueden_declarar_para_gemini():
    from google import genai
    from google.genai import types
    cliente = genai.Client(api_key="x")
    nombres = set()
    for f in h.TODAS:
        d = types.FunctionDeclaration.from_callable(client=cliente, callable=f)
        assert d.description, f.__name__
        nombres.add(d.name)
    assert len(nombres) == len(h.TODAS)


def test_vosk_vocabulario_con_distintas_versiones():
    from types import SimpleNamespace
    from atlas.voz import _en_vocabulario
    assert _en_vocabulario(SimpleNamespace(vosk_model_find_word=lambda w: 5), "atlas")  # vosk 0.3.45
    assert not _en_vocabulario(SimpleNamespace(find_word=lambda w: -1), "atlas")  # versiones nuevas
    assert not _en_vocabulario(SimpleNamespace(), "atlas")  # sin método: reconocimiento libre
