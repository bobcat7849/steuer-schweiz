"""CLI: voller Lauf, Szenario und Markdown-Bericht (FR-014–FR-024, FR-032).

``uv run simuliere`` / ``uv run steuerschweiz lauf`` rechnet die Baseline.
``uv run szenario`` legt ein Szenario an, speichert es und vergleicht es mit der
Baseline. ``uv run bericht`` schreibt den Markdown-Bericht für die Baseline
oder für gespeicherte Szenarien. Exit-Code: ``0`` = erfolgreich, ``1`` =
Daten- oder Lauf-Fehler, ``2`` = Argumentfehler.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from .aggregation import (
    SzenarioFehler,
    als_markdown,
    erstelle_szenario,
    pruefe_provenienz,
    speichere_szenario,
    vergleiche,
)
from .aggregation.format import chf_aggregat, chf_vorzeichen, prozent, zahl
from .aggregation.lauf import Lauf
from .aggregation.szenario import SzenarioErgebnis
from .bevoelkerung import BevoelkerungFehler
from .daten import (
    Datenfehler,
    Datenstand,
    SzenarioGemeinde,
    SzenarioVorgabe,
    lade_projekt,
    lade_szenario,
    lade_szenario_vorgabe,
    szenario_pfad,
)
from .daten.schema import Steuerfuss, Tarif, Tarifstufe
from .kalibrierung import AnkerFehler


def _ort(kanton: str | None, jahr: int | None, basis: Path) -> tuple[str, int]:
    """Löst Kanton und Referenzjahr gegen ``data/projekt.yaml`` auf (FR-030)."""

    if kanton is None or jahr is None:
        projekt = lade_projekt(basis / "projekt.yaml")
        return (
            kanton.upper() if kanton is not None else projekt.kanton,
            jahr if jahr is not None else projekt.referenzjahr,
        )
    return kanton.upper(), jahr


def _argumente(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="simuliere",
        description=(
            "Voller Baseline-Lauf: Bevölkerung erzeugen, Baseline rechnen, "
            "auf die Gesamtbevölkerung hochrechnen und die Anker-Tafel ausweisen."
        ),
    )
    parser.add_argument(
        "befehl",
        nargs="?",
        choices=["lauf"],
        help="Optionaler Unterbefehl für den Aufruf über 'steuerschweiz lauf'",
    )
    parser.add_argument("--kanton", help="Kantonskürzel, z. B. ZH (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--jahr", type=int, help="Referenzjahr (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--basis", default="data", help="Wurzel der Datendateien (Vorgabe: data)")
    parser.add_argument("--haushalte", type=int, help="Testgrösse; überschreibt die Datendatei")
    parser.add_argument("--seed", type=int, help="Startwert; überschreibt die Datendatei")
    parser.add_argument(
        "--bericht",
        action="store_true",
        help="Markdown-Bericht der Baseline unter ergebnisse/ schreiben (FR-021)",
    )
    parser.add_argument(
        "--ergebnisse",
        default="ergebnisse",
        help="Wurzel der Berichte (Vorgabe: ergebnisse)",
    )
    argumente = parser.parse_args(argv)
    if argumente.seed is not None and argumente.seed < 0:
        parser.error("--seed darf nicht negativ sein")
    if argumente.haushalte is not None and argumente.haushalte <= 0:
        parser.error("--haushalte muss grösser als null sein")
    return argumente


def _schreibe_bericht(pfad: Path, text: str) -> Path:
    """Schreibt den Bericht nur, wenn sich der Inhalt ändert (deterministisch)."""

    if pfad.is_file() and pfad.read_text(encoding="utf-8") == text:
        return pfad
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(text, encoding="utf-8")
    return pfad


def _bericht_pfad(root: Path, kanton: str, jahr: int, name: str) -> Path:
    return root / kanton.lower() / str(jahr) / f"{name}.md"


def _szenario_bericht_pfad(root: Path, kanton: str, jahr: int, name: str, version: int) -> Path:
    return root / kanton.lower() / str(jahr) / f"szenario-{name}-v{version}.md"


def _prozent_oder_strich(delta: float, basis: float) -> str:
    """Prozent mit 1e-9-Divisionsschutz wie im Markdown-Bericht."""

    return prozent(delta / basis) if abs(basis) > 1e-9 else "—"


def _bericht_ausgeben(lauf: Lauf, ergebnis: SzenarioErgebnis | None, pfad: Path) -> Path:
    text = als_markdown(lauf, ergebnis=ergebnis)
    return _schreibe_bericht(pfad, text)


def main(argv: Sequence[str] | None = None) -> int:
    argumente = _argumente(argv)
    basis = Path(argumente.basis)

    try:
        kanton, jahr = _ort(argumente.kanton, argumente.jahr, basis)
    except Datenfehler as ausnahme:
        for fehler in ausnahme.fehler:
            print(f"FEHLER {fehler}", file=sys.stderr)
        print("Abbruch: Projektkonfiguration fehlt oder ist ungültig.", file=sys.stderr)
        return 1

    try:
        lauf = _rechne(
            kanton,
            jahr,
            basis,
            haushalte=argumente.haushalte,
            seed=argumente.seed,
        )
    except (Datenfehler, BevoelkerungFehler, AnkerFehler) as ausnahme:
        _drucke_fehler(ausnahme)
        return 1

    print(lauf.als_text())
    belegt = [abgleich for abgleich in lauf.abgleich if abgleich.anker.status == "belegt"]
    ausserhalb = sum(abgleich.ausserhalb for abgleich in belegt)
    print(
        f"{ausserhalb} von {len(belegt)} Ankern ausserhalb der Toleranz "
        "(NFR-012; Toleranzstatus siehe Tafel)."
    )
    if argumente.bericht:
        pfad = _bericht_ausgeben(
            lauf,
            None,
            _bericht_pfad(Path(argumente.ergebnisse), kanton, jahr, "baseline"),
        )
        print(f"Markdown-Bericht: {pfad}")
    return 0


def _rechne(
    kanton: str,
    jahr: int,
    basis: Path,
    *,
    haushalte: int | None,
    seed: int | None,
) -> Lauf:
    from .aggregation import fuehre_aus

    return fuehre_aus(kanton, jahr, basis=basis, haushalte=haushalte, seed=seed)


def _drucke_fehler(ausnahme: object) -> None:
    fehler = getattr(ausnahme, "fehler", None)
    if fehler is not None:
        for eintrag in fehler:
            print(f"FEHLER {eintrag}", file=sys.stderr)
    print(f"Abbruch: {ausnahme}", file=sys.stderr)


def _tarifstufe(text: str) -> tuple[str, int, float]:
    teile = text.split(":")
    if len(teile) != 3:
        raise argparse.ArgumentTypeError("Format tarifart:ab:satz, z. B. grundtarif:10000:4.5")
    art, ab, satz = teile
    if art not in ("grundtarif", "verheiratetentarif"):
        raise argparse.ArgumentTypeError("tarifart muss grundtarif oder verheiratetentarif sein")
    try:
        return art, int(ab), float(satz)
    except ValueError as ausnahme:
        raise argparse.ArgumentTypeError(f"ungültige Zahl in {text!r}") from ausnahme


def _gemeindesteuerfuss(text: str) -> tuple[int, float, float]:
    teile = text.split(":")
    if len(teile) != 3:
        raise argparse.ArgumentTypeError("Format bfs_id:einkommen:vermoegen, z. B. 261:119:119")
    try:
        return int(teile[0]), float(teile[1]), float(teile[2])
    except ValueError as ausnahme:
        raise argparse.ArgumentTypeError(f"ungültige Zahl in {text!r}") from ausnahme


def _ersetze_stufe(stufen: tuple[Tarifstufe, ...], ab: int, wert: float) -> tuple[Tarifstufe, ...]:
    daten = {stufe.ab: stufe.satz for stufe in stufen}
    daten[ab] = wert
    return tuple(Tarifstufe(ab=grenze, satz=satz) for grenze, satz in sorted(daten.items()))


def _aenderung_aus_cli(
    vorlage: SzenarioVorgabe | None,
    argumente: argparse.Namespace,
    datenstand: Datenstand,
) -> tuple[SzenarioVorgabe, str]:
    tarife = (
        list(vorlage.tarife)
        if vorlage is not None and vorlage.tarife is not None
        else list(datenstand.tarife.tarife)
    )
    tarife_update: tuple[Tarif, ...] | None = vorlage.tarife if vorlage is not None else None
    if argumente.tarifstufe:
        for art, ab, wert in argumente.tarifstufe:
            tarife = [
                tarif.model_copy(update={"stufen": _ersetze_stufe(tarif.stufen, ab, wert)})
                if tarif.tarifart == art
                else tarif
                for tarif in tarife
            ]
        tarife_update = tuple(tarife)

    kanton = vorlage.kantonssteuerfuss if vorlage is not None else None
    if (
        argumente.kantonssteuerfuss_einkommen is not None
        or argumente.kantonssteuerfuss_vermoegen is not None
    ):
        basis = kanton or datenstand.steuerfuesse.kantonssteuerfuss
        kanton = Steuerfuss(
            einkommen=(
                basis.einkommen
                if argumente.kantonssteuerfuss_einkommen is None
                else argumente.kantonssteuerfuss_einkommen
            ),
            vermoegen=(
                basis.vermoegen
                if argumente.kantonssteuerfuss_vermoegen is None
                else argumente.kantonssteuerfuss_vermoegen
            ),
        )

    gemeinden = {
        gemeinde.bfs_id: gemeinde
        for gemeinde in (vorlage.gemeindesteuerfuesse if vorlage is not None else ())
    }
    for bfs_id, einkommen, vermoegen in argumente.gemeindesteuerfuss:
        gemeinden[bfs_id] = SzenarioGemeinde(
            bfs_id=bfs_id, einkommen=einkommen, vermoegen=vermoegen
        )

    name = argumente.name or (vorlage.name if vorlage is not None else None)
    if name is None:
        raise SzenarioFehler("--name fehlt (oder name in der Vorlage)")
    beschreibung = argumente.beschreibung or (vorlage.beschreibung if vorlage is not None else "")
    return (
        SzenarioVorgabe(
            name=name,
            beschreibung=beschreibung,
            tarife=tarife_update,
            kantonssteuerfuss=kanton,
            gemeindesteuerfuesse=tuple(gemeinden[key] for key in sorted(gemeinden)),
        ),
        name,
    )


def szenario_main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="szenario",
        description=(
            "Szenario anlegen, speichern und mit der Baseline vergleichen "
            "(FR-019, FR-021, FR-024). Änderbar sind nur Tarifstufen und Steuerfüsse."
        ),
    )
    parser.add_argument("--kanton", help="Kantonskürzel (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--jahr", type=int, help="Referenzjahr (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--basis", default="data", help="Wurzel der Datendateien")
    parser.add_argument("--name", help="Szenario-Name (Dateiname ohne .yaml)")
    parser.add_argument("--datei", help="YAML-Vorlage mit den Änderungen")
    parser.add_argument("--laden", action="store_true", help="gespeichertes Szenario laden")
    parser.add_argument("--beschreibung", help="Beschreibung des Szenarios")
    parser.add_argument(
        "--tarifstufe",
        action="append",
        type=_tarifstufe,
        default=[],
        metavar="ART:AB:SATZ",
        help="Tarifstufe ändern, z. B. grundtarif:10000:4.5 (wiederholbar)",
    )
    parser.add_argument(
        "--kantonssteuerfuss-einkommen",
        type=float,
        help="Kantonssteuerfuss Einkommen in Prozent",
    )
    parser.add_argument(
        "--kantonssteuerfuss-vermoegen",
        type=float,
        help="Kantonssteuerfuss Vermögen in Prozent",
    )
    parser.add_argument(
        "--gemeindesteuerfuss",
        action="append",
        type=_gemeindesteuerfuss,
        default=[],
        metavar="BFS:EINKOMMEN:VERMOEGEN",
        help="Gemeindesteuerfuss ändern (wiederholbar)",
    )
    parser.add_argument("--haushalte", type=int, help="Testgrösse; überschreibt die Datendatei")
    parser.add_argument("--seed", type=int, help="Startwert; überschreibt die Datendatei")
    parser.add_argument(
        "--szenarien", help="Ablage der Szenarien (Vorgabe: data/<kanton>/<jahr>/szenarien)"
    )
    parser.add_argument("--ergebnisse", default="ergebnisse", help="Wurzel der Berichte")
    argumente = parser.parse_args(argv)
    if argumente.haushalte is not None and argumente.haushalte <= 0:
        parser.error("--haushalte muss grösser als null sein")
    if argumente.seed is not None and argumente.seed < 0:
        parser.error("--seed darf nicht negativ sein")
    if argumente.laden and (
        argumente.datei
        or argumente.tarifstufe
        or argumente.gemeindesteuerfuss
        or argumente.kantonssteuerfuss_einkommen is not None
        or argumente.kantonssteuerfuss_vermoegen is not None
        or argumente.beschreibung is not None
    ):
        parser.error(
            "--laden ist mit --datei, --tarifstufe, --gemeindesteuerfuss, "
            "--kantonssteuerfuss-einkommen/-vermoegen und --beschreibung nicht kombinierbar"
        )

    basis = Path(argumente.basis)
    try:
        kanton, jahr = _ort(argumente.kanton, argumente.jahr, basis)
    except Datenfehler as ausnahme:
        _drucke_fehler(ausnahme)
        return 1

    try:
        if argumente.laden:
            if argumente.name is None:
                parser.error("--laden verlangt --name")
            datei = lade_szenario(
                kanton, jahr, argumente.name, basis, szenarien=argumente.szenarien
            )
            lauf = _rechne(
                kanton,
                jahr,
                basis,
                haushalte=argumente.haushalte,
                seed=argumente.seed if argumente.seed is not None else datei.seed,
            )
            pruefe_provenienz(datei, lauf)
        else:
            vorlage = lade_szenario_vorgabe(argumente.datei) if argumente.datei else None
            lauf = _rechne(
                kanton,
                jahr,
                basis,
                haushalte=argumente.haushalte,
                seed=argumente.seed,
            )
            aenderung, name = _aenderung_aus_cli(vorlage, argumente, lauf.datenstand)
            datei = erstelle_szenario(
                name,
                aenderung,
                lauf,
                beschreibung=aenderung.beschreibung,
                erstellt_am=datetime.now().astimezone(),
            )
            ziel = szenario_pfad(kanton, jahr, datei.name, basis, szenarien=argumente.szenarien)
            datei = speichere_szenario(ziel, datei)
        ergebnis = vergleiche(lauf, datei)
    except (
        Datenfehler,
        BevoelkerungFehler,
        AnkerFehler,
        SzenarioFehler,
        ValidationError,
    ) as ausnahme:
        _drucke_fehler(ausnahme)
        return 1

    pfad = _bericht_ausgeben(
        lauf,
        ergebnis,
        _szenario_bericht_pfad(Path(argumente.ergebnisse), kanton, jahr, datei.name, datei.version),
    )
    _drucke_szenario(ergebnis, pfad)
    return 0


def _drucke_szenario(ergebnis: SzenarioErgebnis, pfad: Path) -> None:
    einnahmen = ergebnis.metriken.einnahmen
    gesamt = ergebnis.metriken.gewinn_verlierer.gesamt
    print(
        f"Szenario {ergebnis.szenario.name!r} Version {ergebnis.szenario.version}: "
        f"Hash {ergebnis.szenario.parameter_hash[:16]}…"
    )
    print(
        f"Datenstand-Hash {ergebnis.datenstand_hash[:16]}…, "
        f"Kalibrierung {ergebnis.kalibrierungsstand}"
    )
    delta = einnahmen.total_szenario - einnahmen.total_baseline
    print(
        f"Total Aufkommen: CHF {chf_aggregat(einnahmen.total_baseline)} → "
        f"CHF {chf_aggregat(einnahmen.total_szenario)} "
        f"({_prozent_oder_strich(delta, einnahmen.total_baseline)})"
    )
    print(
        f"Gewinner/Verlierer (Modell): {zahl(gesamt.gewinner)} / {zahl(gesamt.verlierer)}, "
        f"neutral {zahl(gesamt.neutral)}; Ø Δ CHF {chf_vorzeichen(gesamt.delta_mittel)}"
    )
    print(f"Bericht: {pfad}")


def bericht_main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bericht",
        description=(
            "Markdown-Bericht der Baseline oder gespeicherter Szenarien schreiben "
            "(FR-021, FR-023, NFR-004)."
        ),
    )
    parser.add_argument("--kanton", help="Kantonskürzel (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--jahr", type=int, help="Referenzjahr (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--basis", default="data", help="Wurzel der Datendateien")
    parser.add_argument(
        "--szenario",
        action="append",
        default=[],
        help="gespeichertes Szenario (wiederholbar; ohne Angabe: Baseline)",
    )
    parser.add_argument("--szenarien", help="Ablage der Szenarien")
    parser.add_argument("--haushalte", type=int, help="Testgrösse; überschreibt die Datendatei")
    parser.add_argument("--seed", type=int, help="Startwert; überschreibt die Datendatei")
    parser.add_argument("--ergebnisse", default="ergebnisse", help="Wurzel der Berichte")
    argumente = parser.parse_args(argv)
    if argumente.haushalte is not None and argumente.haushalte <= 0:
        parser.error("--haushalte muss grösser als null sein")
    if argumente.seed is not None and argumente.seed < 0:
        parser.error("--seed darf nicht negativ sein")

    basis = Path(argumente.basis)
    try:
        kanton, jahr = _ort(argumente.kanton, argumente.jahr, basis)
    except Datenfehler as ausnahme:
        _drucke_fehler(ausnahme)
        return 1

    if not argumente.szenario:
        try:
            lauf = _rechne(
                kanton,
                jahr,
                basis,
                haushalte=argumente.haushalte,
                seed=argumente.seed,
            )
        except (Datenfehler, BevoelkerungFehler, AnkerFehler) as ausnahme:
            _drucke_fehler(ausnahme)
            return 1
        pfad = _bericht_ausgeben(
            lauf,
            None,
            _bericht_pfad(Path(argumente.ergebnisse), kanton, jahr, "baseline"),
        )
        print(f"Bericht: {pfad}")
        return 0

    try:
        artefakte = [
            lade_szenario(kanton, jahr, name, basis, szenarien=argumente.szenarien)
            for name in argumente.szenario
        ]
        seed = argumente.seed if argumente.seed is not None else artefakte[0].seed
        if any(artefakt.seed != seed for artefakt in artefakte):
            raise SzenarioFehler("Szenarien verlangen unterschiedliche Seeds (NFR-004)")
        lauf = _rechne(kanton, jahr, basis, haushalte=argumente.haushalte, seed=seed)
        ergebnisse = [vergleiche(lauf, artefakt) for artefakt in artefakte]
    except (
        Datenfehler,
        BevoelkerungFehler,
        AnkerFehler,
        SzenarioFehler,
        ValidationError,
    ) as ausnahme:
        _drucke_fehler(ausnahme)
        return 1

    for ergebnis in ergebnisse:
        pfad = _bericht_ausgeben(
            lauf,
            ergebnis,
            _szenario_bericht_pfad(
                Path(argumente.ergebnisse),
                kanton,
                jahr,
                ergebnis.szenario.name,
                ergebnis.szenario.version,
            ),
        )
        print(f"Bericht: {pfad}")
    if len(ergebnisse) > 1:
        pfad = _schreibe_bericht(
            _bericht_pfad(Path(argumente.ergebnisse), kanton, jahr, "vergleich"),
            _vergleichsbericht(kanton, jahr, lauf, ergebnisse),
        )
        print(f"Vergleich: {pfad}")
    return 0


def _vergleichsbericht(
    kanton: str, jahr: int, lauf: Lauf, ergebnisse: Sequence[SzenarioErgebnis]
) -> str:
    zeilen = [
        f"# Szenarien im Vergleich — Kanton {kanton} {jahr}",
        "",
        f"Datenstand-Hash `{ergebnisse[0].datenstand_hash[:16]}…`, Seed {lauf.bevoelkerung.seed}.",
        "",
        "| Szenario | Version | Total Baseline CHF | Total Szenario CHF | Δ % | "
        "Gewinner | Verlierer |",
        "|---|---|---|---|---|---|---|",
    ]
    for ergebnis in ergebnisse:
        einnahmen = ergebnis.metriken.einnahmen
        gesamt = ergebnis.metriken.gewinn_verlierer.gesamt
        delta = einnahmen.total_szenario - einnahmen.total_baseline
        zeilen.append(
            "| "
            + " | ".join(
                [
                    ergebnis.szenario.name,
                    str(ergebnis.szenario.version),
                    chf_aggregat(einnahmen.total_baseline),
                    chf_aggregat(einnahmen.total_szenario),
                    _prozent_oder_strich(delta, einnahmen.total_baseline),
                    zahl(gesamt.gewinner),
                    zahl(gesamt.verlierer),
                ]
            )
            + " |"
        )
    zeilen.extend(
        [
            "",
            "Die Einzelberichte stehen unter `ergebnisse/*/szenario-<name>-v<version>.md`; "
            "die Metriken sind dort vollständig ausgewiesen (FR-023, FR-024).",
            "",
        ]
    )
    return "\n".join(zeilen)


def web_main(argv: Sequence[str] | None = None) -> int:
    """Startet die Weboberfläche; der Lauf wird beim Start einmal geladen (FR-031)."""

    parser = argparse.ArgumentParser(
        prog="steuerschweiz web",
        description=(
            "Weboberfläche: FastAPI liefert die statische Seite und rechnet jede "
            "Szenario-Änderung mit derselben Engine wie das CLI (FR-031, FR-032)."
        ),
    )
    parser.add_argument("--kanton", help="Kantonskürzel (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--jahr", type=int, help="Referenzjahr (Vorgabe: data/projekt.yaml)")
    parser.add_argument("--basis", default="data", help="Wurzel der Datendateien")
    parser.add_argument("--haushalte", type=int, help="Testgrösse; überschreibt die Datendatei")
    parser.add_argument("--seed", type=int, help="Startwert; überschreibt die Datendatei")
    parser.add_argument("--host", default="127.0.0.1", help="Bindeadresse (Vorgabe: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port (Vorgabe: 8000)")
    argumente = parser.parse_args(argv)
    if argumente.haushalte is not None and argumente.haushalte <= 0:
        parser.error("--haushalte muss grösser als null sein")
    if argumente.seed is not None and argumente.seed < 0:
        parser.error("--seed darf nicht negativ sein")

    import uvicorn

    from .web.api import create_app

    app = create_app(
        kanton=argumente.kanton,
        jahr=argumente.jahr,
        basis=Path(argumente.basis),
        haushalte=argumente.haushalte,
        seed=argumente.seed,
    )
    uvicorn.run(app, host=argumente.host, port=argumente.port, log_level="warning")
    return 0


def dispatch(argv: Sequence[str] | None = None) -> int:
    """Einstieg für ``uv run steuerschweiz <lauf|szenario|bericht|web>``."""

    argumente = list(sys.argv[1:] if argv is None else argv)
    if argumente and argumente[0] in ("szenario", "bericht"):
        befehl = argumente.pop(0)
        return szenario_main(argumente) if befehl == "szenario" else bericht_main(argumente)
    if argumente and argumente[0] == "web":
        return web_main(argumente[1:])
    if argumente and argumente[0] == "lauf":
        return main(argumente[1:])
    return main(argumente)


if __name__ == "__main__":
    raise SystemExit(dispatch())
