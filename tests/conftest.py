import os
import sys
import tempfile
from pathlib import Path

# Base de datos y archivos de prueba aislados, antes de importar atlas.
os.environ["ATLAS_DATA"] = tempfile.mkdtemp(prefix="atlas-test-")
os.environ.setdefault("GEMINI_API_KEY", "clave-de-prueba")
os.environ["ZONA_HORARIA"] = "America/Argentina/Buenos_Aires"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from atlas import db  # noqa: E402


@pytest.fixture(autouse=True)
def base_limpia():
    for tabla in ("tareas", "proyectos", "notas", "recordatorios", "series", "entrenamientos", "rutinas", "perfil",
                  "conversacion"):
        db.ejecutar(f"DELETE FROM {tabla}")
    yield
