"""Etykiety odpowiedzi, etapy, „do zrobienia”, statystyki kampanii, szkic odpowiedzi."""
import re, time

from . import rdzen as R

UNSUB = re.compile(r"wypisz|wypisa[cć]|usu[nń]\w*\s+(m[oó]j|moje|mnie|adres|z\s+(listy|bazy))|nie\s+(chc[eę]|[zż]ycz[eę]\s+sobie)\s+(otrzymywa|dostawa|wi[eę]cej)|"
                    r"prosz[eę]\s+o\s+nie\s*(wysy[lł]anie|przesy[lł]anie)|unsubscribe|remove me|rodo.{0,40}usun|nie\s+wyra[zż]a\w*\s+zgod", re.I)
NO = re.compile(r"^\s*(nie\s*(,|\.|!|jestem zainteresowan|dzi[eę]kuj)|dzi[eę]kuj[eę],?\s*(ale\s*)?nie|nie\s+skorzystam|nie\s+jeste[sś]my\s+zainteresowan)", re.I)

PROMPT = """Jesteś asystentem Andrzeja (agent ubezpieczeniowy, inPartners). Wysłał mailing ({typ}: „{temat}”). Poniżej odpowiedź odbiorcy.
Oceń ją. Odpowiedz wyłącznie JSON-em:
{{"etykieta": "zainteresowany|pytanie|pozniej|nie|wypisz|autoodpowiedz|inne", "streszczenie": "jedno krótkie zdanie po polsku",
  "telefon": "numer, jeśli podał", "termin": "proponowany termin rozmowy, jeśli jest"}}
zainteresowany = chce rozmowy/spotkania/szczegółów; pytanie = dopytuje; pozniej = nie teraz, wróćmy za jakiś czas;
nie = odmawia; wypisz = prosi o usunięcie / nie wysyłanie; autoodpowiedz = automat, urlop; inne = coś innego.

ODPOWIEDŹ:
{text}"""

DRAFT = """Napisz krótką, ciepłą i konkretną odpowiedź mailową @@DOP@@ (inPartners) na wiadomość poniżej.
Kontekst kampanii: {typ} — „{temat}”. Etykieta odpowiedzi: {etykieta}. Cel: {cel}.
Po polsku, forma „Pan/Pani” jeśli rozmówca jej używa. Bez obietnic finansowych i bez danych, których nie ma w wiadomości.
Gdy ktoś prosi o wypisanie — tylko potwierdź usunięcie adresu i przeproś za kłopot. Zakończ podpisem „@@IMIE@@”.
Odpowiedz wyłącznie JSON-em: {{"temat": "Re: …", "tresc": "…"}}

WIADOMOŚĆ ({kto}):
{text}"""
import prywatne as _P                                                           # 2.57: imię i nazwisko z data/prywatne.json
DRAFT = DRAFT.replace("@@DOP@@", _P.get("wlasciciel_dopelniacz")).replace("@@IMIE@@", _P.get("wlasciciel_imie") or "podpis nadawcy")


def rule_label(row):
    if row["etykieta"] == "zly_adres":
        return "zly_adres"
    if row["auto"]:
        return "autoodpowiedz"
    text = row["tresc"] or ""
    if UNSUB.search(text[:1500]) or UNSUB.search(row["temat"] or ""):
        return "wypisz"
    if NO.search(text[:200]):
        return "nie"
    return ""


