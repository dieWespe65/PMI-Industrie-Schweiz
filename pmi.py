#!/usr/bin/env python3
"""Monatliche Meldung: procure.ch/UBS PMI Industrie Schweiz per ntfy aufs Handy.

Verlauf liegt in data/pmi.csv (letzte Monate). Der neue Wert wird automatisch von
einer oeffentlichen Seite gelesen. Klappt das nicht, kann er von Hand im Workflow
eingegeben werden (Actions > Run workflow > Felder 'monat' und 'wert').

Umgebungsvariablen: NTFY_TOPIC, PMI_MONAT (YYYY-MM), PMI_WERT, TEST (=1: immer senden).
Fuer die Grafik wird matplotlib verwendet (ohne matplotlib kommt nur der Text).
"""
import csv
import os
import re
import sys
import urllib.request
from datetime import date, datetime
from zoneinfo import ZoneInfo

DATEI = "data/pmi.csv"
BILD = "data/pmi.png"
ANZAHL = 18  # Monate in Meldung und Grafik
QUELLE = "https://el7.ai/en/economic-calendar/indicator/el7-ch-man-procure-ch-manufacturing-pmi"
MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
ENG = {m: i + 1 for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}


def lade() -> dict:
    with open(DATEI, newline="", encoding="utf-8") as f:
        return {r["monat"]: float(r["wert"]) for r in csv.DictReader(f)}


def speichere(daten: dict) -> None:
    with open(DATEI, "w", newline="", encoding="utf-8") as f:
        f.write("monat,wert\n")
        for m in sorted(daten):
            f.write(f"{m},{daten[m]}\n")


def vormonat(d: date) -> str:
    return f"{d.year - 1}-12" if d.month == 1 else f"{d.year}-{d.month - 1:02d}"


def parse(html: str) -> dict:
    """Liest Zeilen wie 'Dec 1, 2026 | 56.70' und ordnet sie dem Vormonat zu
    (die Veroeffentlichung vom 1. Dez. gehoert zum Monat November)."""
    text = re.sub(r"<[^>]+>", " ", html)
    out = {}
    for mon, tag, jahr, wert in re.findall(
            r"\b([A-Z][a-z]{2}) (\d{1,2}), (\d{4})[\s|]+(\d{2}\.\d{1,2})\b", text):
        if mon in ENG:
            out[vormonat(date(int(jahr), ENG[mon], int(tag)))] = round(float(wert), 1)
    return out


