import ipaddress
from collections.abc import Iterable

UNKNOWN_IP = "unknown"


def _valid_ip(value: str) -> str | None:
    """IP en forma canónica, o None si no lo es (basura, puerto, saltos de línea...)."""
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def resolve_client_ip(peer: str | None, headers: Iterable[tuple[bytes, bytes]], hops: int) -> str:
    """IP del cliente para límites y logs (RN-10).

    Con `hops` = 0 se ignora `X-Forwarded-For` y se usa la IP del socket: así el cliente no puede
    falsearla. Cada proxy de confianza añade la IP que ve al final de la cabecera, así que con N
    proxies la del cliente es la N-ésima empezando por la derecha; lo que hay a la izquierda lo
    escribe el cliente y nunca se usa. Si ese valor no es una IP válida (o falta cabecera), se
    vuelve a la IP del socket. El resultado siempre es una IP canónica o `unknown`: es seguro
    ponerlo en un log.
    """
    socket_ip = (_valid_ip(peer) if peer else None) or UNKNOWN_IP
    if hops <= 0:
        return socket_ip
    values = [v.decode("latin1") for n, v in headers if n.lower() == b"x-forwarded-for"]
    # Sin descartar vacíos: un elemento vacío al final no es de un proxy de confianza, y quitarlo
    # desplazaría la posición y haría pasar por "cliente" lo que escribió el cliente.
    hosts = [h.strip() for h in ",".join(values).split(",")]
    if len(hosts) < hops:
        return socket_ip
    return _valid_ip(hosts[-hops]) or socket_ip