def label(c, row, ask=None):
    """Etykieta (najpierw reguły, potem model) → odpowiedź gotowa, osoba: etap, telefon, lista „nie wysyłać”."""
    camp = c.execute("SELECT * FROM kampanie WHERE id=(SELECT kampania FROM osoby WHERE email=?)", (row["email"],)).fetchone()
    typ = camp["typ"] if camp else "rekrutacja"
    lab, summary, tel = rule_label(row), "", ""
    if not lab and ask:
        raw = ask(PROMPT.format(typ=R.TYPY.get(typ, R.TYPY["rekrutacja"])[0].lower(), temat=camp["nazwa"] if camp else "", text=(row["tresc"] or "")[:3500])) or {}
        lab = raw.get("etykieta") if raw.get("etykieta") in R.ETYKIETY else "inne"
        summary, tel = str(raw.get("streszczenie") or "")[:200], R.phone(str(raw.get("telefon") or ""))
    lab = lab or "inne"
    tel = tel or R.phone(row["tresc"] or "")
    c.execute("UPDATE odpowiedzi SET etykieta=?, streszczenie=?, status='gotowa', kampania=? WHERE msgid=?",
              (lab, summary or (row["tresc"] or "")[:160].replace("\n", " "), camp["id"] if camp else 0, row["msgid"]))
    kind = "odpowiedz" if lab not in ("autoodpowiedz", "zly_adres") else "auto"
    if (row["kanal"] if "kanal" in row.keys() else "mail") != "whatsapp":           # WhatsApp jest już na osi czasu
        R.event(c, "mail-in:" + row["msgid"], row["email"], row["kiedy"], kind, camp["id"] if camp else 0,
                f"{R.ETYKIETY[lab]}: {row['temat'] or ''}", summary or (row["tresc"] or "")[:400])
    if lab in ("autoodpowiedz",):
        return lab
    c.execute("UPDATE osoby SET etykieta=?, telefon=CASE WHEN telefon='' THEN ? ELSE telefon END, "
              "odlozone_do=CASE WHEN ?='pozniej' THEN ? ELSE odlozone_do END, zmieniono=? WHERE email=?",
              (lab, tel, lab, row["kiedy"] + 30 * 86400, R.stamp(), row["email"]))
    if lab in ("wypisz", "zly_adres"):
        R.dont_send(c, row["email"], R.ETYKIETY[lab])
        R.advance(c, row["email"], "zly_adres" if lab == "zly_adres" else "odmowa", typ)
    elif lab == "nie":
        R.advance(c, row["email"], "odmowa", typ)
    else:
        R.advance(c, row["email"], "odpowiedz", typ)
    return lab


def label_pending(c, ask=None, limit=20):
    rows = c.execute("SELECT * FROM odpowiedzi WHERE status='czeka' ORDER BY kiedy LIMIT ?", (limit,)).fetchall()
    for r in rows:
        label(c, r, ask)
        c.commit()
    return len(rows)


# ================================================================ decyzje — żadna odpowiedź nie znika, dopóki jej nie obsłużysz

def decide(c, msgid, decision, note=""):
    """Twoja decyzja o odpowiedzi. Każda zostaje w historii (oś czasu osoby)."""
    r = c.execute("SELECT * FROM odpowiedzi WHERE msgid=?", (msgid,)).fetchone()
    if not r or decision not in R.DECYZJE:
        return False
    c.execute("UPDATE odpowiedzi SET obsluzona=1, decyzja=?, kiedy_decyzja=? WHERE msgid=?", (decision, R.stamp(), msgid))
    o = c.execute("SELECT o.*, k.typ FROM osoby o LEFT JOIN kampanie k ON k.id=o.kampania WHERE o.email=?", (r["email"],)).fetchone()
    typ = (o["typ"] if o else None) or "rekrutacja"
    if decision == "wypisz":
        R.dont_send(c, r["email"], "decyzja Andrzeja")
        R.advance(c, r["email"], "odmowa", typ)
    elif decision == "spotkanie":
        R.advance(c, r["email"], "spotkanie", typ)
    elif decision == "pozniej":
        c.execute("UPDATE osoby SET etykieta='pozniej', odlozone_do=? WHERE email=?", (time.time() + 30 * 86400, r["email"]))
    elif decision == "zamknij" and o and o["etap"] in ("wyslano", "odpowiedz") and r["etykieta"] == "nie":
        R.advance(c, r["email"], "odmowa", typ)
    if decision in ("odpisalem", "spotkanie"):
        c.execute("UPDATE osoby SET ostatni_do=MAX(ostatni_do, ?) WHERE email=?", (time.time(), r["email"]))
    R.event(c, f"decyzja:{msgid}:{time.time():.0f}", r["email"], time.time(), "decyzja", r["kampania"], R.DECYZJE[decision], note)
    return True


def auto_handled(c):
    """Odpowiedzi, na które już odpisałeś (mail albo WhatsApp po ich wiadomości) → obsłużone automatycznie."""
    n = c.execute("UPDATE odpowiedzi SET obsluzona=1, decyzja='auto', kiedy_decyzja=? WHERE obsluzona=0 AND status='gotowa' AND auto=0 "
                  "AND etykieta NOT IN ('wypisz','zly_adres') AND kiedy < (SELECT ostatni_do FROM osoby o WHERE o.email=odpowiedzi.email)",
                  (R.stamp(),)).rowcount
    return n


