"""
Czysta logika cyklu turniejów (bez Streamlit i bez Google Sheets).

Model:
- Mecz rozstrzygany czasem; wynik to liczba gemów (np. 6:2, 11:0).
  Zwycięzca = więcej gemów. Mecz „do zera" = przeciwnik 0 gemów.
- Grupa: 4 zawodników, każdy z każdym (6 meczów).
- Kolejność w grupie:
    1) liczba wygranych meczów,
    2) różnica gemów (zdobyte − stracone),
    3) bezpośredni pojedynek (mini-tabela wśród remisujących).
- Punkty do klasyfikacji generalnej za miejsce w grupie: 30 / 20 / 15 / 10
  (naliczane, gdy grupa jest kompletna — wszystkie mecze rozegrane).
- Bonus +2 do generalnej za każdy mecz wygrany „do zera" (liczony od razu).
"""

from __future__ import annotations

from itertools import combinations

import pandas as pd

import cykl_config as C


def czy_walkower(mecz: dict) -> bool:
    """Czy mecz był walkowerem (oddany). Wynik liczy się do tabeli, ale bez bonusu."""
    return (str(mecz.get("Walkower", "")).strip().lower()
            in ("tak", "1", "true", "wo", "walkower", "x", "yes"))


def czy_junior(grupa: str) -> bool:
    """Czy grupa jest grupą Junior (poza klasyfikacją generalną)."""
    return C.JUNIOR_ZNACZNIK in str(grupa).strip().lower()


# --- Pojedynczy mecz ----------------------------------------------------------
def wynik_gemowy(mecz: dict) -> tuple[int, int] | None:
    """(GemyA, GemyB) jako liczby, albo None gdy brak kompletnego wyniku."""
    a, b = mecz.get("GemyA", ""), mecz.get("GemyB", "")
    if a is None or b is None or str(a).strip() == "" or str(b).strip() == "":
        return None
    try:
        ga, gb = int(float(a)), int(float(b))
    except (TypeError, ValueError):
        return None
    if ga < 0 or gb < 0 or ga == gb:
        return None  # remis gemowy jest niemożliwy wg regulaminu (zawsze jest zwycięzca)
    return ga, gb


def pary_grupy(zawodnicy: list[str]) -> list[tuple[str, str]]:
    """Wszystkie pary (mecze każdy z każdym) dla listy zawodników."""
    return list(combinations(zawodnicy, 2))


def kolejnosc_par(zawodnicy: list[str]) -> list[tuple[str, str]]:
    """
    Kolejność meczów metodą kołową (round-robin), aby żaden zawodnik nie grał
    kilku meczów z rzędu. Zawodnicy grają po jednym meczu na rundę, a rundy
    układamy po kolei — dla 4 osób nikt nie ma 3 meczów pod rząd (maks. 2).
    """
    zaw = [str(z).strip() for z in zawodnicy if str(z).strip()]
    n = len(zaw)
    if n < 2:
        return []
    arr = list(zaw)
    if n % 2 == 1:        # nieparzysta liczba — dokładamy „pauzę" (None)
        arr.append(None)
        n += 1
    polowa = n // 2
    pary: list[tuple[str, str]] = []
    for _ in range(n - 1):
        for i in range(polowa):
            a, b = arr[i], arr[n - 1 - i]
            if a is not None and b is not None:
                pary.append((a, b))
        # obrót: pierwszy zawodnik stoi, reszta rotuje
        arr = [arr[0], arr[-1]] + arr[1:-1]
    return pary


def uporzadkuj_mecze(zawodnicy: list[str], mecze: list[dict]) -> list[dict]:
    """Sortuje mecze grupy wg kolejności metody kołowej (dla czytelnej rozpiski)."""
    kolej = kolejnosc_par(zawodnicy)
    indeks = {frozenset(p): i for i, p in enumerate(kolej)}

    def klucz(m: dict) -> int:
        para = frozenset({str(m.get("ZawodnikA", "")).strip(),
                          str(m.get("ZawodnikB", "")).strip()})
        return indeks.get(para, len(kolej) + 1)

    return sorted(mecze, key=klucz)


def _pusta_statystyka(nazwa: str) -> dict:
    return {
        "Zawodnik": nazwa, "Mecze": 0, "Wygrane": 0, "Przegrane": 0,
        "Gemy zdobyte": 0, "Gemy stracone": 0, "Bonusy": 0,
    }


