"""Herramientas que Gemini puede usar. Los docstrings le explican a Gemini qué hace cada una.

Fechas: siempre en formato 'AAAA-MM-DD HH:MM' (hora local) o 'AAAA-MM-DD'.
"""
from datetime import datetime, timedelta

from . import calendario, config, db
from .estado import estado


def _fecha(texto: str) -> datetime:
    texto = texto.strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto[:19] if "%S" in fmt else texto[:16], fmt).replace(tzinfo=config.TZ)
        except ValueError:
            continue
    raise ValueError(f"Fecha inválida: {texto}. Usá AAAA-MM-DD HH:MM")


def _proyecto_id(nombre: str) -> int | None:
    if not nombre:
        return None
    filas = db.consultar("SELECT id FROM proyectos WHERE lower(nombre)=lower(?)", (nombre,))
    if filas:
        return filas[0]["id"]
    return db.ejecutar("INSERT INTO proyectos (nombre, creado) VALUES (?,?)", (nombre, db.ahora_iso()))


# ---------- Tareas y proyectos ----------

def crear_tarea(titulo: str, proyecto: str = "", fecha_limite: str = "", prioridad: str = "media") -> str:
    """Crea una tarea pendiente.

    Args:
        titulo: Qué hay que hacer.
        proyecto: Nombre del proyecto al que pertenece (se crea si no existe). Vacío si no tiene.
        fecha_limite: Fecha límite 'AAAA-MM-DD' o 'AAAA-MM-DD HH:MM'. Vacío si no tiene.
        prioridad: 'alta', 'media' o 'baja'.
    """
    tid = db.ejecutar(
        "INSERT INTO tareas (titulo, proyecto_id, fecha_limite, prioridad, creado) VALUES (?,?,?,?,?)",
        (titulo, _proyecto_id(proyecto), fecha_limite or None, prioridad, db.ahora_iso()))
    return f"Tarea #{tid} creada."


def listar_tareas(estado_tarea: str = "pendiente", proyecto: str = "") -> list[dict]:
    """Lista tareas.

    Args:
        estado_tarea: 'pendiente', 'hecha' o 'todas'.
        proyecto: Filtrar por nombre de proyecto. Vacío para todos.
    """
    sql = ("SELECT t.id, t.titulo, t.fecha_limite, t.prioridad, t.estado, p.nombre AS proyecto "
           "FROM tareas t LEFT JOIN proyectos p ON p.id=t.proyecto_id WHERE 1=1")
    params: list = []
    if estado_tarea != "todas":
        sql += " AND t.estado=?"
        params.append(estado_tarea)
    if proyecto:
        sql += " AND lower(p.nombre)=lower(?)"
        params.append(proyecto)
    sql += " ORDER BY CASE t.prioridad WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END, t.fecha_limite IS NULL, t.fecha_limite"
    return db.consultar(sql, tuple(params))


def completar_tarea(tarea_id: int) -> str:
    """Marca una tarea como hecha.

    Args:
        tarea_id: Número de la tarea.
    """
    db.ejecutar("UPDATE tareas SET estado='hecha', completado=? WHERE id=?", (db.ahora_iso(), tarea_id))
    return f"Tarea #{tarea_id} completada."


def crear_proyecto(nombre: str, descripcion: str = "") -> str:
    """Crea un proyecto para agrupar tareas.

    Args:
        nombre: Nombre corto del proyecto.
        descripcion: Objetivo o detalles.
    """
    pid = _proyecto_id(nombre)
    if descripcion:
        db.ejecutar("UPDATE proyectos SET descripcion=? WHERE id=?", (descripcion, pid))
    return f"Proyecto '{nombre}' listo (#{pid})."


def listar_proyectos() -> list[dict]:
    """Lista los proyectos con la cantidad de tareas pendientes de cada uno."""
    return db.consultar(
        "SELECT p.id, p.nombre, p.descripcion, p.estado, "
        "(SELECT count(*) FROM tareas t WHERE t.proyecto_id=p.id AND t.estado='pendiente') AS pendientes "
        "FROM proyectos p ORDER BY p.nombre")


# ---------- Notas y memoria ----------

def guardar_nota(texto: str, etiquetas: str = "") -> str:
    """Guarda una nota de lo que dijo el usuario (ideas, apuntes, datos sueltos).

    Args:
        texto: Contenido de la nota.
        etiquetas: Palabras clave separadas por coma (ej: 'trabajo, ideas').
    """
    nid = db.ejecutar("INSERT INTO notas (texto, etiquetas, creado) VALUES (?,?,?)",
                      (texto, etiquetas, db.ahora_iso()))
    return f"Nota #{nid} guardada."