def inbox(c, filtr="", limit=300):
    """Nieobsłużone odpowiedzi (mail i WhatsApp), najstarsze ważne najpierw; automaty i zwrotki osobno."""
    where, args = "r.obsluzona=0", []
    if filtr == "automaty":
        where += " AND r.etykieta IN ('autoodpowiedz','zly_adres')"
    elif filtr in R.ETYKIETY:
        where += " AND r.etykieta=?"
        args.append(filtr)
    elif filtr != "wszystkie":
        where += " AND r.etykieta NOT IN ('autoodpowiedz','zly_adres')"
    rows = c.execute(f"SELECT r.*, o.nazwa, o.etap, k.nazwa kn FROM odpowiedzi r LEFT JOIN osoby o ON o.email=r.email "
                     f"LEFT JOIN kampanie k ON k.id=r.kampania WHERE {where} ORDER BY r.status='czeka' DESC, r.kiedy LIMIT ?", args + [limit]).fetchall()
    counts = {k: v for k, v in c.execute("SELECT etykieta, COUNT(*) FROM odpowiedzi WHERE obsluzona=0 GROUP BY etykieta")}
    return [dict(r) for r in rows], counts


# ================================================================ do zrobienia

def todo(c, now=None):
    """Lista spraw do ruchu z Twojej strony, najważniejsze pierwsze."""
    now = now or time.time()
    out = []
    for o in c.execute("SELECT o.*, k.nazwa kn, k.typ FROM osoby o LEFT JOIN kampanie k ON k.id=o.kampania "
                       "WHERE o.etap NOT IN ('odmowa','zly_adres') AND (o.ostatni_od>0 OR o.ostatnie_spotkanie>0 OR o.odlozone_do>0) "
                       "AND k.status='aktywna'"):                                # 2.40.2: tylko śledzone kampanie (nie propozycje)
        o = dict(o)
        last_out = o["ostatni_do"]
        final = o["etap"] == R.stages(o["typ"] or "rekrutacja")[-1]
        if final:
            continue
        if o["etykieta"] == "pozniej" and o["odlozone_do"]:
            if now >= o["odlozone_do"] and last_out < o["odlozone_do"] - 25 * 86400:
                out.append((3, "wroc", o, f"Prosił(a), żeby wrócić później — minął miesiąc ({R.day(o['ostatni_od'])})."))
            continue
        if o["ostatni_od"] > last_out and o["etykieta"] not in ("nie", "wypisz", "zly_adres"):
            age = now - o["ostatni_od"]
            out.append((0 if age > 86400 else 1, "odpisz", o, ("Czeka na Twoją odpowiedź — napisał(a) " + R.ago(o["ostatni_od"], now)) if age > 86400
                        else "Nowa odpowiedź — " + R.ago(o["ostatni_od"], now)))
            continue
        if o["ostatnie_spotkanie"] and o["ostatnie_spotkanie"] < now - 2 * 86400 and last_out < o["ostatnie_spotkanie"] \
                and o["ostatni_od"] < o["ostatnie_spotkanie"]:
            out.append((2, "po_spotkaniu", o, f"Po spotkaniu {R.day(o['ostatnie_spotkanie'])} nie było dalszego kontaktu."))
            continue
        if o["etykieta"] in R.CIEPLE and o["etap"] != "wyslano":
            last = max(o["ostatni_od"], last_out, o["ostatnie_spotkanie"])
            if last < now - 7 * 86400 and last_out >= o["ostatni_od"]:
                out.append((3, "ucichl", o, f"Ucichł(a) — ostatni kontakt {R.ago(last, now)}. Warto się przypomnieć."))
    out.sort(key=lambda x: (x[0], -(x[2]["ostatni_od"] or 0)))
    return [{"priorytet": p, "rodzaj": k, "osoba": o, "opis": d} for p, k, o, d in out]


# ================================================================ statystyki

