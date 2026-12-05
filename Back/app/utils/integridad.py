import re

from sqlalchemy.exc import IntegrityError


def es_duplicado(error: IntegrityError, restriccion: str) -> bool:
    argumentos = getattr(error.orig, "args", ())
    return len(argumentos) >= 2 and argumentos[0] == 1062 and re.search(
        rf"for key ['`](?:\w+\.)?{re.escape(restriccion)}['`]$", str(argumentos[1]),
    ) is not None
