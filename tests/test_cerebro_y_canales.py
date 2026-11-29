from types import SimpleNamespace

from atlas import cerebro as cb
from atlas import db
from atlas import herramientas as h
from atlas.estado import estado
from atlas.telegram_bot import partir
from atlas.voz import limpiar_para_voz


class ChatFalso:
    def __init__(self, registro):
        self.registro = registro

    def send_message(self, mensaje):
        self.registro.append(mensaje)
        return SimpleNamespace(text="Entendido, señor.")


class ClienteFalso:
    def __init__(self, transcripcion="recordame comprar pan"):
        self.mensajes, self.creados = [], 0
        self.transcripcion = transcripcion
        self.chats = SimpleNamespace(create=self._crear)
        self.models = SimpleNamespace(generate_content=lambda **kw: SimpleNamespace(text=self.transcripcion),
                                      list=lambda: [SimpleNamespace(name="models/gemini-flash-latest",
                                                                    supported_actions=["generateContent"])])

    def _crear(self, model, config):
        self.creados += 1
        return ChatFalso(self.mensajes)


def cerebro_falso(**kw):
    c = cb.Cerebro.__new__(cb.Cerebro)
    c.cliente = ClienteFalso(**kw)
    c.modelo = "gemini-flash-latest"
    c._chats, c._turnos, c._lock = {}, {}, __import__("threading").Lock()
    return c


def _modelos(*nombres, falla=False):
    def listar():
        if falla:
            raise RuntimeError("sin red")
        return [SimpleNamespace(name=f"models/{n}", supported_actions=["generateContent"]) for n in nombres]
    return SimpleNamespace(models=SimpleNamespace(list=listar))


def test_elegir_modelo():
    # el configurado existe
    assert cb.elegir_modelo(_modelos("gemini-2.5-flash", "gemini-3-flash"), "gemini-2.5-flash") == "gemini-2.5-flash"
    # el configurado fue retirado: usa el alias
    assert cb.elegir_modelo(_modelos("gemini-flash-latest", "gemini-3-flash"), "gemini-2.5-flash") == "gemini-flash-latest"
    # sin alias: el Flash estable más nuevo, sin lite/tts/preview
    nombres = ("gemini-3.5-flash-lite", "gemini-3-flash", "gemini-3.5-flash-preview-09", "gemini-3.5-flash-tts",
               "gemini-2.5-flash", "gemini-3-pro")
    assert cb.elegir_modelo(_modelos(*nombres), "") == "gemini-3-flash"
    # solo hay preview
    assert cb.elegir_modelo(_modelos("gemini-4-flash-preview"), "") == "gemini-4-flash-preview"
    # no se puede listar: usa lo configurado o el alias
    assert cb.elegir_modelo(_modelos(falla=True), "x") == "x"
    assert cb.elegir_modelo(_modelos(falla=True), "") == "gemini-flash-latest"


def test_error_modelo_inexistente():
    e = RuntimeError("404 NOT_FOUND. models/gemini-2.5-flash is not found for API version v1")
    assert "GEMINI_MODEL" in cb._error_legible(e)


def test_contexto_avisa_pendientes():
    assert cb.contexto().startswith("[Ahora: ")
    h.crear_tarea("vieja", fecha_limite="2020-01-01")
    assert "tareas vencidas: 1" in cb.contexto()


def test_responder_texto_guarda_conversacion():
    c = cerebro_falso()
    assert c.responder("hola", "consola") == "Entendido, señor."
    assert c.cliente.mensajes[0].startswith("[Ahora:") and c.cliente.mensajes[0].endswith("hola")
    filas = db.consultar("SELECT rol, texto FROM conversacion ORDER BY id")
    assert [f["rol"] for f in filas] == ["usuario", "asistente"]
    assert estado.canal_actual == ""


def test_audio_se_transcribe_y_se_manda_como_texto():
    c = cerebro_falso()
    c.responder("", "telegram", audio=b"OggS...", mime="audio/ogg")
    assert c.cliente.mensajes[0].endswith("recordame comprar pan")
    assert db.consultar("SELECT texto FROM conversacion WHERE rol='usuario'")[0]["texto"] == "recordame comprar pan"


def test_audio_vacio_no_llama_al_chat():
    c = cerebro_falso(transcripcion="(vacío)")
    assert "No llegué a entender" in c.responder("", "telegram", audio=b"x")
    assert c.responder("", "voz", audio=b"x") == ""  # por voz: ruido, se queda callado
    assert c.cliente.mensajes == []


def test_chat_se_reinicia_si_cambia_el_perfil_o_hay_muchos_turnos():
    c = cerebro_falso()
    c.responder("uno", "voz")
    c.responder("dos", "voz")
    assert c.cliente.creados == 1
    h.recordar_dato_personal("entrena a la mañana")
    c.responder("tres", "voz")
    assert c.cliente.creados == 2
    c._turnos["voz"] = cb.MAX_TURNOS
    c.responder("cuatro", "voz")
    assert c.cliente.creados == 3


def test_error_de_gemini_da_mensaje_claro():
    c = cerebro_falso()

    def explota(mensaje):
        raise RuntimeError("400 API key not valid. Please pass a valid API key. API_KEY_INVALID")

    c._chat("telegram").send_message = explota
    assert "clave de Gemini" in c.responder("hola", "telegram")
    assert "telegram" not in c._chats  # se descarta el chat roto


def test_partir_mensajes_largos_de_telegram():
    assert partir("hola") == ["hola"]
    texto = "\n".join(f"línea {i} " + "x" * 50 for i in range(200))
    trozos = partir(texto)
    assert all(len(t) <= 4000 for t in trozos) and len(trozos) > 1
    assert "".join(t.replace("\n", "") for t in trozos) == texto.replace("\n", "")
    assert all(len(t) <= 4000 for t in partir("a" * 9000))


def test_limpiar_para_voz():
    assert limpiar_para_voz("**Hola** 💪 mirá https://x.com/a") == "Hola mirá el enlace"
    assert limpiar_para_voz("- tarea 1\n- tarea 2") == "- tarea 1 - tarea 2"
