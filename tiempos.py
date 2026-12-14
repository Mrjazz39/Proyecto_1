"""Conversión pequeña y compartida para los tiempos de preparación."""
import re


_PATRON_TIEMPO = re.compile(
    r"^\s*(?:(\d{1,2})\s*(h|hora|horas)\s*)?"
    r"(?:(\d{1,4})\s*(min(?:uto)?s?|m)?)?\s*$",
    re.IGNORECASE,
)


def a_minutos(valor):
    """Convierte '30', '30 minutos' o '1 hora' a minutos; devuelve None si no vale."""
    coincidencia = _PATRON_TIEMPO.fullmatch(str(valor or ""))
    if not coincidencia:
        return None

    horas = int(coincidencia.group(1) or 0)
    minutos_indicados = int(coincidencia.group(3) or 0)
    if horas == 0 and coincidencia.group(3) is None:
        return None
    minutos = horas * 60 + minutos_indicados
    return minutos if 1 <= minutos <= 1440 else None


def mostrar_tiempo(minutos):
    if minutos < 60:
        return f"{minutos} minutos"
    horas, restantes = divmod(minutos, 60)
    texto = f"{horas} {'hora' if horas == 1 else 'horas'}"
    return f"{texto} {restantes} min" if restantes else texto
