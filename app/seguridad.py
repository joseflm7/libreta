"""Contraseñas, PIN, sesiones y firma de los códigos QR del kiosco."""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import time

VENTANA_QR = 30          # segundos que dura cada código del kiosco
VENTANAS_VALIDAS = 3     # se acepta el código actual y los dos anteriores (hasta 90 s)


def hash_secreto(texto: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(texto.encode(), salt=sal, n=2 ** 14, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(sal).decode() + "$" + base64.b64encode(h).decode()


def verifica_secreto(texto: str, guardado: str) -> bool:
    try:
        _, sal, h = guardado.split("$")
        calc = hashlib.scrypt(texto.encode(), salt=base64.b64decode(sal), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(calc, base64.b64decode(h))
    except Exception:
        return False


def token() -> str:
    return secrets.token_urlsafe(32)


def huella_token(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def pin_valido(pin: str) -> bool:
    return bool(re.fullmatch(r"\d{4,8}", pin or "")) and len(set(pin)) > 1 and pin not in ("1234", "12345", "123456")


def ventana_actual(t: float | None = None) -> int:
    return int((t or time.time()) // VENTANA_QR)


def firma_qr(secreto: str, centro_id: str, ventana: int) -> str:
    m = hmac.new(secreto.encode(), f"{centro_id}:{ventana}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(m)[:12].decode()


def qr_vigente(secreto: str, centro_id: str, ventana: int, firma: str, t: float | None = None) -> bool:
    actual = ventana_actual(t)
    if not (actual - VENTANAS_VALIDAS < ventana <= actual):
        return False
    return hmac.compare_digest(firma_qr(secreto, centro_id, ventana), firma or "")


CURP = re.compile(r"^[A-Z][AEIOUX][A-Z]{2}\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])[HMX]"
                  r"(AS|BC|BS|CC|CL|CM|CS|CH|DF|DG|GT|GR|HG|JC|MC|MN|MS|NT|NL|OC|PL|QT|QR|SP|SL|SR|TC|TS|TL|VZ|YN|ZS|NE)"
                  r"[B-DF-HJ-NP-TV-Z]{3}[A-Z\d]\d$")
RFC = re.compile(r"^[A-ZÑ&]{3,4}\d{6}[A-Z\d]{3}$")


def curp_valida(curp: str) -> bool:
    return bool(CURP.match((curp or "").strip().upper()))


def rfc_valido(rfc: str) -> bool:
    return bool(RFC.match((rfc or "").strip().upper()))