def buscar_notas(consulta: str = "", dias: int = 0) -> list[dict]:
    """Busca notas por texto o etiqueta.

    Args:
        consulta: Texto a buscar. Vacío para las últimas notas.
        dias: Solo notas de los últimos N días (0 = sin límite).
    """
    sql, params = "SELECT id, texto, etiquetas, creado FROM notas WHERE 1=1", []
    if consulta:
        sql += " AND (texto LIKE ? OR etiquetas LIKE ?)"
        params += [f"%{consulta}%", f"%{consulta}%"]
    if dias:
        sql += " AND creado >= ?"
        params.append((db.ahora() - timedelta(days=dias)).strftime("%Y-%m-%d"))
    return db.consultar(sql + " ORDER BY id DESC LIMIT 30", tuple(params))


def recordar_dato_personal(dato: str) -> str:
    """Guarda un dato duradero sobre el usuario para tenerlo siempre presente
    (ej: 'pesa 80 kg', 'entrena lunes, miércoles y viernes', 'objetivo: hipertrofia', 'lesión en el hombro').

    Args:
        dato: El dato en una frase.
    """
    db.ejecutar("INSERT INTO perfil (dato, creado) VALUES (?,?)", (dato, db.ahora_iso()))
    return "Anotado en tu perfil."


def olvidar_dato_personal(dato_id: int) -> str:
    """Borra un dato del perfil del usuario.

    Args:
        dato_id: Número del dato (aparece en el perfil).
    """
    db.ejecutar("DELETE FROM perfil WHERE id=?", (dato_id,))
    return "Dato borrado."


# ---------- Recordatorios ----------

def crear_recordatorio(texto: str, cuando: str, repetir: str = "no") -> str:
    """Programa un recordatorio que llega al celular (Telegram) y se dice en voz alta en la PC.

    Args:
        texto: Qué hay que recordar.
        cuando: Fecha y hora 'AAAA-MM-DD HH:MM' (hora local).
        repetir: 'no', 'diario', 'semanal' o 'laborables' (lunes a viernes).
    """
    momento = _fecha(cuando)
    rid = db.ejecutar("INSERT INTO recordatorios (texto, cuando, repetir, creado) VALUES (?,?,?,?)",
                      (texto, momento.strftime("%Y-%m-%d %H:%M"), repetir, db.ahora_iso()))
    return f"Recordatorio #{rid} para {momento.strftime('%d/%m %H:%M')}."


def listar_recordatorios() -> list[dict]:
    """Lista los recordatorios activos."""
    return db.consultar("SELECT id, texto, cuando, repetir FROM recordatorios WHERE activo=1 ORDER BY cuando")


def cancelar_recordatorio(recordatorio_id: int) -> str:
    """Cancela un recordatorio.

    Args:
        recordatorio_id: Número del recordatorio.
    """
    db.ejecutar("UPDATE recordatorios SET activo=0 WHERE id=?", (recordatorio_id,))
    return f"Recordatorio #{recordatorio_id} cancelado."


# ---------- Gimnasio ----------

def _entrenamiento_de_hoy() -> int:
    hoy = db.ahora().strftime("%Y-%m-%d")
    filas = db.consultar("SELECT id FROM entrenamientos WHERE fecha=?", (hoy,))
    if filas:
        return filas[0]["id"]
    return db.ejecutar("INSERT INTO entrenamientos (fecha) VALUES (?)", (hoy,))


def registrar_series(ejercicio: str, peso_kg: float, repeticiones: int, cantidad_series: int = 1, rpe: float = 0) -> str:
    """Registra series de un ejercicio en el entrenamiento de hoy.

    Args:
        ejercicio: Nombre normalizado en español y minúsculas (ej: 'press banca', 'sentadilla', 'peso muerto').
        peso_kg: Peso en kilos (0 si es peso corporal).
        repeticiones: Repeticiones por serie.
        cantidad_series: Cuántas series iguales hizo.
        rpe: Esfuerzo percibido 1-10 (0 si no lo dijo).
    """
    eid = _entrenamiento_de_hoy()
    for _ in range(max(1, cantidad_series)):
        db.ejecutar("INSERT INTO series (entrenamiento_id, ejercicio, peso_kg, repeticiones, rpe, creado) VALUES (?,?,?,?,?,?)",
                    (eid, ejercicio.lower().strip(), peso_kg, repeticiones, rpe or None, db.ahora_iso()))
    e1rm = round(peso_kg * (1 + repeticiones / 30), 1) if peso_kg else 0
    previo = db.consultar("SELECT max(peso_kg*(1+repeticiones/30.0)) AS m FROM series WHERE ejercicio=? AND entrenamiento_id<>?",
                          (ejercicio.lower().strip(), eid))[0]["m"] or 0
    extra = " ¡Nuevo récord estimado!" if e1rm and e1rm > previo > 0 else ""
    return f"Registradas {cantidad_series}x{repeticiones} de {ejercicio} con {peso_kg} kg (1RM estimado {e1rm} kg).{extra}"


