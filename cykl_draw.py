"""
Losowanie grup i automatyczne układanie harmonogramu turnieju.

Czysta logika (bez Streamlit): z listy uczestników (osobno K i M) losuje grupy
po 4 (w razie potrzeby 3-osobowe), generuje mecze każdy-z-każdym i rozstawia je
na kortach w 40-minutowych slotach tak, by:
  • nikt nie grał dwóch meczów w tym samym slocie,
  • nikt nie grał 3 meczów z rzędu (maks. 2),
  • harmonogram był „zbity" (bez dziur w środku).
"""

from __future__ import annotations

import random
from collections import defaultdict

import cykl_config as C
import cykl_logic


def rozmiary_grup(n: int) -> list[int]:
    """Podział n zawodników na grupy: jak najwięcej 4-osobowych, reszta 3-osobowe.

    Dla n, których nie da się złożyć z samych 3 i 4 (n=2, n=5), dokłada jedną
    mniejszą grupę. Zwraca listę rozmiarów, np. 10 -> [4, 3, 3].
    """
    if n <= 0:
        return []
    if n < 3:
        return [n]
    najlepszy = None  # (liczba_czworek, liczba_trojek)
    for b in range(0, n // 3 + 1):
        rem = n - 3 * b
        if rem >= 0 and rem % 4 == 0:
            a = rem // 4
            if najlepszy is None or a > najlepszy[0]:
                najlepszy = (a, b)
    if najlepszy is not None:
        a, b = najlepszy
        return [4] * a + [3] * b
    # n = 2 lub 5 — brak rozkładu na same 3/4; dokładamy jedną 2-osobową.
    if n == 5:
        return [3, 2]
    return [2]


def _ulóż_harmonogram(mecze: list[dict], korty: list[str],
                      start_min: int, dlugosc: int = 40,
                      ranga=None) -> None:
    """Przydziela każdemu meczowi Kort i Godzinę (modyfikuje słowniki w miejscu).

    `ranga` (opcjonalnie) — funkcja mecz→liczba; mecze o niższej randze trafiają
    do wcześniejszych slotów (np. Junior/kobiety najpierw).
    """
    pozostale = list(mecze)
    if ranga is not None:
        pozostale.sort(key=ranga)
    grane: dict[str, set] = defaultdict(set)   # zawodnik -> zajęte sloty
    przydzial: dict[int, tuple[int, str]] = {}  # id(mecz) -> (slot, kort)
    liczba_kortow = max(1, len(korty))
    slot = 0
    pusty_z_rzedu = 0
    bezpiecznik = 0
    while pozostale and bezpiecznik < 10000:
        bezpiecznik += 1
        zajeci: set[str] = set()
        wybrani: list[dict] = []

        def _no3(x: str) -> bool:                # 3 mecze z rzędu — zakazane
            return (slot - 1) in grane[x] and (slot - 2) in grane[x]

        # Dwa przebiegi: najpierw „odpoczęci" (nie grali w poprzednim slocie),
        # potem reszta — żeby dobić wolne korty, ale bez serii 3 z rzędu.
        for tylko_odpoczeci in (True, False):
            for m in list(pozostale):
                if len(wybrani) >= liczba_kortow:
                    break
                a = str(m.get("ZawodnikA", "")).strip()
                b = str(m.get("ZawodnikB", "")).strip()
                if not a or not b or a in zajeci or b in zajeci:
                    continue
                if _no3(a) or _no3(b):
                    continue
                if tylko_odpoczeci and (((slot - 1) in grane[a]) or ((slot - 1) in grane[b])):
                    continue
                wybrani.append(m)
                zajeci.add(a); zajeci.add(b)

        if not wybrani:
            # Zakleszczenie: wszyscy pozostali grali w 2 poprzednich slotach.
            # Zostaw slot pusty — to „odblokuje" ich w następnym (bez serii 3 z rzędu).
            pusty_z_rzedu += 1
            if pusty_z_rzedu >= 2:  # awaryjnie, by nie zapętlić (wyjątkowo dopuść wstawienie)
                m = pozostale[0]
                przydzial[id(m)] = (slot, korty[0])
                grane[str(m.get("ZawodnikA", "")).strip()].add(slot)
                grane[str(m.get("ZawodnikB", "")).strip()].add(slot)
                pozostale.remove(m)
                pusty_z_rzedu = 0
            slot += 1
            continue

        pusty_z_rzedu = 0
        for i, m in enumerate(wybrani):
            przydzial[id(m)] = (slot, korty[i % liczba_kortow])
            grane[str(m.get("ZawodnikA", "")).strip()].add(slot)
            grane[str(m.get("ZawodnikB", "")).strip()].add(slot)
            pozostale.remove(m)
        slot += 1

    for m in mecze:
        s, k = przydzial.get(id(m), (0, korty[0]))
        total = start_min + s * dlugosc
        m["Kort"] = k
        m["Godzina"] = f"{total // 60:02d}:{total % 60:02d}"


def losuj_i_rozpisz(turniej_id: str, kobiety: list[str], mezczyzni: list[str],
                    korty: list[str], start_min: int,
                    kobiety_pierwsze: bool = True,
                    junior_grupy: list[tuple] | None = None,
                    seed: int | None = None) -> tuple[list[tuple], list[dict]]:
    """
    Losuje grupy (osobno K i M) i układa wspólny harmonogram z priorytetem czasowym.

    kobiety_pierwsze: True → kobiety dostają wcześniejsze sloty, False → mężczyźni.
    junior_grupy: istniejące grupy Junior [(Plec, Grupa, [zawodnicy])] — NIE są
      losowane, ale ich mecze zostają rozstawione ZAWSZE jako pierwsze (rano).

    Zwraca (przydzial, mecze): przydzial to wylosowane grupy K/M (bez Juniora),
    mecze to komplet meczów (K/M + Junior) z ustawionym Kort/Godzina, bez wyników.
    """
    rng = random.Random(seed)
    przydzial: list[tuple] = []
    mecze_all: list[dict] = []

    # Mecze grup Junior (istniejące) — generujemy, ale nie losujemy składu.
    for (plec, grupa, zawodnicy) in (junior_grupy or []):
        zawodnicy = [str(z).strip() for z in zawodnicy if str(z).strip()]
        if len(zawodnicy) >= 2:
            mecze_all += cykl_logic.generuj_mecze_grupy(turniej_id, plec, grupa, zawodnicy)

    for plec, lista in (("K", list(kobiety)), ("M", list(mezczyzni))):
        lista = [str(z).strip() for z in lista if str(z).strip()]
        lista = list(dict.fromkeys(lista))  # usuń duplikaty, zachowaj kolejność
        if len(lista) < 2:
            continue
        rng.shuffle(lista)
        idx = 0
        litera = ord("A")
        for rozmiar in rozmiary_grup(len(lista)):
            grupa = chr(litera); litera += 1
            czlonkowie = lista[idx:idx + rozmiar]; idx += rozmiar
            przydzial.append((plec, grupa, czlonkowie))
            mecze_all += cykl_logic.generuj_mecze_grupy(turniej_id, plec, grupa, czlonkowie)

    def _ranga(m: dict) -> tuple:
        gr = str(m.get("Grupa", "")); p = str(m.get("Plec", "")).strip()
        if cykl_logic.czy_junior(gr):          # Junior zawsze najpierw (rano)
            r = 0
        elif p == "K":
            r = 1 if kobiety_pierwsze else 2
        else:
            r = 1 if not kobiety_pierwsze else 2
        return (r, gr, str(m.get("ID", "")))

    _ulóż_harmonogram(mecze_all, korty, start_min, ranga=_ranga)
    return przydzial, mecze_all