def standings_grupy(zawodnicy: list[str], mecze: list[dict]) -> list[dict]:
    """
    Zwraca uporządkowaną listę statystyk zawodników grupy (od 1. miejsca).
    Każdy wpis zawiera też 'Różnica gemów', 'Miejsce' (gdy grupa kompletna) i
    'Punkty' (punkty do generalnej za miejsce — tylko gdy grupa kompletna).
    """
    zawodnicy = [z for z in zawodnicy if str(z).strip()]
    stat = {z: _pusta_statystyka(z) for z in zawodnicy}
    rozegrane: list[tuple[str, str, int, int]] = []  # (a, b, gemyA, gemyB)

    for m in mecze:
        res = wynik_gemowy(m)
        if res is None:
            continue
        a, b = str(m.get("ZawodnikA", "")).strip(), str(m.get("ZawodnikB", "")).strip()
        if a not in stat or b not in stat:
            continue
        ga, gb = res
        walk = czy_walkower(m)  # walkower: wynik liczymy, ale bez bonusu „do zera"
        stat[a]["Mecze"] += 1
        stat[b]["Mecze"] += 1
        stat[a]["Gemy zdobyte"] += ga
        stat[a]["Gemy stracone"] += gb
        stat[b]["Gemy zdobyte"] += gb
        stat[b]["Gemy stracone"] += ga
        if ga > gb:
            stat[a]["Wygrane"] += 1
            stat[b]["Przegrane"] += 1
            if gb == 0 and not walk:
                stat[a]["Bonusy"] += C.BONUS_DO_ZERA
        else:
            stat[b]["Wygrane"] += 1
            stat[a]["Przegrane"] += 1
            if ga == 0 and not walk:
                stat[b]["Bonusy"] += C.BONUS_DO_ZERA
        rozegrane.append((a, b, ga, gb))

    for z in stat.values():
        z["Różnica gemów"] = z["Gemy zdobyte"] - z["Gemy stracone"]

    kolejnosc = _uporzadkuj(zawodnicy, stat, rozegrane)

    # Grupa kompletna = rozegrano wszystkie pary.
    komplet = len(rozegrane) >= len(pary_grupy(zawodnicy)) and len(zawodnicy) >= 2
    wynik = []
    for i, naz in enumerate(kolejnosc, start=1):
        wpis = dict(stat[naz])
        if komplet:
            wpis["Miejsce"] = i
            wpis["Punkty"] = C.PUNKTY_ZA_MIEJSCE.get(i, 0)
        else:
            wpis["Miejsce"] = None
            wpis["Punkty"] = 0
        wynik.append(wpis)
    return wynik


def _uporzadkuj(zawodnicy: list[str], stat: dict,
                rozegrane: list[tuple[str, str, int, int]]) -> list[str]:
    """Sortuje nazwiska: wygrane → różnica gemów → bezpośredni pojedynek → nazwisko."""

    def klucz_globalny(z: str) -> tuple:
        return (stat[z]["Wygrane"], stat[z]["Różnica gemów"])

    # Malejąco po (wygrane, różnica gemów); remisy rozbijamy niżej mini-tabelą h2h.
    wstepna = sorted(zawodnicy, key=klucz_globalny, reverse=True)

    # Grupujemy po równym (wygrane, różnica) i wewnątrz stosujemy mini-tabelę h2h.
    wynik: list[str] = []
    i = 0
    while i < len(wstepna):
        j = i
        while (j < len(wstepna)
               and klucz_globalny(wstepna[j]) == klucz_globalny(wstepna[i])):
            j += 1
        remisujacy = wstepna[i:j]
        if len(remisujacy) > 1:
            remisujacy = _rozstrzygnij_h2h(remisujacy, rozegrane)
        wynik.extend(remisujacy)
        i = j
    return wynik


def _rozstrzygnij_h2h(osoby: list[str],
                      rozegrane: list[tuple[str, str, int, int]]) -> list[str]:
    """Mini-tabela wśród remisujących: wygrane między sobą → różnica gemów → nazwisko."""
    podzbior = set(osoby)
    wyg = {z: 0 for z in osoby}
    gd = {z: 0 for z in osoby}
    for a, b, ga, gb in rozegrane:
        if a in podzbior and b in podzbior:
            gd[a] += ga - gb
            gd[b] += gb - ga
            if ga > gb:
                wyg[a] += 1
            else:
                wyg[b] += 1
    # Malejąco po wygranych między sobą i różnicy gemów między sobą; na końcu nazwisko.
    return sorted(osoby, key=lambda z: (-wyg[z], -gd[z], z.lower()))


