"""Estado compartido entre la voz, Telegram y el programador de avisos."""
from dataclasses import dataclass


@dataclass
class Estado:
    modo_escucha: bool = False
    tema_escucha: str = ""


estado = Estado()
