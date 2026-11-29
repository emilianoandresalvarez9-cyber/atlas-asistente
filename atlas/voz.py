"""Voz en la PC: palabra de activación (Vosk, local), escucha, y respuesta hablada (Edge TTS)."""
import asyncio
import io
import json
import logging
import os
import queue
import re
import subprocess
import sys
import threading
import time
import wave
from collections import deque

import numpy as np

from . import config, herramientas
from .estado import estado

log = logging.getLogger("atlas.voz")

TASA = 16000
BLOQUE = 1600  # 0,1 s
SILENCIO_FIN = 1.3  # segundos de silencio para cortar
MAX_FRASE = 20  # segundos
FIN_DICTADO = re.compile(r"\b(fin del dictado|terminá|termina|terminar dictado|basta de escuchar)\b", re.I)

_hablando = threading.Event()
_lock_habla = threading.Lock()


# ---------- Hablar ----------

def _sintetizar(texto: str) -> bytes:
    import edge_tts

    async def _run():
        audio = b""
        async for trozo in edge_tts.Communicate(texto, config.VOZ, rate="+8%").stream():
            if trozo["type"] == "audio":
                audio += trozo["data"]
        return audio

    return asyncio.run(_run())


def _reproducir_mp3(mp3: bytes) -> None:
    if sys.platform == "win32":
        # Reproductor nativo de Windows (MCI): sin dependencias extra.
        import ctypes
        ruta = config.DATA / "voz.mp3"
        ruta.write_bytes(mp3)
        mci = ctypes.windll.winmm.mciSendStringW
        mci("close atlasvoz", None, 0, None)
        if mci(f'open "{ruta}" type mpegvideo alias atlasvoz', None, 0, None) != 0:
            raise RuntimeError("MCI no pudo abrir el audio")
        mci("play atlasvoz wait", None, 0, None)
        mci("close atlasvoz", None, 0, None)
    else:
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        pygame.mixer.music.load(io.BytesIO(mp3))
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            time.sleep(0.05)


