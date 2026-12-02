"""Gepinnte Browser-Versionen aus ``web/static/browser/manifest.json``.

Das Manifest ist die einzige Quelle der Versionsstrings: der Python-Loader
liest es aus dem Paket, der Worker holt dieselbe Datei per ``fetch``. Versionen
sind exakt (``x.y.z``); Bereichsangaben wie ``>=2.4`` oder ``~=2.4.6`` lehnt der
Lader ab, damit Pyodide und numpy im Browser nicht stillschweigend driften
(NFR-004, Abnahmekriterium Ticket #11.4).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_EXAKT = re.compile(r"^\d+\.\d+\.\d+$")
"""Nur ``x.y.z``; Range-, Caret- und Platzhalterspezifikationen fallen durch."""

MANIFEST_PFAD = (
    Path(__file__).resolve().parent.parent / "web" / "static" / "browser" / "manifest.json"
)

VERSION_FELDER = ("pyodide", "numpy", "pydantic", "pydantic_core", "pyyaml")


class ManifestFehler(ValueError):
    """Manifest fehlt, ist unvollständig oder nennt keine exakte Version."""


@dataclass(frozen=True)
class Manifest:
    """Geprüfte Browser-Konfiguration; versionierte Felder sind exakt gepinnt."""

    format: str
    format_version: int
    protokoll_version: int
    pyodide: str
    numpy: str
    pydantic: str
    pydantic_core: str
    pyyaml: str
    pyodide_url: str
    paket: str
    daten_zip: str
    bevoelkerung_npz: str
    meta: str

    @property
    def versionen(self) -> dict[str, str]:
        return {feld: str(getattr(self, feld)) for feld in VERSION_FELDER}

    @property
    def meta_erwartet(self) -> str:
        """Der ehrliche Metadaten-String aus den gepinnten Versionen (NFR-004)."""

        return f"Live im Browser, Pyodide {self.pyodide}, numpy {self.numpy}"


def _lies(pfad: Path) -> dict[str, Any]:
    try:
        inhalt = json.loads(pfad.read_text(encoding="utf-8"))
    except FileNotFoundError as ausnahme:
        raise ManifestFehler(f"{pfad}: Manifest fehlt") from ausnahme
    except json.JSONDecodeError as ausnahme:
        raise ManifestFehler(f"{pfad}: kein gültiges JSON ({ausnahme})") from ausnahme
    if not isinstance(inhalt, dict):
        raise ManifestFehler(f"{pfad}: Manifest muss ein Objekt sein")
    return inhalt


def lade_manifest(pfad: Path | str | None = None) -> Manifest:
    """Liest und prüft das Manifest; exakte Versionen sind Pflicht."""

    ziel = Path(pfad) if pfad is not None else MANIFEST_PFAD
    inhalt = _lies(ziel)
    fehlend = [
        name for name in (*VERSION_FELDER, "meta", "pyodide_url", "paket") if name not in inhalt
    ]
    if fehlend:
        raise ManifestFehler(f"{ziel}: Pflichtfelder fehlen: {', '.join(fehlend)}")
    for feld in VERSION_FELDER:
        wert = inhalt[feld]
        if not isinstance(wert, str) or not _EXAKT.fullmatch(wert):
            raise ManifestFehler(
                f"{ziel}: {feld}={wert!r} ist keine exakte Version x.y.z "
                "(Bereichsangaben sind nicht erlaubt)"
            )
    manifest = Manifest(
        format=str(inhalt.get("format", "steuerschweiz-browser")),
        format_version=int(inhalt.get("format_version", 1)),
        protokoll_version=int(inhalt.get("protokoll_version", 1)),
        pyodide=str(inhalt["pyodide"]),
        numpy=str(inhalt["numpy"]),
        pydantic=str(inhalt["pydantic"]),
        pydantic_core=str(inhalt["pydantic_core"]),
        pyyaml=str(inhalt["pyyaml"]),
        pyodide_url=str(inhalt["pyodide_url"]),
        paket=str(inhalt["paket"]),
        daten_zip=str(inhalt.get("daten_zip", "data.zip")),
        bevoelkerung_npz=str(inhalt.get("bevoelkerung_npz", "bevoelkerung.npz")),
        meta=str(inhalt["meta"]),
    )
    if manifest.meta != manifest.meta_erwartet:
        raise ManifestFehler(
            f"{ziel}: meta={manifest.meta!r} passt nicht zu den gepinnten Versionen "
            f"({manifest.meta_erwartet!r})"
        )
    return manifest


__all__ = ["MANIFEST_PFAD", "VERSION_FELDER", "Manifest", "ManifestFehler", "lade_manifest"]