def historial_ejercicio(ejercicio: str, sesiones: int = 5) -> list[dict]:
    """Muestra las últimas sesiones de un ejercicio para decidir la progresión.

    Args:
        ejercicio: Nombre del ejercicio.
        sesiones: Cuántas sesiones mirar.
    """
    return db.consultar(
        "SELECT e.fecha, group_concat(s.peso_kg || 'kg x' || s.repeticiones, ', ') AS series, "
        "round(max(s.peso_kg*(1+s.repeticiones/30.0)),1) AS e1rm "
        "FROM series s JOIN entrenamientos e ON e.id=s.entrenamiento_id "
        "WHERE s.ejercicio LIKE ? GROUP BY e.fecha ORDER BY e.fecha DESC LIMIT ?",
        (f"%{ejercicio.lower().strip()}%", sesiones))


def records_personales() -> list[dict]:
    """Muestra el mejor 1RM estimado y el peso máximo de cada ejercicio."""
    return db.consultar(
        "SELECT ejercicio, max(peso_kg) AS peso_maximo, round(max(peso_kg*(1+repeticiones/30.0)),1) AS e1rm "
        "FROM series GROUP BY ejercicio ORDER BY ejercicio")


def resumen_entrenamientos(dias: int = 7) -> list[dict]:
    """Resume los entrenamientos de los últimos días (ejercicios, series y volumen).

    Args:
        dias: Cuántos días hacia atrás.
    """
    desde = (db.ahora() - timedelta(days=dias)).strftime("%Y-%m-%d")
    return db.consultar(
        "SELECT e.fecha, s.ejercicio, count(*) AS series, round(sum(s.peso_kg*s.repeticiones)) AS volumen_kg "
        "FROM series s JOIN entrenamientos e ON e.id=s.entrenamiento_id WHERE e.fecha>=? "
        "GROUP BY e.fecha, s.ejercicio ORDER BY e.fecha", (desde,))


def guardar_rutina(nombre: str, detalle: str) -> str:
    """Guarda o reemplaza una rutina de entrenamiento.

    Args:
        nombre: Nombre de la rutina o del día (ej: 'lunes - empuje', 'full body A').
        detalle: Ejercicios, series, repeticiones y descansos.
    """
    db.ejecutar("INSERT INTO rutinas (nombre, detalle, actualizado) VALUES (?,?,?) "
                "ON CONFLICT(nombre) DO UPDATE SET detalle=excluded.detalle, actualizado=excluded.actualizado",
                (nombre.lower(), detalle, db.ahora_iso()))
    return f"Rutina '{nombre}' guardada."


def ver_rutinas() -> list[dict]:
    """Lista las rutinas guardadas."""
    return db.consultar("SELECT nombre, detalle FROM rutinas ORDER BY nombre")


# ---------- Calendario ----------

def ver_agenda(dias: int = 1, desde: str = "") -> list[dict] | str:
    """Lee los eventos de Google Calendar.

    Args:
        dias: Cuántos días mirar.
        desde: Fecha inicial 'AAAA-MM-DD' (vacío = ahora).
    """
    if not calendario.disponible():
        return "Google Calendar no está conectado todavía."
    return calendario.eventos(dias, _fecha(desde) if desde else None)


def crear_evento(titulo: str, inicio: str, duracion_min: int = 60, descripcion: str = "") -> str:
    """Crea un evento en Google Calendar.

    Args:
        titulo: Título del evento.
        inicio: Fecha y hora 'AAAA-MM-DD HH:MM'.
        duracion_min: Duración en minutos.
        descripcion: Detalles opcionales.
    """
    if not calendario.disponible():
        return "Google Calendar no está conectado todavía."
    calendario.crear(titulo, _fecha(inicio), duracion_min, descripcion)
    return f"Evento '{titulo}' creado."


# ---------- Modo escucha (PC) ----------

def activar_modo_escucha(tema: str = "") -> str:
    """Empieza a escuchar y transcribir todo lo que el usuario dice en la PC, sin responder,
    hasta que diga '<nombre> terminá' o 'fin del dictado'. Al final guarda la transcripción y un resumen como nota.

    Args:
        tema: Tema o título del dictado.
    """
    if not config.VOZ_PC:
        return "El modo escucha solo funciona con la voz de la PC activada."
    estado.modo_escucha = True
    estado.tema_escucha = tema
    return "Modo escucha activado."


TODAS = [
    crear_tarea, listar_tareas, completar_tarea, crear_proyecto, listar_proyectos,
    guardar_nota, buscar_notas, recordar_dato_personal, olvidar_dato_personal,
    crear_recordatorio, listar_recordatorios, cancelar_recordatorio,
    registrar_series, historial_ejercicio, records_personales, resumen_entrenamientos,
    guardar_rutina, ver_rutinas, ver_agenda, crear_evento, activar_modo_escucha,
]