def _voz_windows(texto: str) -> None:
    """Respaldo sin internet: la voz integrada de Windows."""
    script = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              "$s.Speak($env:ATLAS_TEXTO)")
    subprocess.run(["powershell", "-NoProfile", "-Command", script], env={**os.environ, "ATLAS_TEXTO": texto},
                   timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def limpiar_para_voz(texto: str) -> str:
    texto = re.sub(r"https?://\S+", "el enlace", texto)
    texto = re.sub(r"[*_#`>\[\]|~]", "", texto)
    texto = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", "", texto)  # emojis
    return re.sub(r"\s+", " ", texto).strip()


def hablar(texto: str) -> None:
    """Dice el texto en voz alta (bloquea hasta terminar). Mientras habla no escucha."""
    texto = limpiar_para_voz(texto)
    if not texto:
        return
    with _lock_habla:
        _hablando.set()
        try:
            _reproducir_mp3(_sintetizar(texto))
        except Exception:
            log.warning("No pude usar la voz de Edge; uso la voz de Windows.", exc_info=True)
            try:
                if sys.platform == "win32":
                    _voz_windows(texto)
            except Exception:
                log.exception("Tampoco pude usar la voz de Windows")
        finally:
            time.sleep(0.25)
            _hablando.clear()


def _pitido(frec: int = 880, dur: float = 0.12):
    import sounddevice as sd
    t = np.linspace(0, dur, int(TASA * dur), False)
    sd.play((0.25 * np.sin(2 * np.pi * frec * t)).astype(np.float32), TASA)
    sd.wait()


# ---------- Escuchar ----------

def _a_wav(pcm: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TASA)
        w.writeframes(pcm)
    return buf.getvalue()


def _rms(bloque: bytes) -> float:
    a = np.frombuffer(bloque, dtype=np.int16).astype(np.float32)
    return float(np.sqrt(np.mean(a * a))) if a.size else 0.0


def _en_vocabulario(modelo, palabra: str) -> bool:
    """True si Vosk conoce la palabra (el nombre del método cambia según la versión de vosk)."""
    for metodo in ("vosk_model_find_word", "find_word"):
        f = getattr(modelo, metodo, None)
        if f:
            try:
                return f(palabra) >= 0
            except Exception:
                return False
    return False


class Oido:
    def __init__(self, cerebro):
        self.cerebro = cerebro
        self.cola: queue.Queue[bytes] = queue.Queue()
        self.umbral = 500.0

    def _callback(self, datos, _frames, _t, _status):
        if not _hablando.is_set():
            self.cola.put(bytes(datos))

    def _vaciar(self):
        while not self.cola.empty():
            self.cola.get_nowait()

    def _calibrar(self):
        muestras = [_rms(self.cola.get()) for _ in range(15)]
        self.umbral = max(300.0, float(np.median(muestras)) * 3)
        log.info("Umbral de voz: %.0f", self.umbral)

    def _grabar_frase(self, previo: list[bytes], max_seg: float = MAX_FRASE) -> bytes:
        """Graba hasta que haya silencio. Devuelve PCM 16 bits."""
        audio, silencio, hubo_voz, inicio = list(previo), 0.0, False, time.time()
        while time.time() - inicio < (max(max_seg, MAX_FRASE) if hubo_voz else max_seg):
            b = self.cola.get()
            audio.append(b)
            if _rms(b) > self.umbral:
                hubo_voz, silencio = True, 0.0
            else:
                silencio += BLOQUE / TASA
            if silencio >= SILENCIO_FIN and (hubo_voz or silencio > 4):
                break
        return b"".join(audio) if hubo_voz else b""

    def _modo_escucha(self):
        hablar("Modo escucha. Lo voy anotando todo. Diga fin del dictado para terminar.")
        partes = []
        while estado.modo_escucha:
            pcm = self._grabar_frase([], max_seg=60)
            if not pcm:
                continue
            try:
                texto = self.cerebro.transcribir(_a_wav(pcm))
            except Exception:
                log.exception("Falló la transcripción del dictado")
                continue
            if not texto:
                continue
            print(f"  [dictado] {texto}")
            if FIN_DICTADO.search(texto):
                texto = FIN_DICTADO.split(texto)[0].strip()
                if texto:
                    partes.append(texto)
                estado.modo_escucha = False
            else:
                partes.append(texto)
        transcripcion = " ".join(partes).strip()
        if not transcripcion:
            hablar("No llegué a escuchar nada para anotar.")
            return
        tema = estado.tema_escucha or "dictado"
        herramientas.guardar_nota(transcripcion, f"dictado, {tema}")
        try:
            resumen = self.cerebro.generar(
                "Resumí este dictado en 3 a 6 viñetas con ideas clave y tareas mencionadas. "
                "Dictado:\n" + transcripcion, herramientas_on=False)
        except Exception:
            log.exception("No pude resumir el dictado")
            hablar("Guardé la transcripción, pero no pude hacer el resumen.")
            return
        herramientas.guardar_nota(resumen, f"resumen, {tema}")
        hablar("Listo, guardé la transcripción y un resumen. " + resumen.split("\n")[0][:200])

    def ejecutar(self):
        try:
            self._ejecutar()
        except Exception as e:
            estado.voz_activa = False
            log.exception("La voz de la PC se detuvo")
            print(f"⚠  No pude usar el micrófono ({e}). Atlas sigue funcionando por consola y Telegram.\n"
                  "   Revisá que haya un micrófono conectado y con permiso en Configuración > Privacidad > Micrófono.")

    def _ejecutar(self):
        import sounddevice as sd
        from vosk import KaldiRecognizer, Model, SetLogLevel

        SetLogLevel(-1)
        carpeta = next((p for p in config.MODELOS.glob("vosk-model-*") if p.is_dir()), None)
        if not carpeta:
            print(f"⚠  No encontré el modelo de voz en {config.MODELOS}. Corré instalar.bat. "
                  "Mientras tanto, Atlas funciona por consola y Telegram.")
            return
        modelo = Model(str(carpeta))
        palabra = config.PALABRA_ACTIVACION
        if all(_en_vocabulario(modelo, w) for w in palabra.split()):
            # Gramática cerrada: más rápido y con menos falsas activaciones.
            gramatica = json.dumps([palabra, "[unk]"], ensure_ascii=False)
            rec = KaldiRecognizer(modelo, TASA, gramatica)
        else:
            log.warning("La palabra '%s' no está en el vocabulario de Vosk; uso reconocimiento libre.", palabra)
            rec = KaldiRecognizer(modelo, TASA)
        previo: deque[bytes] = deque(maxlen=8)

        with sd.RawInputStream(samplerate=TASA, blocksize=BLOQUE, dtype="int16", channels=1,
                               callback=self._callback):
            self._calibrar()
            estado.voz_activa = True
            print(f"🎙  {config.NOMBRE} escuchando. Diga \"{palabra}\" para hablarle.")
            while True:
                if estado.modo_escucha:
                    self._modo_escucha()
                    self._vaciar()
                    rec.Reset()
                    continue
                b = self.cola.get()
                previo.append(b)
                parcial = json.loads(rec.PartialResult()).get("partial", "") if not rec.AcceptWaveform(b) \
                    else json.loads(rec.Result()).get("text", "")
                if not re.search(rf"\b{re.escape(palabra)}\b", parcial):
                    continue
                rec.Reset()
                _pitido()
                pcm = self._grabar_frase(list(previo))
                previo.clear()
                # Conversación: después de responder sigue escuchando unos segundos sin palabra de activación.
                while pcm and not estado.modo_escucha:
                    respuesta = self.cerebro.responder("", "voz", _a_wav(pcm), "audio/wav")
                    if not respuesta:
                        break  # no se entendió nada: vuelve a esperar la palabra de activación
                    print(f"{config.NOMBRE}: {respuesta}")
                    hablar(respuesta)
                    self._vaciar()
                    if estado.modo_escucha:
                        break
                    pcm = self._grabar_frase([], max_seg=7)
                self._vaciar()
                rec.Reset()
