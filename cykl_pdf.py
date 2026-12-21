"""
Generowanie ładnego harmonogramu turnieju w PDF (reportlab).

Niezależne od Streamlit — przyjmuje dane (turniej, grupy, mecze) i zwraca bajty
PDF. Układ: nagłówek + karty podziału na grupy (kolory: K=róż, Junior=złoty,
M=niebieski) + tabela „Harmonogram gier" (godziny × korty). Czcionka DejaVuSans
(spakowana w repo → polskie znaki działają też na Linuksie/Streamlit Cloud).
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from io import BytesIO
from pathlib import Path

import cykl_config as C
import cykl_logic

_FONTY_OK = False


def _zarejestruj_fonty() -> None:
    global _FONTY_OK
    if _FONTY_OK:
        return
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    base = Path(__file__).parent / "fonts"
    kand_reg = [base / "DejaVuSans.ttf",
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
                Path("C:/Windows/Fonts/arial.ttf")]
    kand_bold = [base / "DejaVuSans-Bold.ttf",
                 Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                 Path("C:/Windows/Fonts/arialbd.ttf")]
    reg = next((p for p in kand_reg if p.exists()), None)
    bold = next((p for p in kand_bold if p.exists()), None) or reg
    if reg is None:
        raise RuntimeError("Brak czcionki TTF do wygenerowania PDF.")
    pdfmetrics.registerFont(TTFont("AR", str(reg)))
    pdfmetrics.registerFont(TTFont("ARB", str(bold)))
    _FONTY_OK = True


def _mins(h: str) -> int:
    try:
        a, b = str(h).split(":")
        return int(a) * 60 + int(b)
    except Exception:
        return 9999


def _kort_klucz(k: str) -> tuple:
    """Sortowanie kortów: po numerze, gdy się da (Kort 1, Kort 2, …)."""
    import re
    m = re.search(r"(\d+)", str(k))
    return (int(m.group(1)) if m else 9999, str(k))


def sygnatura(grupy: list[dict], mecze: list[dict]) -> str:
    """Krótki hash danych — do unieważniania cache PDF, gdy coś się zmieni."""
    czesci = []
    for g in sorted(grupy, key=lambda x: (str(x.get("Grupa", "")), str(x.get("Zawodnik", "")))):
        czesci.append(f"G|{g.get('Plec','')}|{g.get('Grupa','')}|{g.get('Zawodnik','')}")
    for m in sorted(mecze, key=lambda x: str(x.get("ID", ""))):
        czesci.append("M|" + "|".join(str(m.get(k, "")) for k in (
            "ID", "Grupa", "ZawodnikA", "ZawodnikB", "Kort", "Godzina",
            "GemyA", "GemyB", "Walkower")))
    return hashlib.md5("\n".join(czesci).encode("utf-8")).hexdigest()[:12]


def harmonogram_pdf(turniej: dict, grupy: list[dict], mecze: list[dict]) -> bytes:
    """Buduje PDF harmonogramu danego turnieju i zwraca bajty."""
    _zarejestruj_fonty()

    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import mm
    from reportlab.lib.colors import HexColor, white
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle,
                                    Paragraph, Spacer, HRFlowable)

    ZIELEN = HexColor("#6E9E6E"); ZIELEN_T = HexColor("#E7F0E7")
    ROSE = HexColor("#F7D6E0"); ROSE_H = HexColor("#D16A91")
    GOLD = HexColor("#FBE2B0"); GOLD_H = HexColor("#C8941F")
    BLUE = HexColor("#CFE0F3"); BLUE_H = HexColor("#2F6FB0")
    GRAFIT = HexColor("#2B3A2B"); SZARY = HexColor("#777777"); PUSTE = HexColor("#F3F1EE")
    KOL = {"K": (ROSE, ROSE_H), "J": (GOLD, GOLD_H), "M": (BLUE, BLUE_H)}

    turniej = turniej or {}
    nazwa = str(turniej.get("nazwa", "Turniej"))
    data = str(turniej.get("data", ""))

    # Składy grup: (Plec, Grupa) -> lista zawodników.
    sklad: dict[tuple[str, str], list[str]] = defaultdict(list)
    for g in grupy:
        p = str(g.get("Plec", "")).strip()
        gr = str(g.get("Grupa", "")).strip()
        z = str(g.get("Zawodnik", "")).strip()
        if p and gr and z:
            sklad[(p, gr)].append(z)

    def kat(p, gr):
        if cykl_logic.czy_junior(gr):
            return "J"
        return "K" if p == "K" else "M"

    def etyk(p, gr):
        pl = C.PLCIE.get(p, p)
        if cykl_logic.czy_junior(gr):
            return f"{pl} · JUNIOR"
        return f"{pl} · grupa {gr}"

    def tag(p, gr):
        pref = "JUN" if cykl_logic.czy_junior(gr) else ("K" if p == "K" else "M")
        return f"{pref}/{str(gr)[:1]}"

    def sort_grup(pg):
        p, gr = pg
        return (0 if p == "K" else 1, 1 if cykl_logic.czy_junior(gr) else 0, str(gr).lower())

    kolej = sorted(sklad.keys(), key=sort_grup)

    # Siatka harmonogramu: godzina -> kort -> (p, gr, a, b)
    grid: dict[str, dict] = defaultdict(dict)
    czasy, korty = set(), set()
    for m in mecze:
        g = str(m.get("Godzina", "")).strip()
        k = str(m.get("Kort", "")).strip()
        if not g or not k:
            continue
        czasy.add(g); korty.add(k)
        grid[g][k] = (str(m.get("Plec", "")).strip(), str(m.get("Grupa", "")).strip(),
                      str(m.get("ZawodnikA", "")).strip(), str(m.get("ZawodnikB", "")).strip())
    czasy = sorted(czasy, key=_mins)
    korty = sorted(korty, key=_kort_klucz)

    # Style
    st_title = ParagraphStyle("t", fontName="ARB", fontSize=20, textColor=ZIELEN, alignment=TA_CENTER, leading=23)
    st_sub = ParagraphStyle("s", fontName="AR", fontSize=10.5, textColor=GRAFIT, alignment=TA_CENTER, leading=14)
    st_h = ParagraphStyle("h", fontName="ARB", fontSize=13, textColor=ZIELEN, spaceBefore=6, spaceAfter=4)
    st_gname = ParagraphStyle("gn", fontName="ARB", fontSize=9.5, textColor=white, alignment=TA_CENTER, leading=12)
    st_player = ParagraphStyle("gp", fontName="AR", fontSize=8.8, textColor=GRAFIT, leading=12.5, alignment=TA_LEFT)
    st_cell = ParagraphStyle("c", fontName="AR", fontSize=8, textColor=GRAFIT, leading=9.6, alignment=TA_CENTER)
    st_time = ParagraphStyle("tm", fontName="ARB", fontSize=9.5, textColor=GRAFIT, alignment=TA_CENTER, leading=11)
    st_leg = ParagraphStyle("lg", fontName="AR", fontSize=8.5, textColor=GRAFIT, alignment=TA_CENTER)
    st_note = ParagraphStyle("nn", fontName="AR", fontSize=8, textColor=SZARY, leading=11)

    story = []
    story.append(Paragraph("Cykl Turniejów Singlowych NP Tennis Academy", st_title))
    podtyt = f"{nazwa.upper()}"
    if data:
        podtyt += f" · {data}"
    if korty:
        podtyt += f" · korty: {', '.join(korty)}"
    podtyt += " · mecze po 40 min"
    story.append(Paragraph(podtyt, st_sub))
    story.append(Spacer(1, 4)); story.append(HRFlowable(width="100%", thickness=1.4, color=ZIELEN)); story.append(Spacer(1, 8))

    # --- Podział na grupy ---
    if kolej:
        story.append(Paragraph("Podział na grupy", st_h))
        karty = []
        for (p, gr) in kolej:
            bg, hd = KOL[kat(p, gr)]
            gracze = sklad.get((p, gr), [])
            inner = [[Paragraph(etyk(p, gr), st_gname)]]
            for i, z in enumerate(gracze, 1):
                inner.append([Paragraph(f"{i}. {z}", st_player)])
            if len(gracze) == 3:
                inner.append([Paragraph("<font size=7 color='#888'>(grupa 3-osobowa)</font>", st_player)])
            while len(inner) < 5:
                inner.append([Paragraph("&nbsp;", st_player)])
            t = Table(inner, colWidths=[62 * mm])
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (0, 0), hd), ("BACKGROUND", (0, 1), (0, -1), bg),
                ("TOPPADDING", (0, 0), (0, 0), 4), ("BOTTOMPADDING", (0, 0), (0, 0), 4),
                ("TOPPADDING", (0, 1), (0, -1), 2), ("BOTTOMPADDING", (0, 1), (0, -1), 2),
                ("LEFTPADDING", (0, 1), (0, -1), 7), ("RIGHTPADDING", (0, 0), (0, -1), 6),
                ("BOX", (0, 0), (-1, -1), 0.6, white)]))
            karty.append(t)
        rzedy = [karty[i:i + 4] for i in range(0, len(karty), 4)]
        for r in rzedy:
            while len(r) < 4:
                r.append("")
        gt = Table(rzedy, colWidths=[64 * mm] * 4, hAlign="CENTER")
        gt.setStyle(TableStyle([
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story.append(gt); story.append(Spacer(1, 6))

        leg = Table([[Paragraph("<b>Legenda:</b>", st_leg), "", Paragraph("Kobiety", st_leg), "",
                      Paragraph("Junior", st_leg), "", Paragraph("Mężczyźni", st_leg)]],
                    colWidths=[26 * mm, 6 * mm, 22 * mm, 6 * mm, 20 * mm, 6 * mm, 24 * mm], hAlign="CENTER")
        leg.setStyle(TableStyle([
            ("BACKGROUND", (1, 0), (1, 0), ROSE), ("BACKGROUND", (3, 0), (3, 0), GOLD),
            ("BACKGROUND", (5, 0), (5, 0), BLUE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BOX", (1, 0), (1, 0), 0.4, ROSE_H), ("BOX", (3, 0), (3, 0), 0.4, GOLD_H),
            ("BOX", (5, 0), (5, 0), 0.4, BLUE_H)]))
        story.append(leg); story.append(Spacer(1, 12))

    # --- Harmonogram gier ---
    story.append(Paragraph("Harmonogram gier", st_h))
    if czasy and korty:
        usable = 297 - 24  # A4 landscape (mm) minus marginesy
        szer_kort = max(34, min(70, (usable - 22) / len(korty)))
        dane = [[Paragraph("Godzina", st_gname)] + [Paragraph(k.upper(), st_gname) for k in korty]]
        cmds = [("BACKGROUND", (0, 0), (-1, 0), ZIELEN), ("GRID", (0, 0), (-1, -1), 0.5, white),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
        for cz in czasy:
            rn = len(dane); em = _mins(cz) + 40
            row = [Paragraph(f"{cz}<br/><font size=6.5 color='#777'>–{em // 60}:{em % 60:02d}</font>", st_time)]
            cmds.append(("BACKGROUND", (0, rn), (0, rn), ZIELEN_T))
            for ci, k in enumerate(korty, 1):
                w = grid[cz].get(k)
                if w:
                    p, gr, a, b = w; bg, _ = KOL[kat(p, gr)]
                    cmds.append(("BACKGROUND", (ci, rn), (ci, rn), bg))
                    row.append(Paragraph(
                        f"<font size=6.2 color='#666'><b>{tag(p, gr)}</b></font><br/>{a} <b>vs</b> {b}", st_cell))
                else:
                    cmds.append(("BACKGROUND", (ci, rn), (ci, rn), PUSTE))
                    row.append(Paragraph("", st_cell))
            dane.append(row)
        tab = Table(dane, colWidths=[22 * mm] + [szer_kort * mm] * len(korty), repeatRows=1)
        for idx, cz in enumerate(czasy, 1):
            if cz == "13:00":
                cmds.append(("LINEABOVE", (0, idx), (-1, idx), 2.0, ZIELEN)); break
        tab.setStyle(TableStyle(cmds))
        story.append(tab); story.append(Spacer(1, 6))
    else:
        story.append(Paragraph("Godziny i korty zostaną uzupełnione przez organizatora.", st_note))
        story.append(Spacer(1, 6))

    trzy = [tag(p, gr) for (p, gr) in kolej if len(sklad[(p, gr)]) == 3]
    uwaga = "Harmonogram zbity — każdy zawodnik gra maksymalnie 2 mecze z rzędu."
    if trzy:
        uwaga += f" Grupy 3-osobowe (po 2 mecze/zawodnika): {', '.join(trzy)}."
    story.append(Paragraph(uwaga, st_note))

    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                      topMargin=12 * mm, bottomMargin=10 * mm,
                      title=f"Harmonogram {nazwa} - Cykl NP").build(story)
    return buf.getvalue()
