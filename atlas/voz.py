"""Voz en la PC: palabra de activación (Vosk, local), escucha, y respuesta hablada (Edge TTS)."""
import asyncio
import io
import json
import logging
import queue
import re
import threading
import time
import wave
from collections import deque

import numpy as np
import sounddevice as sd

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


def hablar(texto: str) -> None:
    """Dice el texto en voz alta (bloquea hasta terminar). Mientras habla no escucha."""
    texto = re.sub(r"[*_#`>\[\]]", "", texto).strip()
    if not texto:
        return
    with _lock_habla:
        _hablando.set()
        try:
            import pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.music.load(io.BytesIO(_sintetizar(texto)))
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                time.sleep(0.05)
        except Exception:
            log.exception("No pude hablar; muestro el texto")
            print(f"{config.NOMBRE}: {texto}")
        finally:
            time.sleep(0.2)
            _hablando.clear()


def _pitido(frec: int = 880, dur: float = 0.12):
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
            texto = self.cerebro.transcribir(_a_wav(pcm))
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
        resumen = self.cerebro.generar(
            "Resumí este dictado en 3 a 6 viñetas con ideas clave y tareas mencionadas. "
            "No uses herramientas. Dictado:\n" + transcripcion)
        herramientas.guardar_nota(resumen, f"resumen, {tema}")
        hablar("Listo, guardé la transcripción y un resumen. " + resumen.split("\n")[0][:200])

    def ejecutar(self):
        from vosk import KaldiRecognizer, Model, SetLogLevel

        SetLogLevel(-1)
        carpeta = next((p for p in config.MODELOS.glob("vosk-model-*") if p.is_dir()), None)
        if not carpeta:
            log.error("No encontré el modelo de Vosk en %s. Corré instalar.ps1.", config.MODELOS)
            return
        modelo = Model(str(carpeta))
        palabra = config.PALABRA_ACTIVACION
        if all(modelo.find_word(w) >= 0 for w in palabra.split()):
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
                    print(f"{config.NOMBRE}: {respuesta}")
                    hablar(respuesta)
                    self._vaciar()
                    pcm = self._grabar_frase([], max_seg=7)
                self._vaciar()
                rec.Reset()