def hole_quelle() -> dict:
    req = urllib.request.Request(QUELLE, headers={"User-Agent": "pmi-notifier/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return parse(r.read().decode("utf-8", "replace"))


def label(monat: str) -> str:
    j, m = monat.split("-")
    return f"{MONATE[int(m) - 1]} {j[2:]}"


def phase(w: float) -> str:
    return "Expansion" if w > 50 else "Schrumpfung" if w < 50 else "unverändert"


def baue_nachricht(daten: dict) -> str:
    monate = sorted(daten)[-ANZAHL:]
    letzter, vorher = monate[-1], monate[-2] if len(monate) > 1 else None
    w = daten[letzter]
    zeilen = [f"PMI Industrie Schweiz {label(letzter)}: {w:.1f} ({phase(w)})"]
    if vorher:
        d = w - daten[vorher]
        zeilen.append(f"Vormonat {daten[vorher]:.1f}, Veränderung {'▲' if d > 0 else '▼' if d < 0 else '►'} {d:+.1f}")
    schnitt = sum(daten[m] for m in monate) / len(monate)
    zeilen.append(f"Ø {len(monate)} Monate: {schnitt:.1f} · Hoch {max(daten[m] for m in monate):.1f}"
                  f" · Tief {min(daten[m] for m in monate):.1f}")
    zeilen.append("\nVerlauf (50 = keine Veränderung):")
    for m in reversed(monate):
        zeilen.append(f"{label(m)}: {daten[m]:.1f}")
    zeilen.append("\nQuelle: procure.ch / UBS")
    return "\n".join(zeilen)


def zeichne(daten: dict) -> bool:
    """Liniendiagramm der letzten Monate. Gibt False zurueck, wenn nicht moeglich."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False
    monate = sorted(daten)[-ANZAHL:]
    werte = [daten[m] for m in monate]
    x = list(range(len(monate)))
    farbe, text, grau, flaeche = "#1f6fb5", "#1d2a33", "#8a98a3", "#ffffff"
    fig, ax = plt.subplots(figsize=(9, 4.5), dpi=150, facecolor=flaeche)
    ax.set_facecolor(flaeche)
    ax.axhline(50, color=grau, lw=1, ls=(0, (4, 3)), zorder=1)
    ax.text(len(monate) - 0.55, 49.8, "50 = keine Veränderung", color=grau, fontsize=8, ha="right", va="top")
    ax.plot(x, werte, color=farbe, lw=2, zorder=3)
    ax.scatter(x, werte, s=36, color=farbe, edgecolor=flaeche, linewidth=1.5, zorder=4)
    ax.annotate(f"{werte[-1]:.1f}", (x[-1], werte[-1]), xytext=(0, 10), textcoords="offset points",
                ha="center", fontsize=11, fontweight="bold", color=text)
    i_max, i_min = werte.index(max(werte)), werte.index(min(werte))
    for i, versatz in ((i_max, 10), (i_min, -16)):
        if i != x[-1]:
            ax.annotate(f"{werte[i]:.1f}", (i, werte[i]), xytext=(0, versatz), textcoords="offset points",
                        ha="center", fontsize=9, color=text)
    ax.set_xticks(x)
    ax.set_xticklabels([label(m) for m in monate], fontsize=8, color=text, rotation=45, ha="right")
    ax.tick_params(axis="y", labelsize=8, labelcolor=text, length=0)
    ax.tick_params(axis="x", length=0)
    lo, hi = min(min(werte), 50) - 2, max(max(werte), 50) + 2
    ax.set_ylim(lo, hi)
    ax.set_xlim(-0.5, len(x) - 0.5)
    ax.grid(axis="y", color="#e3e8ec", lw=0.8)
    ax.set_axisbelow(True)
    for seite in ("top", "right", "left"):
        ax.spines[seite].set_visible(False)
    ax.spines["bottom"].set_color("#cfd6dc")
    fig.suptitle(f"PMI Industrie Schweiz, letzte {len(monate)} Monate", x=0.06, ha="left", fontsize=13,
                 fontweight="bold", color=text)
    fig.text(0.06, 0.885, "Über 50 = Expansion, unter 50 = Schrumpfung · Quelle: procure.ch / UBS",
             fontsize=8, color=grau)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(BILD, facecolor=flaeche)
    plt.close(fig)
    return True


def sende_bild(pfad: str) -> None:
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic:
        print(f"Grafik gespeichert: {pfad}")
        return
    with open(pfad, "rb") as f:
        req = urllib.request.Request(
            f"https://ntfy.sh/{topic}", data=f.read(), method="PUT",
            headers={"Filename": "pmi.png", "Title": "PMI Verlauf", "Content-Type": "image/png"})
    urllib.request.urlopen(req, timeout=60).close()


def benachrichtige(titel: str, text: str) -> None:
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic:
        if os.environ.get("GITHUB_ACTIONS"):
            raise SystemExit("NTFY_TOPIC fehlt: bitte als Repository-Secret anlegen.")
        print(titel)
        print(text)
        return
    req = urllib.request.Request(
        f"https://ntfy.sh/{topic}", data=text.encode("utf-8"),
        headers={"Title": titel.encode("utf-8")}, method="POST")
    urllib.request.urlopen(req, timeout=30).close()


def melde(daten: dict, titel: str) -> None:
    benachrichtige(titel, baue_nachricht(daten))
    try:
        if zeichne(daten):
            sende_bild(BILD)
    except Exception as e:  # Text wurde schon gesendet
        print(f"Grafik nicht gesendet: {type(e).__name__}: {e}", file=sys.stderr)


def main() -> int:
    heute = datetime.now(ZoneInfo("Europe/Zurich")).date()
    daten = lade()
    erwartet = vormonat(heute)
    neu = False

    # 1) Handeingabe hat Vorrang
    m_hand, w_hand = os.environ.get("PMI_MONAT", "").strip(), os.environ.get("PMI_WERT", "").strip()
    if m_hand or w_hand:
        if not (re.fullmatch(r"\d{4}-\d{2}", m_hand) and re.fullmatch(r"\d{2}(\.\d+)?", w_hand.replace(",", "."))):
            raise SystemExit("Handeingabe: monat als JJJJ-MM und wert wie 56.7 angeben.")
        daten[m_hand] = round(float(w_hand.replace(",", ".")), 1)
        neu = True
    elif erwartet not in daten:
        # 2) automatisch lesen, nur neue Monate uebernehmen
        try:
            for m, w in hole_quelle().items():
                if m > max(daten) and m <= erwartet:
                    daten[m] = w
                    neu = True
        except Exception as e:
            print(f"Quelle nicht lesbar: {type(e).__name__}: {e}", file=sys.stderr)

    if neu:
        speichere(daten)
        melde(daten, "PMI Schweiz")
    elif os.environ.get("TEST") == "1":
        melde(daten, "PMI Schweiz (Test)")
    elif erwartet not in daten and heute.day >= 7:
        benachrichtige("PMI Schweiz: Wert fehlt",
                       f"Der PMI für {label(erwartet)} konnte nicht automatisch geladen werden.\n"
                       "Bitte in GitHub unter Actions > Run workflow von Hand eintragen "
                       f"(monat {erwartet}).")
    else:
        print("Kein neuer Wert, keine Meldung.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
