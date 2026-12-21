"""
Cykl Turniejów Singlowych NP Tennis Academy — aplikacja (Streamlit).

Uruchomienie:
    streamlit run app_cykl.py

Niezależna od Letniej Ligi (app.py). Publicznie widoczna, edycja tylko po
zalogowaniu administratora (korty, godziny, wyniki, składy grup).

Tryby danych:
  • Google Sheets — gdy skonfigurowany arkusz cyklu w .streamlit/secrets.toml,
  • lokalny JSON (data/cykl/) — w przeciwnym razie (podgląd i testy bez arkusza).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

import cykl_config as C
import cykl_draw
import cykl_logic
import cykl_pdf
import cykl_store as store

BASE_DIR = Path(__file__).parent
LOGO_DIR = BASE_DIR / "logo"
LOGO_POZIOME = LOGO_DIR / "logo 2.png"
LOGO_PIONOWE = LOGO_DIR / "logo 1.png"

st.set_page_config(
    page_title="Cykl Turniejów Singlowych NP Tennis Academy",
    page_icon=str(LOGO_PIONOWE) if LOGO_PIONOWE.exists() else "🏆",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# =============================================================================
#  Motyw / wygląd (inny niż liga) — wstrzyknięty CSS
# =============================================================================
TERAKOTA = "#bc5b3c"        # ceglasta terakota (kolor mączki)
TERAKOTA_CIEMNA = "#8f3f24"
GRAFIT = "#322e2a"          # ciepły grafit (nagłówki / tekst)
KREM = "#fbf6ef"            # kremowe tło
KREM_CIEPLY = "#f3ebe0"     # tło panelu bocznego
MASTERS_TLO = "#f6d7cd"     # podświetlenie kwalifikacji do Masters

st.markdown(
    f"""
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Montserrat:wght@600;700;800&display=swap');

      .stApp {{ background-color: {KREM}; }}
      section[data-testid="stSidebar"] {{ background-color: {KREM_CIEPLY}; }}
      [data-testid="stHeader"] {{ background: transparent; }}

      .ct-hero {{
          background: linear-gradient(120deg, {TERAKOTA} 0%, {TERAKOTA_CIEMNA} 100%);
          color: #fff; border-radius: 18px; padding: 22px 28px; margin-bottom: 10px;
          box-shadow: 0 8px 24px rgba(143,63,36,.28);
      }}
      .ct-hero h1 {{
          font-family: 'Montserrat', sans-serif; font-weight: 800;
          font-size: 1.7rem; margin: 0; letter-spacing: .3px;
      }}
      .ct-hero p {{ margin: .35rem 0 0; opacity: .92; font-size: .95rem; }}
      .ct-badge {{
          display:inline-block; background:{GRAFIT}; color:#fff; font-weight:700;
          padding:2px 12px; border-radius:999px; font-size:.8rem; margin-top:8px;
      }}

      /* Zakładki jako „pigułki" */
      div[data-baseweb="tab-list"] {{ gap: 6px; flex-wrap: wrap; }}
      button[data-baseweb="tab"] {{
          background: #efe4d6; border-radius: 10px 10px 0 0; padding: 6px 14px;
          font-family:'Montserrat',sans-serif; font-weight:600; color:{GRAFIT};
      }}
      button[data-baseweb="tab"][aria-selected="true"] {{
          background: {TERAKOTA}; color: #fff;
      }}
      button[data-baseweb="tab"][aria-selected="true"] p {{ color:#fff; }}

      h2, h3 {{ font-family:'Montserrat',sans-serif; color:{GRAFIT}; }}

      .ct-data {{ font-family:'Montserrat',sans-serif; font-weight:700;
                  color:{TERAKOTA_CIEMNA}; font-size:1.05rem; }}
      div[data-testid="stVerticalBlockBorderWrapper"] {{
          border-radius: 14px; background: #fffdfa;
      }}
      .stButton button[kind="primary"],
      .stFormSubmitButton button[kind="primaryFormSubmit"] {{
          background:{TERAKOTA}; border-color:{TERAKOTA}; color:#fff;
      }}
      .stButton button[kind="primary"]:hover,
      .stFormSubmitButton button[kind="primaryFormSubmit"]:hover {{
          background:{TERAKOTA_CIEMNA}; border-color:{TERAKOTA_CIEMNA};
      }}
    </style>
    """,
    unsafe_allow_html=True,
)


# =============================================================================
#  Pomocnicze
# =============================================================================
def _admin() -> bool:
    return bool(st.session_state.get("cykl_admin"))


def _etykieta_turnieju(t: dict) -> str:
    ikona = "🏆" if t["masters"] else "🎾"
    return f"{ikona} {t['data']}"


def _wynik_txt(m: dict) -> str:
    res = cykl_logic.wynik_gemowy(m)
    if res is None:
        return "—"
    return f"{res[0]}:{res[1]}"


def _int_lub_na(v):
    try:
        if v is None or str(v).strip() == "":
            return pd.NA
        return int(float(v))
    except (TypeError, ValueError):
        return pd.NA


def _blank_none(x):
    """Pusty / biały napis -> None (listy rozwijane traktują None jako brak wartości)."""
    s = "" if x is None else str(x).strip()
    return s or None


def _gem_zapis(v):
    """Wartość z listy gemów -> int, albo '' gdy puste/niepoprawne."""
    if v is None:
        return ""
    s = str(v).strip()
    if s == "":
        return ""
    try:
        return int(float(s))
    except ValueError:
        return ""


# =============================================================================
#  Nagłówek + logowanie
# =============================================================================
def naglowek() -> None:
    kol_logo, kol_tekst = st.columns([1, 6], vertical_alignment="center")
    if LOGO_PIONOWE.exists():
        kol_logo.image(str(LOGO_PIONOWE), width=92)
    kol_tekst.markdown(
        """
        <div class="ct-hero">
          <h1>Cykl Turniejów Singlowych</h1>
          <p>NP Tennis Academy · sezon 2026/2027 · 6 turniejów + finał Masters</p>
          <span class="ct-badge">Każdy z każdym w grupach · klasyfikacja generalna K / M</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def panel_logowania() -> None:
    with st.sidebar:
        st.markdown("### 🔒 Administrator")
        if _admin():
            st.success("Zalogowano jako administrator.")
            if st.button("Wyloguj"):
                st.session_state["cykl_admin"] = False
                st.rerun()
        else:
            haslo = store.haslo_admina()
            with st.form("cykl_login"):
                podane = st.text_input("Hasło administratora", type="password")
                if st.form_submit_button("Zaloguj"):
                    if haslo and podane == haslo:
                        st.session_state["cykl_admin"] = True
                        st.rerun()
                    elif not haslo:
                        st.error("Brak ustawionego hasła admina (sekcja [admin] w secrets).")
                    else:
                        st.error("Błędne hasło.")
            st.caption("Widok publiczny jest tylko do odczytu.")
        st.markdown("---")
        if _admin():
            st.caption(f"Tryb danych: **{store.tryb()}**")
        st.caption("Cykl Turniejów • NP Tennis Academy")


# =============================================================================
#  Widok: pojedynczy turniej
# =============================================================================
@st.cache_data(ttl=120, show_spinner=False)
def _pdf_harmonogram(turniej_id: str, podpis: str) -> bytes:
    """Bajty PDF harmonogramu turnieju (cache unieważniany zmianą 'podpis')."""
    t = C.turniej(turniej_id)
    grupy = [g for g in store.pobierz_grupy() if str(g.get("TurniejID", "")).strip() == turniej_id]
    mecze = [m for m in store.pobierz_mecze() if str(m.get("TurniejID", "")).strip() == turniej_id]
    return cykl_pdf.harmonogram_pdf(t, grupy, mecze)


def _przycisk_pdf(t: dict) -> None:
    """Przycisk pobrania harmonogramu PDF — widoczny dla wszystkich."""
    grupy = [g for g in store.pobierz_grupy() if str(g.get("TurniejID", "")).strip() == t["id"]]
    if not grupy:
        return
    mecze = [m for m in store.pobierz_mecze() if str(m.get("TurniejID", "")).strip() == t["id"]]
    try:
        pdf = _pdf_harmonogram(t["id"], cykl_pdf.sygnatura(grupy, mecze))
        st.download_button(
            "📄 Pobierz harmonogram PDF", data=pdf,
            file_name=f"Harmonogram_{str(t['nazwa']).replace(' ', '_')}.pdf",
            mime="application/pdf", key=f"pdf_{t['id']}")
    except Exception as e:
        st.caption("⚠️ Nie udało się wygenerować PDF.")
        with st.expander("Szczegóły (dla organizatora)"):
            st.exception(e)


def _losowanie_admin(t: dict) -> None:
    """Panel admina: wpisz uczestników → losowanie grup + automatyczny harmonogram."""
    tid = t["id"]
    grupy_all = store.pobierz_grupy()
    akt = {"K": [], "M": []}
    akt_junior: list[str] = []
    for g in grupy_all:
        if str(g.get("TurniejID", "")).strip() != tid:
            continue
        pl = str(g.get("Plec", "")).strip()
        gr = str(g.get("Grupa", "")).strip()
        z = str(g.get("Zawodnik", "")).strip()
        if cykl_logic.czy_junior(gr):
            if z:
                akt_junior.append(z)
        elif pl in akt and z:
            akt[pl].append(z)
    opcje_k = store.lista_zawodnikow("K")
    opcje_m = store.lista_zawodnikow("M")
    opcje_junior = sorted(set(opcje_k) | set(opcje_m) | set(akt_junior), key=lambda s: s.lower())

    with st.container(border=True):
        st.markdown("### 🎲 Losowanie grup i harmonogramu")
        st.caption("Wybierz uczestników (Kobiety, Mężczyźni, Junior), liczbę kortów i "
                   "godzinę startu — po kliknięciu wylosują się grupy (po 4, w razie potrzeby "
                   "3-osobowe) i ułoży się harmonogram. **Uwaga: nadpisuje to wszystkie obecne "
                   "grupy i harmonogram tego turnieju.** Junior (nastolatki) zostaje rozstawiony "
                   "zawsze rano. Nowych graczy dodasz przyciskiem „➕ Dodaj gracza do bazy” niżej.")
        with st.form(f"draw_{tid}"):
            kob = st.multiselect("👩 Kobiety", opcje_k,
                                 default=[z for z in akt["K"] if z in opcje_k],
                                 key=f"drawk_{tid}")
            mez = st.multiselect("👨 Mężczyźni", opcje_m,
                                 default=[z for z in akt["M"] if z in opcje_m],
                                 key=f"drawm_{tid}")
            nast = st.multiselect("🟡 Junior / nastolatki (grają rano)", opcje_junior,
                                  default=[z for z in akt_junior if z in opcje_junior],
                                  key=f"drawj_{tid}")
            c1, c2 = st.columns(2)
            n_kort = c1.number_input("Liczba kortów", min_value=1, max_value=6,
                                     value=4, step=1, key=f"drawn_{tid}")
            idx0 = C.GODZINY.index("09:00") if "09:00" in C.GODZINY else 0
            start = c2.selectbox("Godzina startu", C.GODZINY, index=idx0, key=f"draws_{tid}")
            kolejnosc = st.radio("Kolejność gier (kto dostaje wcześniejsze sloty)",
                                 ["Kobiety najpierw", "Mężczyźni najpierw"],
                                 horizontal=True, key=f"drawo_{tid}")
            potw = st.checkbox("Rozumiem, że to nadpisze grupy i harmonogram tego turnieju.",
                               key=f"drawc_{tid}")
            go = st.form_submit_button("🎲 Wylosuj grupy i ułóż harmonogram", type="primary")
        if go:
            if not potw:
                st.warning("Zaznacz potwierdzenie, żeby wylosować.")
                return
            licz = [len([z for z in grp if z.strip()]) for grp in (kob, mez, nast)]
            if max(licz) < 2:
                st.error("Podaj co najmniej 2 osoby w którejś z kategorii.")
                return
            try:
                h, m = start.split(":")
                start_min = int(h) * 60 + int(m)
                korty = C.KORTY[:int(n_kort)]
                przydzial, mecze = cykl_draw.losuj_i_rozpisz(
                    tid, kob, mez, nast, korty, start_min,
                    kobiety_pierwsze=kolejnosc.startswith("Kobiety"))
                store.zapisz_losowanie(tid, przydzial, mecze)
                st.toast(f"Wylosowano {len(przydzial)} grup, rozpisano {len(mecze)} meczów.")
                st.rerun()
            except Exception as e:
                st.error(f"Błąd losowania: {e}")


def widok_turnieju(t: dict) -> None:
    c_tyt, c_pdf = st.columns([4, 1], vertical_alignment="center")
    c_tyt.markdown(f"<div class='ct-data'>📅 {t['data']} — {t['nazwa']}</div>",
                   unsafe_allow_html=True)
    with c_pdf:
        _przycisk_pdf(t)
    if t["masters"]:
        st.info("🏆 **Turniej Masters (finał)** — grają zakwalifikowani z klasyfikacji "
                "generalnej (8 K + 8 M). Format ustalają organizatorzy; składy i rozpiska "
                "pojawią się tutaj po losowaniu.")

    if _admin() and not t["masters"]:
        _losowanie_admin(t)

    # Czy są grupy Junior w tym turnieju → osobna zakładka.
    juniorzy_sa = any(cykl_logic.czy_junior(g.get("Grupa", ""))
                      for g in store.pobierz_grupy()
                      if str(g.get("TurniejID", "")).strip() == t["id"])

    etykiety = [f"👩 {C.PLCIE['K']}", f"👨 {C.PLCIE['M']}"]
    if juniorzy_sa or _admin():
        etykiety.append("🧒 Junior")
    taby = st.tabs(etykiety)
    with taby[0]:
        widok_plci(t["id"], "K")
    with taby[1]:
        widok_plci(t["id"], "M")
    if len(taby) > 2:
        with taby[2]:
            widok_junior(t["id"])


def widok_plci(turniej_id: str, plec: str) -> None:
    # Grupy Junior mają własną zakładkę — tu ich nie pokazujemy.
    grupy = [g for g in store.nazwy_grup(turniej_id, plec) if not cykl_logic.czy_junior(g)]

    if not grupy and not _admin():
        st.info("Składy pojawią się po losowaniu przez organizatorów.")
        return

    for grupa in grupy:
        _karta_grupy(turniej_id, plec, grupa)

    if _admin():
        _karta_nowa_grupa(turniej_id, plec, grupy)
        _dodaj_gracza_baza(turniej_id, plec)


def widok_junior(turniej_id: str) -> None:
    """Osobna zakładka grupy Junior. Wyniki NIE liczą się do generalnej — tylko wyróżnienie."""
    grupy_all = store.pobierz_grupy()
    jun_grupy = sorted({str(g.get("Grupa", "")).strip() for g in grupy_all
                        if str(g.get("TurniejID", "")).strip() == turniej_id
                        and cykl_logic.czy_junior(g.get("Grupa", ""))})

    st.info("🧒 **Grupa Junior (nastolatki).** Wyniki **nie liczą się do klasyfikacji "
            "generalnej** — przyznawane jest wyłącznie **wyróżnienie dla zwycięzcy grupy**.")

    if not jun_grupy:
        st.caption("Brak grupy Junior. Utworzysz ją losowaniem na górze "
                   "(lista „🟡 Junior / nastolatki”).")
        return

    # Wyróżnienie — zwycięzca grupy Junior.
    mecze_all = store.pobierz_mecze()
    _wyroznienie_junior(grupy_all, mecze_all, "M")

    for grupa in jun_grupy:
        _karta_grupy(turniej_id, "M", grupa)


def _karta_grupy(turniej_id: str, plec: str, grupa: str) -> None:
    zawodnicy = store.zawodnicy_grupy(turniej_id, plec, grupa)
    mecze = cykl_logic.uporzadkuj_mecze(zawodnicy, store.mecze_grupy(turniej_id, plec, grupa))

    with st.container(border=True):
        if _admin():
            c_tyt, c_del = st.columns([6, 1], vertical_alignment="center")
            c_tyt.markdown(f"### 🎾 Grupa {grupa}")
            if c_del.button("🗑️", key=f"del_{turniej_id}_{plec}_{grupa}",
                            help="Usuń grupę"):
                try:
                    store.usun_grupe(turniej_id, plec, grupa)
                    st.toast(f"Usunięto grupę {grupa}.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Błąd: {e}")
        else:
            st.markdown(f"### 🎾 Grupa {grupa}")

        kol_tabela, kol_rozpiska = st.columns([2, 3])

        with kol_tabela:
            st.markdown("**Tabela grupy**")
            if _admin():
                _roster_admin(turniej_id, plec, grupa, zawodnicy)
            _tabela_grupy(zawodnicy, mecze)

        with kol_rozpiska:
            st.markdown("**Rozpiska meczów**")
            if _admin():
                if mecze:
                    st.caption("Rozpiska wygenerowana automatycznie — edytuj korty, "
                               "godziny i wyniki poniżej.")
                    _edytor_rozpiski(mecze, klucz=f"{turniej_id}_{plec}_{grupa}")
                else:
                    st.caption("Wpisz nazwiska w tabeli grupy obok — rozpiska meczów "
                               "wygeneruje się sama.")
            else:
                _rozpiska_publiczna(mecze)


def _rozpiska_publiczna(mecze: list[dict]) -> None:
    if not mecze:
        st.caption("Brak meczów.")
        return
    wiersze = [{
        "Mecz": f"{m.get('ZawodnikA','')} – {m.get('ZawodnikB','')}",
        "Kort": m.get("Kort", "") or "—",
        "Godzina": m.get("Godzina", "") or "—",
        "Wynik": _wynik_txt(m),
    } for m in mecze]
    df = pd.DataFrame(wiersze)
    df.index = [""] * len(df)
    st.table(df)


def _edytor_rozpiski(mecze: list[dict], klucz: str) -> None:
    if not mecze:
        st.caption("Brak meczów (dodaj skład grupy poniżej).")
        return
    def _gem_str(v):
        iv = _int_lub_na(v)
        return None if pd.isna(iv) else str(int(iv))

    df = pd.DataFrame([{
        "ID": m.get("ID", ""),
        "Mecz": f"{m.get('ZawodnikA','')} – {m.get('ZawodnikB','')}",
        "Kort": _blank_none(m.get("Kort")),
        "Godzina": _blank_none(m.get("Godzina")),
        "GemyA": _gem_str(m.get("GemyA")),
        "GemyB": _gem_str(m.get("GemyB")),
        "Walkower": cykl_logic.czy_walkower(m),
    } for m in mecze])

    # Opcje list rozwijanych; dołączamy ewentualne nietypowe wartości już zapisane,
    # żeby edytor nie oznaczył ich jako błędne.
    kort_opcje = list(C.KORTY)
    godz_opcje = list(C.GODZINY)
    for m in mecze:
        k = str(m.get("Kort", "")).strip()
        if k and k not in kort_opcje:
            kort_opcje.append(k)
        g = str(m.get("Godzina", "")).strip()
        if g and g not in godz_opcje:
            godz_opcje.append(g)

    edited = st.data_editor(
        df, key=f"ed_{klucz}", hide_index=True, width="stretch",
        column_order=["Mecz", "Kort", "Godzina", "GemyA", "GemyB", "Walkower"],
        column_config={
            "Mecz": st.column_config.TextColumn("Mecz", disabled=True),
            "Kort": st.column_config.SelectboxColumn("Kort", options=kort_opcje,
                                                     required=False),
            "Godzina": st.column_config.SelectboxColumn("Godzina", options=godz_opcje,
                                                        required=False),
            "GemyA": st.column_config.SelectboxColumn("Gemy ◀", options=C.GEMY_OPCJE,
                                                      required=False,
                                                      help="Gemy pierwszego zawodnika"),
            "GemyB": st.column_config.SelectboxColumn("Gemy ▶", options=C.GEMY_OPCJE,
                                                      required=False,
                                                      help="Gemy drugiego zawodnika"),
            "Walkower": st.column_config.CheckboxColumn(
                "W.O.", default=False,
                help="Walkower (mecz oddany). Wpisz wynik (np. 6:0) — zaliczy się do "
                     "tabeli, ale zwycięzca NIE dostanie bonusu +2 za wygraną do zera."),
        },
    )
    if st.button("💾 Zapisz rozpiskę i wyniki", key=f"save_{klucz}", type="primary"):
        try:
            for _, r in edited.iterrows():
                store.aktualizuj_mecz(str(r["ID"]), {
                    "Kort": "" if pd.isna(r["Kort"]) else str(r["Kort"]).strip(),
                    "Godzina": "" if pd.isna(r["Godzina"]) else str(r["Godzina"]).strip(),
                    "GemyA": _gem_zapis(r["GemyA"]),
                    "GemyB": _gem_zapis(r["GemyB"]),
                    "Walkower": "TAK" if (not pd.isna(r.get("Walkower"))
                                          and bool(r["Walkower"])) else "",
                })
            st.toast("Zapisano rozpiskę i wyniki.")
            st.rerun()
        except Exception as e:
            st.error(f"Błąd zapisu: {e}")


def _tabela_grupy(zawodnicy: list[str], mecze: list[dict]) -> None:
    if not zawodnicy:
        st.caption("Brak składu grupy.")
        return
    tabela = cykl_logic.standings_grupy(zawodnicy, mecze)
    komplet = all(w["Miejsce"] is not None for w in tabela) and tabela
    wiersze = [{
        "Poz.": (w["Miejsce"] if w["Miejsce"] is not None else "–"),
        "Zawodnik": w["Zawodnik"],
        "M": w["Mecze"],
        "W": w["Wygrane"],
        "+/- gemów": f"{w['Różnica gemów']:+d}",
        "Pkt": w["Punkty"] if komplet else "–",
    } for w in tabela]
    df = pd.DataFrame(wiersze)
    df.index = [""] * len(df)
    st.table(df)
    if not komplet:
        st.caption("⏳ Tabela na żywo — punkty do generalnej naliczą się po rozegraniu "
                   "wszystkich meczów grupy.")


# =============================================================================
#  Panel admina: składy grup
# =============================================================================
def _opcje_zawodnikow(plec: str, biezacy: list[str] = ()) -> list[str]:
    """Lista do selectboxów: pusty wybór + baza danej płci + ewentualni już przypisani."""
    opcje = store.lista_zawodnikow(plec)
    for z in biezacy:
        z = str(z).strip()
        if z and z not in opcje:
            opcje.append(z)
    return [""] + opcje


def _dodaj_gracza_baza(turniej_id: str, plec: str) -> None:
    """Przycisk/formularz dodania nowego gracza do bazy (źródło list rozwijanych)."""
    etykieta = C.PLCIE.get(plec, plec)
    with st.expander(f"➕ Dodaj gracza do bazy — {etykieta}"):
        st.caption(f"W bazie: {len(store.lista_zawodnikow(plec))} zawodników "
                   f"({etykieta}). Dodany gracz od razu pojawi się na listach wyboru.")
        with st.form(f"addplayer_{turniej_id}_{plec}"):
            nazwa = st.text_input("Imię i nazwisko", key=f"addp_{turniej_id}_{plec}")
            if st.form_submit_button("Dodaj gracza", type="primary"):
                if store.dodaj_zawodnika(nazwa, plec):
                    st.toast(f"Dodano do bazy: {nazwa.strip()}")
                    st.rerun()
                else:
                    st.warning("Pusta nazwa albo gracz już jest w bazie.")


def _roster_admin(turniej_id: str, plec: str, grupa: str,
                  zawodnicy: list[str]) -> None:
    """Wybór składu z listy rozwijanej — zapis regeneruje rozpiskę meczów."""
    opcje = _opcje_zawodnikow(plec, zawodnicy)
    with st.form(f"roster_{turniej_id}_{plec}_{grupa}"):
        st.caption("Wybierz zawodników z listy (do 4). Nowych dodasz przyciskiem "
                   "„➕ Dodaj gracza do bazy” poniżej. Wyniki rozegranych par zostają.")
        biez = (zawodnicy + [""] * C.ROZMIAR_GRUPY)[:C.ROZMIAR_GRUPY]
        # Sygnatura składu w kluczu → po przelosowaniu selectboxy pokazują NOWY skład
        # (bez niej Streamlit trzymałby starą wybraną wartość z session_state).
        sig = str(abs(hash(tuple(biez))) % 1_000_000)
        osoby = [st.selectbox(
                    f"Zawodnik {i+1}", opcje,
                    index=opcje.index(biez[i]) if biez[i] in opcje else 0,
                    key=f"rn_{turniej_id}_{plec}_{grupa}_{i}_{sig}")
                 for i in range(C.ROZMIAR_GRUPY)]
        zapisz = st.form_submit_button("💾 Zapisz skład", type="primary")
    if zapisz:
        _zapisz_sklad(turniej_id, plec, grupa, osoby)


def _karta_nowa_grupa(turniej_id: str, plec: str, istniejace: list[str]) -> None:
    with st.container(border=True):
        st.markdown("### ➕ Nowa grupa")
        opcje = _opcje_zawodnikow(plec)
        with st.form(f"new_{turniej_id}_{plec}"):
            nazwa = st.text_input("Nazwa grupy", value=_nastepna_litera(istniejace),
                                  max_chars=12)
            st.caption("Wybierz zawodników z listy (do 4) — rozpiska wygeneruje się sama.")
            c = st.columns(C.ROZMIAR_GRUPY)
            osoby = [c[i].selectbox(f"Zawodnik {i+1}", opcje,
                                    key=f"ng_{turniej_id}_{plec}_{i}")
                     for i in range(C.ROZMIAR_GRUPY)]
            if st.form_submit_button("Utwórz grupę", type="primary"):
                _zapisz_sklad(turniej_id, plec, nazwa.strip(), osoby, nowa=True)


def _zapisz_sklad(turniej_id: str, plec: str, grupa: str,
                  osoby: list[str], nowa: bool = False) -> None:
    osoby_cz = [o.strip() for o in osoby if o.strip()]
    if nowa and not grupa:
        st.error("Podaj nazwę grupy.")
        return
    if len(osoby_cz) < 2:
        st.error("Grupa potrzebuje co najmniej 2 zawodników.")
        return
    if len(set(osoby_cz)) != len(osoby_cz):
        st.error("Zawodnicy w grupie muszą być różni.")
        return
    try:
        store.zapisz_grupe(turniej_id, plec, grupa, osoby_cz)
        for o in osoby_cz:                       # utrzymuj bazę w zgodzie ze składami
            store.dodaj_zawodnika(o, plec)
        st.toast(f"Zapisano grupę {grupa}.")
        st.rerun()
    except Exception as e:
        st.error(f"Błąd zapisu: {e}")


def _nastepna_litera(istniejace: list[str]) -> str:
    uzyte = {s.strip().upper() for s in istniejace}
    for kod in range(ord("A"), ord("Z") + 1):
        if chr(kod) not in uzyte:
            return chr(kod)
    return ""


# =============================================================================
#  Widok: klasyfikacja generalna
# =============================================================================
def widok_generalnej() -> None:
    st.markdown("<div class='ct-data'>🏆 Klasyfikacja generalna</div>",
                unsafe_allow_html=True)
    st.caption(f"Na czerwono — pierwszych {C.LIMIT_MASTERS} zawodników w każdej kategorii, "
               "którzy na ten moment kwalifikują się do turnieju Masters.")

    grupy = store.pobierz_grupy()
    mecze = store.pobierz_mecze()

    tab_k, tab_m = st.tabs([f"👩 {C.PLCIE['K']}", f"👨 {C.PLCIE['M']}"])
    with tab_k:
        _tabela_generalna(grupy, mecze, "K")
        _wyroznienie_junior(grupy, mecze, "K")
    with tab_m:
        _tabela_generalna(grupy, mecze, "M")
        _wyroznienie_junior(grupy, mecze, "M")


def _wyroznienie_junior(grupy: list[dict], mecze: list[dict], plec: str) -> None:
    """Zwycięzca grupy Junior jako wyróżnienie (grupa Junior jest poza generalną)."""
    zwyciezcy = cykl_logic.zwyciezcy_grup_junior(grupy, mecze, plec)
    if not zwyciezcy:
        return
    st.markdown("<div class='ct-data'>🏅 Wyróżnienie — grupa Junior</div>",
                unsafe_allow_html=True)
    st.caption("Zawodnicy z grupy Junior nie są klasyfikowani w generalnej. "
               "Wyróżniamy zwycięzcę grupy.")
    for z in zwyciezcy:
        t = C.turniej(z["TurniejID"]) or {}
        etap = t.get("nazwa", z["TurniejID"])
        stan = "" if z.get("Komplet") else "  _(w trakcie)_"
        st.markdown(f"🥇 **{z['Zawodnik']}** — {z['Grupa']} ({etap}){stan}")


def _tabela_generalna(grupy: list[dict], mecze: list[dict], plec: str) -> None:
    df = cykl_logic.klasyfikacja_generalna(grupy, mecze, plec)
    if df.empty:
        st.info("Brak danych — klasyfikacja pojawi się po pierwszych rozegranych grupach.")
        return

    df = df.copy()
    df.insert(0, "Poz.", range(1, len(df) + 1))
    df["Masters"] = ["🔴" if i < C.LIMIT_MASTERS else "" for i in range(len(df))]

    limit = C.LIMIT_MASTERS

    def podswietl(row):
        kwalifikuje = row["Poz."] <= limit
        tlo = f"background-color: {MASTERS_TLO}; font-weight: 700;" if kwalifikuje else ""
        return [tlo] * len(row)

    styler = (df.style
              .apply(podswietl, axis=1)
              .hide(axis="index"))
    st.dataframe(styler, width="stretch", hide_index=True,
                 column_config={
                     "Poz.": st.column_config.NumberColumn(width="small"),
                     "Punkty": st.column_config.NumberColumn("Punkty"),
                     "Pkt za miejsca": st.column_config.NumberColumn("Pkt za miejsca"),
                     "Bonusy": st.column_config.NumberColumn("Bonusy (+2 do zera)"),
                     "Bilans gemów": st.column_config.NumberColumn(
                         "Bilans gemów", help="Gemy zdobyte − stracone w całym cyklu "
                         "(1. kryterium przy remisie punktowym)."),
                     "Turnieje": st.column_config.NumberColumn("Turnieje"),
                 })
    if len(df) > limit:
        prog = df.iloc[limit - 1]["Punkty"]
        st.caption(f"Próg kwalifikacji (miejsce {limit}.): **{prog} pkt**.")


# =============================================================================
#  Widok: strona główna
# =============================================================================
def _kafelek(ikona: str, tytul: str, opis: str) -> None:
    with st.container(border=True):
        st.markdown(
            f"<div style='font-size:1.7rem;line-height:1'>{ikona}</div>"
            f"<div style='font-family:Montserrat,sans-serif;font-weight:700;"
            f"color:{GRAFIT};margin-top:4px'>{tytul}</div>"
            f"<div style='color:#6b625a;font-size:.9rem;margin-top:2px'>{opis}</div>",
            unsafe_allow_html=True,
        )


def widok_glowna() -> None:
    st.markdown("## Witamy w Cyklu Turniejów Singlowych! 🎾")
    st.markdown(
        """
        Cieszymy się, że tu jesteś! **Cykl Turniejów Singlowych NP Tennis Academy**
        to seria **6 turniejów** zwieńczona wielkim finałem **Masters** — rozgrywki
        dla każdego, kto kocha tenisa i zdrową, sportową rywalizację.

        Grasz w **4-osobowych grupach systemem każdy z każdym**, zdobywasz punkty do
        **klasyfikacji generalnej** (osobno kobiety i mężczyźni), a **8 najlepszych**
        osób w każdej kategorii walczy o tytuł w turnieju Masters. Najważniejsze są
        gra fair, dobra atmosfera i rywalizacja z uśmiechem! 💪
        """
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        _kafelek("🗓️", "6 turniejów + Masters", "Od 22.11.2026 do finału 16.05.2027.")
    with c2:
        _kafelek("👥", "Grupy 4-osobowe", "Każdy z każdym · mecz 40 min z rozgrzewką.")
    with c3:
        _kafelek("🏆", "Najlepsza 8 → Masters", "Czołówka klasyfikacji K i M gra w finale.")

    st.markdown("### 📝 Jak dołączyć?")
    st.markdown(
        """
        - Zapisy prowadzimy **osobno na każdy turniej** przez system **Luppo** —
          link do zapisów przekazują organizatorzy.
        - Zgłaszasz się indywidualnie; grupy losujemy po zamknięciu zapisów, a
          rozpiskę meczów publikujemy najpóźniej w przeddzień turnieju.
        - Pełne zasady znajdziesz w zakładce **📜 Regulamin**.
        """
    )
    st.success("Gotowy na rywalizację? Zapisz się na najbliższy turniej i do zobaczenia "
               "na korcie! 🎾")
    st.caption("Masz pytania? Organizatorzy: Tomasz Turek · Marcel Jaskuła "
               "(kontakt w zakładce Regulamin).")


# =============================================================================
#  Widok: regulamin
# =============================================================================
def widok_regulamin() -> None:
    st.markdown("<div class='ct-data'>📜 Regulamin cyklu</div>", unsafe_allow_html=True)
    plik = BASE_DIR / "data" / "regulamin_cykl.md"
    if plik.exists():
        st.markdown(plik.read_text(encoding="utf-8"))
    else:
        st.info("Treść regulaminu znajdziesz w pliku `data/regulamin_cykl.md`.")


# =============================================================================
#  Główne
# =============================================================================
def main() -> None:
    panel_logowania()
    naglowek()

    etykiety = (["🏠 Start", "📜 Regulamin"]
                + [_etykieta_turnieju(t) for t in C.TURNIEJE]
                + ["🏆 Klasyfikacja generalna"])
    zakladki = st.tabs(etykiety)

    with zakladki[0]:
        widok_glowna()

    with zakladki[1]:
        widok_regulamin()

    for i, t in enumerate(C.TURNIEJE):
        with zakladki[i + 2]:
            try:
                widok_turnieju(t)
            except Exception as e:
                st.error("Nie udało się wczytać danych turnieju.")
                with st.expander("Szczegóły (dla organizatora)"):
                    st.exception(e)

    with zakladki[-1]:
        try:
            widok_generalnej()
        except Exception as e:
            st.error("Nie udało się wczytać klasyfikacji.")
            with st.expander("Szczegóły (dla organizatora)"):
                st.exception(e)

    st.markdown("---")
    st.caption("© 2026/2027 Cykl Turniejów Singlowych · NP Tennis Academy · "
               "aplikację stworzył **Tomek Turek** 🎾")


main()