# --- Klasyfikacja generalna ---------------------------------------------------
def klasyfikacja_generalna(grupy: list[dict], mecze: list[dict],
                           plec: str) -> pd.DataFrame:
    """
    Buduje klasyfikację generalną danej płci na podstawie wszystkich turniejów.

    grupy: wiersze {TurniejID, Plec, Grupa, Zawodnik}.
    mecze: wiersze {TurniejID, Plec, Grupa, ZawodnikA, ZawodnikB, GemyA, GemyB, ...}.

    Zwraca DataFrame z kolumnami: Zawodnik, Pkt za miejsca, Bonusy, Punkty,
    Turnieje. Kolejność wg regulaminu §7 — przy remisie punktowym decydują
    kolejno: bilans gemów (cały cykl) → bezpośredni pojedynek → liczba
    zwycięstw meczowych → wynik w ostatnim turnieju → nazwisko (stabilnie).
    """
    # Grupy Junior są poza klasyfikacją generalną (patrz regulamin / decyzja organizatora):
    # pomijamy je zarówno przy rosterze, jak i przy punktach oraz statystykach remisowych.
    grupy = [g for g in grupy
             if str(g.get("Plec", "")).strip() == plec
             and not czy_junior(g.get("Grupa", ""))]
    mecze = [m for m in mecze
             if str(m.get("Plec", "")).strip() == plec
             and not czy_junior(m.get("Grupa", ""))]

    # Roster: wszyscy zawodnicy tej płci, którzy są w jakiejkolwiek grupie.
    pkt_miejsca: dict[str, int] = {}
    bonusy: dict[str, int] = {}
    turnieje_udzial: dict[str, set] = {}

    for g in grupy:
        naz = str(g.get("Zawodnik", "")).strip()
        if naz:
            pkt_miejsca.setdefault(naz, 0)
            bonusy.setdefault(naz, 0)
            turnieje_udzial.setdefault(naz, set()).add(str(g.get("TurniejID", "")).strip())

    # Składy grup: (TurniejID, Grupa) -> lista zawodników.
    sklady: dict[tuple[str, str], list[str]] = {}
    for g in grupy:
        klucz = (str(g.get("TurniejID", "")).strip(), str(g.get("Grupa", "")).strip())
        naz = str(g.get("Zawodnik", "")).strip()
        if naz:
            sklady.setdefault(klucz, []).append(naz)

    # Mecze pogrupowane po (TurniejID, Grupa).
    mecze_grupy: dict[tuple[str, str], list[dict]] = {}
    for m in mecze:
        klucz = (str(m.get("TurniejID", "")).strip(), str(m.get("Grupa", "")).strip())
        mecze_grupy.setdefault(klucz, []).append(m)

    # Punkty za miejsca (tylko kompletne grupy) + bonusy, oraz punkty per turniej.
    pkt_turniej: dict[str, dict] = {}   # naz -> {TurniejID: punkty w tym turnieju}
    for klucz, zawodnicy in sklady.items():
        tid = klucz[0]
        tabela = standings_grupy(zawodnicy, mecze_grupy.get(klucz, []))
        for wpis in tabela:
            naz = wpis["Zawodnik"]
            pts = int(wpis.get("Punkty", 0))
            bo = int(wpis.get("Bonusy", 0))
            pkt_miejsca[naz] = pkt_miejsca.get(naz, 0) + pts
            bonusy[naz] = bonusy.get(naz, 0) + bo
            pkt_turniej.setdefault(naz, {})
            pkt_turniej[naz][tid] = pkt_turniej[naz].get(tid, 0) + pts + bo

    # Statystyki z całego cyklu do rozstrzygania remisów (wszystkie rozegrane mecze).
    import re
    gemy_z: dict[str, int] = {}
    gemy_s: dict[str, int] = {}
    wygrane: dict[str, int] = {}
    for m in mecze:
        res = wynik_gemowy(m)
        if res is None:
            continue
        a = str(m.get("ZawodnikA", "")).strip()
        b = str(m.get("ZawodnikB", "")).strip()
        if not a or not b:
            continue
        ga, gb = res
        gemy_z[a] = gemy_z.get(a, 0) + ga
        gemy_s[a] = gemy_s.get(a, 0) + gb
        gemy_z[b] = gemy_z.get(b, 0) + gb
        gemy_s[b] = gemy_s.get(b, 0) + ga
        wygrane_z = a if ga > gb else b
        wygrane[wygrane_z] = wygrane.get(wygrane_z, 0) + 1

    # Ostatni rozegrany turniej cyklu (po numerze w TurniejID: t1, t2, …).
    def _tnum(t: str) -> int:
        mt = re.match(r"\D*(\d+)", str(t))
        return int(mt.group(1)) if mt else 0

    wszystkie_tid = {str(g.get("TurniejID", "")).strip() for g in grupy
                     if str(g.get("TurniejID", "")).strip()}
    last_tid = max(wszystkie_tid, key=_tnum) if wszystkie_tid else ""

    def _h2h_wins(subset: set) -> dict:
        """Zwycięstwa w bezpośrednich meczach wyłącznie wśród remisujących."""
        w = {z: 0 for z in subset}
        for m in mecze:
            res = wynik_gemowy(m)
            if res is None:
                continue
            a = str(m.get("ZawodnikA", "")).strip()
            b = str(m.get("ZawodnikB", "")).strip()
            if a in subset and b in subset:
                ga, gb = res
                w[a if ga > gb else b] += 1
        return w

    wiersze = []
    for naz in pkt_miejsca:
        pm = pkt_miejsca.get(naz, 0)
        bo = bonusy.get(naz, 0)
        wiersze.append({
            "Zawodnik": naz,
            "Pkt za miejsca": pm,
            "Bonusy": bo,
            "Punkty": pm + bo,
            "Bilans gemów": gemy_z.get(naz, 0) - gemy_s.get(naz, 0),
            "Turnieje": len(turnieje_udzial.get(naz, set())),
            "_bilans": gemy_z.get(naz, 0) - gemy_s.get(naz, 0),
            "_wygrane": wygrane.get(naz, 0),
            "_last": pkt_turniej.get(naz, {}).get(last_tid, 0),
        })

    kolumny = ["Zawodnik", "Pkt za miejsca", "Bonusy", "Punkty", "Bilans gemów", "Turnieje"]
    if not wiersze:
        return pd.DataFrame(columns=kolumny)

    # Kolejność wg regulaminu §7: Punkty → bilans gemów → bezpośredni pojedynek
    #   → liczba zwycięstw meczowych → ostatni turniej → (stabilnie) nazwisko.
    wiersze.sort(key=lambda r: (r["Punkty"], r["_bilans"]), reverse=True)
    uporzadkowane: list[dict] = []
    i = 0
    while i < len(wiersze):
        j = i
        while (j < len(wiersze)
               and (wiersze[j]["Punkty"], wiersze[j]["_bilans"])
               == (wiersze[i]["Punkty"], wiersze[i]["_bilans"])):
            j += 1
        grupa_remis = wiersze[i:j]
        if len(grupa_remis) > 1:
            hw = _h2h_wins({r["Zawodnik"] for r in grupa_remis})
            grupa_remis.sort(key=lambda r: (
                -hw.get(r["Zawodnik"], 0),
                -r["_wygrane"],
                -r["_last"],
                r["Zawodnik"].lower(),
            ))
        uporzadkowane.extend(grupa_remis)
        i = j

    return pd.DataFrame(uporzadkowane)[kolumny]


