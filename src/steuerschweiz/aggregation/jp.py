"""JP-Aggregatblock: kalibrierte Jahreswerte, proportional zum Steuerfuss (FR-033, A-017).

Juristische Personen werden nicht mikro-simuliert (Abschnitt 2.5). Der Block
liest die kalibrierten Basiswerte je Ebene und Abgabeart aus der Datendatei
und skaliert sie im Szenario mit dem Verhältnis des jeweiligen Steuerfusses
zur Baseline. Die Basis bleibt konstant; JP-Tarife sind keine
Szenario-Parameter (FR-033(b), Q3).
"""

from __future__ import annotations

from dataclasses import dataclass

from steuerschweiz.daten.schema import JpAufkommenDatei, SteuerfuesseDatei


class JpFehler(ValueError):
    """JP-Basis oder Steuerfuss lässt keine Skalierung zu."""


@dataclass(frozen=True)
class JpTotale:
    """JP-Aufkommen je Ebene und Abgabeart, in CHF je Jahr."""

    kanton_gewinn: float
    kanton_kapital: float
    gemeinde_gewinn: float
    gemeinde_kapital: float

    @property
    def kanton(self) -> float:
        return self.kanton_gewinn + self.kanton_kapital

    @property
    def gemeinde(self) -> float:
        return self.gemeinde_gewinn + self.gemeinde_kapital

    @property
    def total(self) -> float:
        return self.kanton + self.gemeinde

    def je_abgabeart(self) -> dict[str, float]:
        """Schlüssel für die Anker-Tafel (FR-016(b))."""

        return {
            "jp_gewinn_kanton": self.kanton_gewinn,
            "jp_kapital_kanton": self.kanton_kapital,
            "jp_gewinn_gemeinde": self.gemeinde_gewinn,
            "jp_kapital_gemeinde": self.gemeinde_kapital,
        }

    def je_ebene(self) -> dict[str, float]:
        """JP-Aufkommen je Empfänger (FR-017)."""

        return {"kanton": self.kanton, "gemeinde": self.gemeinde}


def _gemeindefuesse(steuerfuesse: SteuerfuesseDatei) -> dict[int, float]:
    """Steuerfuss je Gemeinde; der Einkommensfuss ist der gemeinsame JP-Fuss."""

    return {gemeinde.bfs_id: gemeinde.einkommen for gemeinde in steuerfuesse.gemeinden}


def _faktor(basis: float, szenario: float, bezeichnung: str) -> float:
    if basis <= 0:
        raise JpFehler(f"{bezeichnung}: Basis-Steuerfuss muss grösser als null sein")
    return szenario / basis


def jp_totale(
    datei: JpAufkommenDatei,
    basis: SteuerfuesseDatei,
    szenario: SteuerfuesseDatei,
) -> JpTotale:
    """Skaliert den JP-Block mit den Steuerfüssen des Szenarios (A-017).

    Die Kantonssteuer folgt dem Kantonssteuerfuss, die Gemeindesteuer je
    Gemeinde ihrem eigenen Steuerfuss. Eine unveränderte Gemeinde behält
    ihren Basiswert; eine Änderung nur des Vermögensfusses berührt den
    JP-Block nicht, weil der Einkommensfuss der gemeinsame JP-Fuss ist.
    """

    kanton_faktor = _faktor(
        basis.kantonssteuerfuss.einkommen,
        szenario.kantonssteuerfuss.einkommen,
        "Kanton",
    )
    basis_gemeinden = _gemeindefuesse(basis)
    szenario_gemeinden = _gemeindefuesse(szenario)

    summen = {
        ("kanton", "gewinn"): 0.0,
        ("kanton", "kapital"): 0.0,
        ("gemeinde", "gewinn"): 0.0,
        ("gemeinde", "kapital"): 0.0,
    }
    for zeile in datei.zeilen:
        if zeile.ebene == "kanton":
            faktor = kanton_faktor
        else:
            if zeile.bfs_id is None:  # vom Schema ausgeschlossen; defensiv für Typen
                raise JpFehler("Gemeindezeile ohne bfs_id")
            if zeile.bfs_id not in basis_gemeinden or zeile.bfs_id not in szenario_gemeinden:
                raise JpFehler(
                    f"Gemeinde BFS {zeile.bfs_id}: Steuerfuss fehlt in Basis oder Szenario"
                )
            faktor = _faktor(
                basis_gemeinden[zeile.bfs_id],
                szenario_gemeinden[zeile.bfs_id],
                f"Gemeinde BFS {zeile.bfs_id}",
            )
        summen[(zeile.ebene, zeile.abgabeart)] += zeile.betrag_chf * faktor

    return JpTotale(
        kanton_gewinn=summen[("kanton", "gewinn")],
        kanton_kapital=summen[("kanton", "kapital")],
        gemeinde_gewinn=summen[("gemeinde", "gewinn")],
        gemeinde_kapital=summen[("gemeinde", "kapital")],
    )
