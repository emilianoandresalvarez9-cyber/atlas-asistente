"""Memoria local en SQLite: tareas, proyectos, notas, recordatorios, gimnasio."""
import sqlite3
import threading
from datetime import datetime

from . import config

_lock = threading.RLock()
_conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
_conn.row_factory = sqlite3.Row

ESQUEMA = """
CREATE TABLE IF NOT EXISTS proyectos (
  id INTEGER PRIMARY KEY, nombre TEXT UNIQUE NOT NULL, descripcion TEXT DEFAULT '',
  estado TEXT DEFAULT 'activo', creado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tareas (
  id INTEGER PRIMARY KEY, titulo TEXT NOT NULL, proyecto_id INTEGER REFERENCES proyectos(id),
  fecha_limite TEXT, prioridad TEXT DEFAULT 'media', estado TEXT DEFAULT 'pendiente',
  creado TEXT NOT NULL, completado TEXT);
CREATE TABLE IF NOT EXISTS notas (
  id INTEGER PRIMARY KEY, texto TEXT NOT NULL, etiquetas TEXT DEFAULT '', creado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS recordatorios (
  id INTEGER PRIMARY KEY, texto TEXT NOT NULL, cuando TEXT NOT NULL,
  repetir TEXT DEFAULT 'no', activo INTEGER DEFAULT 1, creado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS entrenamientos (
  id INTEGER PRIMARY KEY, fecha TEXT NOT NULL, notas TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS series (
  id INTEGER PRIMARY KEY, entrenamiento_id INTEGER REFERENCES entrenamientos(id),
  ejercicio TEXT NOT NULL, peso_kg REAL, repeticiones INTEGER, rpe REAL, creado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rutinas (
  id INTEGER PRIMARY KEY, nombre TEXT UNIQUE NOT NULL, detalle TEXT NOT NULL, actualizado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS perfil (
  id INTEGER PRIMARY KEY, dato TEXT NOT NULL, creado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS conversacion (
  id INTEGER PRIMARY KEY, canal TEXT, rol TEXT, texto TEXT, creado TEXT NOT NULL);
"""

with _lock:
    _conn.executescript(ESQUEMA)
    _conn.commit()


def ahora() -> datetime:
    return datetime.now(config.TZ)


def ahora_iso() -> str:
    return ahora().strftime("%Y-%m-%d %H:%M")


def ejecutar(sql: str, params: tuple = ()) -> int:
    with _lock:
        cur = _conn.execute(sql, params)
        _conn.commit()
        return cur.lastrowid


def consultar(sql: str, params: tuple = ()) -> list[dict]:
    with _lock:
        return [dict(r) for r in _conn.execute(sql, params).fetchall()]


def registrar_mensaje(canal: str, rol: str, texto: str) -> None:
    ejecutar("INSERT INTO conversacion (canal, rol, texto, creado) VALUES (?,?,?,?)",
             (canal, rol, texto, ahora_iso()))