def zwyciezcy_grup_junior(grupy: list[dict], mecze: list[dict],
                          plec: str) -> list[dict]:
    """
    Zwycięzcy grup Junior danej płci (do wyróżnienia — poza generalną).

    Zwraca listę wpisów {TurniejID, Grupa, Zawodnik, Wygrane, Różnica gemów,
    Komplet} — po jednym na każdą grupę Junior (1. miejsce wg zwykłych reguł grupy).
    """
    grupy_j = [g for g in grupy
               if str(g.get("Plec", "")).strip() == plec
               and czy_junior(g.get("Grupa", ""))]
    sklady: dict[tuple[str, str], list[str]] = {}
    for g in grupy_j:
        klucz = (str(g.get("TurniejID", "")).strip(), str(g.get("Grupa", "")).strip())
        naz = str(g.get("Zawodnik", "")).strip()
        if naz:
            sklady.setdefault(klucz, []).append(naz)

    mecze_j: dict[tuple[str, str], list[dict]] = {}
    for m in mecze:
        if str(m.get("Plec", "")).strip() != plec or not czy_junior(m.get("Grupa", "")):
            continue
        klucz = (str(m.get("TurniejID", "")).strip(), str(m.get("Grupa", "")).strip())
        mecze_j.setdefault(klucz, []).append(m)

    out: list[dict] = []
    for klucz, zaw in sorted(sklady.items()):
        tabela = standings_grupy(zaw, mecze_j.get(klucz, []))
        if not tabela:
            continue
        top = tabela[0]
        out.append({
            "TurniejID": klucz[0], "Grupa": klucz[1], "Zawodnik": top["Zawodnik"],
            "Wygrane": top.get("Wygrane", 0), "Różnica gemów": top.get("Różnica gemów", 0),
            "Komplet": top.get("Miejsce") == 1,
        })
    return out


def generuj_mecze_grupy(turniej_id: str, plec: str, grupa: str,
                        zawodnicy: list[str]) -> list[dict]:
    """Tworzy wiersze meczów (każdy z każdym) dla grupy — bez wyników/kortów."""
    zawodnicy = [z for z in zawodnicy if str(z).strip()]
    mecze = []
    for i, (a, b) in enumerate(kolejnosc_par(zawodnicy), start=1):
        mecze.append({
            "ID": f"{turniej_id}-{plec}-{grupa}-{i}",
            "TurniejID": turniej_id, "Plec": plec, "Grupa": grupa,
            "ZawodnikA": a, "ZawodnikB": b,
            "Kort": "", "Godzina": "", "GemyA": "", "GemyB": "", "Walkower": "",
        })
    return mecze
