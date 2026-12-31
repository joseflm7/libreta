"""Libreta en la computadora del negocio.

Arranca el sistema en la red del negocio: la caja, la tableta del encargado y el celular del dueño (en el mismo Wi-Fi)
entran desde el navegador. Los datos se guardan en esta computadora y cada día se hace un respaldo automático.

Uso:  python escritorio.py        (o Libreta.exe en Windows)
"""
from __future__ import annotations

import datetime as dt
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

PUERTO = int(os.environ.get("LIBRETA_PUERTO") or 8818)


def carpeta_datos() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Libreta"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "Libreta"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "libreta"
    base.mkdir(parents=True, exist_ok=True)
    return base


def ip_local() -> str:
    """La dirección de esta computadora en la red del negocio (no envía nada a internet)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def ya_abierto() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PUERTO}/api/salud", timeout=1) as r:
            return b'"ok"' in r.read()
    except OSError:
        return False


def respaldo_diario(datos: Path) -> None:
    """Guarda una copia por día de los últimos 30 días en la carpeta respaldos."""
    from app.db import bd
    carpeta = datos / "respaldos"
    carpeta.mkdir(exist_ok=True)
    while True:
        destino = carpeta / f"libreta_{dt.date.today().isoformat()}.sqlite3"
        if not destino.exists():
            try:
                bd().respaldo(str(destino))
                for viejo in sorted(carpeta.glob("libreta_*.sqlite3"))[:-30]:
                    viejo.unlink(missing_ok=True)
            except Exception as e:      # un respaldo fallido no debe tumbar el sistema
                print("No se pudo hacer el respaldo:", e)
        time.sleep(3600)


def abrir_cuando_este_listo(url: str) -> None:
    for _ in range(80):
        try:
            urllib.request.urlopen(url + "api/salud", timeout=1)
            break
        except OSError:
            time.sleep(0.25)
    if not os.environ.get("LIBRETA_SIN_NAVEGADOR"):
        webbrowser.open(url)


def main() -> None:
    datos = carpeta_datos()
    os.environ.setdefault("LIBRETA_DB", str(datos / "libreta.sqlite3"))
    os.environ.setdefault("LIBRETA_MODO", "local")
    if ya_abierto():
        webbrowser.open(f"http://127.0.0.1:{PUERTO}/")
        return
    ip = ip_local()

    import uvicorn
    from app.main import app

    print("=" * 66)
    print(" Libreta · Administración para tu negocio")
    print(f" En esta computadora:      http://127.0.0.1:{PUERTO}/")
    print(f" Caja, tableta y celular:  http://{ip}:{PUERTO}/   (mismo Wi-Fi)")
    print(f" Datos y respaldos en:     {datos}")
    print(" Si Windows pregunta por el firewall, permite el acceso en redes privadas.")
    print(" Deja esta ventana abierta mientras el negocio esté vendiendo.")
    print("=" * 66)
    threading.Thread(target=respaldo_diario, args=(datos,), daemon=True).start()
    threading.Thread(target=abrir_cuando_este_listo, args=(f"http://127.0.0.1:{PUERTO}/",), daemon=True).start()
    uvicorn.run(app, host="0.0.0.0", port=PUERTO, log_level="warning")


if __name__ == "__main__":
    main()