def stats(c, cid):
    """Statystyki kampanii; kampania główna liczy się razem ze swoimi podkampaniami."""
    k = dict(c.execute("SELECT * FROM kampanie WHERE id=?", (cid,)).fetchone())
    ids = R.family(c, cid)
    q = ",".join("?" * len(ids))
    st = R.stages(k["typ"])
    rows = c.execute(f"SELECT o.etap, o.etykieta, o.email FROM osoby o WHERE o.email IN (SELECT email FROM wyslane WHERE kampania IN ({q}))", ids).fetchall()
    sent = c.execute(f"SELECT COUNT(DISTINCT email) FROM wyslane WHERE kampania IN ({q})", ids).fetchone()[0]
    funnel = []
    for i, s_ in enumerate(st):
        n = sum(1 for r in rows if r["etap"] not in R.ZAMKNIETE and R.stage_index(k["typ"], r["etap"]) >= i) if i else sent
        if i == 1:
            n += sum(1 for r in rows if r["etap"] == "odmowa")                      # odmowa to też odpowiedź
        funnel.append({"etap": s_, "nazwa": R.ETAP[s_], "n": n, "proc": round(100 * n / sent, 1) if sent else 0})
    labels = {}
    for r in rows:
        if r["etykieta"]:
            labels[r["etykieta"]] = labels.get(r["etykieta"], 0) + 1
    goal_stage = k["cel_etap"] or st[-1]
    gi = st.index(goal_stage) if goal_stage in st else len(st) - 1
    done = sum(1 for r in rows if r["etap"] not in R.ZAMKNIETE and R.stage_index(k["typ"], r["etap"]) >= gi)
    clients = c.execute(f"SELECT COUNT(DISTINCT w.email) FROM wyslane w JOIN klienci k ON k.email=w.email WHERE w.kampania IN ({q})", ids).fetchone()[0]
    blocked = c.execute(f"SELECT COUNT(DISTINCT w.email) FROM wyslane w JOIN nie_wysylac n ON n.email=w.email WHERE w.kampania IN ({q}) "
                        "AND w.kiedy > (SELECT MIN(z.kiedy) FROM zdarzenia z WHERE z.email=w.email AND z.rodzaj='odpowiedz' AND z.tytul LIKE 'wypisz%')",
                        ids).fetchone()[0]
    subs = []
    for sub in c.execute("SELECT id FROM kampanie WHERE rodzic=? AND status<>'ukryta' ORDER BY ostatnia DESC", (cid,)).fetchall():
        x = stats(c, sub[0])
        subs.append({"id": sub[0], "nazwa": x["kampania"]["nazwa"], "wariant": x["kampania"]["wariant"], "temat": x["kampania"]["temat"],
                     "wyslanych": x["wyslanych"], "odpowiedzi_proc": x["odpowiedzi_proc"],
                     "spotkania": x["lejek"][2]["n"] if len(x["lejek"]) > 2 else 0, "ostatnia": x["kampania"]["ostatnia"]})
    return {"kampania": k, "wyslanych": sent, "lejek": funnel, "etykiety": labels, "cel_etap": goal_stage, "cel_nazwa": R.ETAP[goal_stage],
            "cel": k["cel_liczba"], "osiagniete": done, "proc_celu": min(100, round(100 * done / k["cel_liczba"])) if k["cel_liczba"] else None,
            "odpowiedzi_proc": funnel[1]["proc"] if len(funnel) > 1 else 0, "do_klientow": clients, "po_wypisaniu": blocked, "podkampanie": subs}


def draft(c, email, ask):
    o = c.execute("SELECT o.*, k.nazwa kn, k.typ, k.cel_etap FROM osoby o LEFT JOIN kampanie k ON k.id=o.kampania WHERE o.email=?", (email,)).fetchone()
    r = c.execute("SELECT * FROM odpowiedzi WHERE email=? AND auto=0 ORDER BY kiedy DESC LIMIT 1", (email,)).fetchone()
    if not (o and r):
        return None
    typ = o["typ"] or "rekrutacja"
    cel = {"rekrutacja": "umówić rozmowę o współpracy w inPartners", "klienci": "umówić spotkanie / analizę",
           "szkolenia": "umówić szkolenie / prezentację dla firmy"}.get(typ, "umówić rozmowę")
    raw = ask(DRAFT.format(typ=R.TYPY.get(typ, R.TYPY["rekrutacja"])[0], temat=o["kn"] or "", etykieta=R.ETYKIETY.get(o["etykieta"], ""),
                           cel=cel, kto=o["nazwa"] or email, text=(r["tresc"] or "")[:3000])) or {}
    subj = str(raw.get("temat") or "")[:150] or ("Re: " + (r["temat"] or ""))
    return {"temat": subj, "tresc": str(raw.get("tresc") or "")[:3000], "do": email}
