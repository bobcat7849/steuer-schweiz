"""E2E-Server: startet die laufende App einmal für alle Browser-Tests.

Das aiup-playwright-Plugin liefert TypeScript-Spezifikationen; dieses Projekt
ist ein reines Python-Projekt ohne Node-Build (ADR-001). Der E2E-Layer läuft
deshalb mit ``pytest-playwright`` in Python und folgt denselben Regeln:
zugängliche Locators, keine CSS-Klassen, keine ``waitForTimeout``-Wartezeiten.
Abweichung dokumentiert im Ticket-Kommentar zu #1.9.
"""

from __future__ import annotations

import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

WURZEL = Path(__file__).resolve().parents[2]
START_TIMEOUT = 180.0


def _freier_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="session")
def base_url() -> Iterator[str]:
    """Startet ``steuerschweiz web`` mit der vollen Referenzbevölkerung."""

    port = _freier_port()
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as log:
        prozess = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "steuerschweiz.cli",
                "web",
                "--kanton",
                "zh",
                "--port",
                str(port),
            ],
            cwd=WURZEL,
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
        )
        url = f"http://127.0.0.1:{port}"
        frist = time.monotonic() + START_TIMEOUT
        try:
            while time.monotonic() < frist:
                if prozess.poll() is not None:
                    log.seek(0)
                    raise RuntimeError(f"Web-App beendet:\n{log.read()}")
                try:
                    if httpx.get(f"{url}/api/stand", timeout=2.0).status_code == 200:
                        break
                except httpx.HTTPError:
                    time.sleep(0.5)
            else:
                log.seek(0)
                raise RuntimeError(f"Web-App nicht bereit nach {START_TIMEOUT} s:\n{log.read()}")
            yield url
        finally:
            prozess.terminate()
            try:
                prozess.wait(timeout=20)
            except subprocess.TimeoutExpired:
                prozess.kill()
