"""Estado compartido entre la voz, Telegram y el programador de avisos."""
from dataclasses import dataclass


@dataclass
class Estado:
    modo_escucha: bool = False
    tema_escucha: str = ""
    voz_activa: bool = False  # el micrófono de la PC está funcionando
    canal_actual: str = ""  # canal del mensaje que se está respondiendo
    perfil_cambiado: bool = False  # hay que reconstruir las instrucciones


estado = Estado()
