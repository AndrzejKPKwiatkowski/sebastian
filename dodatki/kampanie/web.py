"""Kampanie — zakładka w panelu Andrzeja: Odpowiedzi (nic nie umyka), Do zrobienia, Kampanie, Osoba, Nie wysyłać."""
import contextlib, csv, importlib, io, secrets, time
from pathlib import Path
from urllib.parse import quote

import jinja2
from flask import Response, abort, redirect, request, session

from . import rdzen as R
from . import silnik as S

_ENV = jinja2.Environment(loader=jinja2.FileSystemLoader(str(Path(__file__).parent / "szablony")), autoescape=True)
_ENV.filters["dzien"] = R.day
_ENV.filters["kiedy"] = lambda ts: R.stamp(ts) if ts else "—"
_ENV.filters["temu"] = R.ago
PAGE = 100


def register(app, ctx, prefix="/kampanie", back=("/", "← Panel Sebastiana")):
    M = importlib.import_module(__name__.rsplit(".", 1)[0])

    def csrf():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        return session["csrf"]

    def page(name, **kw):
        with contextlib.closing(M.con(ctx)) as c:
            _, counts = S.inbox(c, "wszystkie")
        waiting = sum(v for k, v in counts.items() if k not in ("autoodpowiedz", "zly_adres"))
        return _ENV.get_template(name).render(prefix=prefix, back=back, csrf=csrf(), R=R, info=request.args.get("info", ""),
                                              czeka=waiting, quote=quote, **kw)

    def go(path="", info=""):
        return redirect(f"{prefix}{path}" + (("&" if "?" in path else "?") + "info=" + quote(info) if info else ""))

    @app.route(prefix, endpoint="kampanie_pulpit")
    def home():
        with contextlib.closing(M.con(ctx)) as c:
            camps = [S.stats(c, k["id"]) for k in c.execute("SELECT id FROM kampanie WHERE status='aktywna' AND rodzic=0 ORDER BY ostatnia DESC")]
            parents = [dict(r) for r in c.execute("SELECT id, nazwa FROM kampanie WHERE status='aktywna' AND rodzic=0 ORDER BY nazwa")]
            props = [dict(k, n=c.execute("SELECT COUNT(DISTINCT email) FROM wyslane WHERE kampania=?", (k["id"],)).fetchone()[0])
                     for k in c.execute("SELECT * FROM kampanie WHERE status='propozycja' ORDER BY ostatnia DESC")]
            todo = S.todo(c)
            _, counts = S.inbox(c, "wszystkie")
            info = {k: R.meta_get(c, k) for k in ("poczta_ostatnio", "poczta_blad", "kalendarz_ostatnio", "kalendarz_blad", "poczta_wyslane_folder", "poczta_pominiete")}
        return page("pulpit.html", parents=parents, camps=camps, props=props, todo=todo[:8], todo_n=len(todo), counts=counts, stan=info,
                    active=[k["kampania"] for k in camps])

    @app.route(prefix + "/odpowiedzi", endpoint="kampanie_odpowiedzi")
    def replies():
        f = request.args.get("f", "")
        with contextlib.closing(M.con(ctx)) as c:
            rows, counts = S.inbox(c, f)
        return page("odpowiedzi.html", rows=rows, counts=counts, f=f)

    @app.route(prefix + "/odpowiedzi/decyzja", methods=["POST"], endpoint="kampanie_decyzja")
    def decide():
        ids = request.form.getlist("msgid")
        d = request.form.get("decyzja", "")
        with contextlib.closing(M.con(ctx)) as c:
            n = sum(1 for m in ids if S.decide(c, m, d, request.form.get("notatka", "")[:300]))
            c.commit()
        back_to = request.form.get("wroc", "")
        if back_to.startswith(prefix):
            return redirect(back_to)
        return go("/odpowiedzi" + (f"?f={quote(request.form.get('f', ''))}" if request.form.get("f") else ""),
                  f"Zapisane ({n}): {R.DECYZJE.get(d, d)}.")

    @app.route(prefix + "/do-zrobienia", endpoint="kampanie_todo")
    def todo():
        with contextlib.closing(M.con(ctx)) as c:
            items = S.todo(c)
        return page("todo.html", items=items)

    @app.route(prefix + "/kampania/<int:cid>", endpoint="kampanie_kampania")
    def campaign(cid):
        etap, etyk, q = request.args.get("etap", ""), request.args.get("etykieta", ""), request.args.get("q", "").strip()
        p = max(1, int(request.args.get("s", "1") or 1))
        with contextlib.closing(M.con(ctx)) as c:
            if not c.execute("SELECT 1 FROM kampanie WHERE id=?", (cid,)).fetchone():
                abort(404)
            st = S.stats(c, cid)
            ids = R.family(c, cid)
            where, args = [f"o.email IN (SELECT email FROM wyslane WHERE kampania IN ({','.join('?' * len(ids))}))"], list(ids)
            if etap:
                where.append("o.etap=?")
                args.append(etap)
            if etyk:
                where.append("o.etykieta=?")
                args.append(etyk)
            if q:
                where.append("(o.email LIKE ? OR o.nazwa LIKE ?)")
                args += [f"%{q}%", f"%{q}%"]
            total = c.execute(f"SELECT COUNT(*) FROM osoby o WHERE {' AND '.join(where)}", args).fetchone()[0]
            people = [dict(r) for r in c.execute(f"SELECT o.*, (SELECT 1 FROM nie_wysylac n WHERE n.email=o.email) blok, "
                                                 f"(SELECT 1 FROM klienci k WHERE k.email=o.email) klient FROM osoby o WHERE {' AND '.join(where)} "
                                                 f"ORDER BY MAX(o.ostatni_od, o.ostatni_do, o.ostatnie_spotkanie) DESC, o.email LIMIT ? OFFSET ?",
                                                 args + [PAGE, (p - 1) * PAGE])]
            others = [dict(r) for r in c.execute("SELECT id, nazwa FROM kampanie WHERE id<>? AND status<>'ukryta' ORDER BY ostatnia DESC", (cid,))]
            parents = [dict(r) for r in c.execute("SELECT id, nazwa FROM kampanie WHERE id<>? AND rodzic=0 AND status='aktywna' ORDER BY nazwa", (cid,))]
            parent = c.execute("SELECT id, nazwa FROM kampanie WHERE id=?", (st["kampania"]["rodzic"],)).fetchone() if st["kampania"]["rodzic"] else None
        return page("kampania.html", s=st, k=st["kampania"], people=people, total=total, p=p, pages=(total - 1) // PAGE + 1,
                    etap=etap, etykieta=etyk, q=q, others=others, parents=parents, parent=dict(parent) if parent else None)

    @app.route(prefix + "/kampania/<int:cid>/ustaw", methods=["POST"], endpoint="kampanie_ustaw")
    def campaign_set(cid):
        fm = request.form
        typ = fm.get("typ") if fm.get("typ") in R.TYPY else "rekrutacja"
        with contextlib.closing(M.con(ctx)) as c:
            c.execute("UPDATE kampanie SET nazwa=?, typ=?, cel_etap=?, cel_liczba=?, termin=?, status=? WHERE id=?",
                      (fm.get("nazwa", "").strip()[:100] or "Kampania", typ, fm.get("cel_etap") if fm.get("cel_etap") in R.stages(typ) else "",
                       int(fm.get("cel_liczba", "0").strip()) if fm.get("cel_liczba", "0").strip().isdigit() else 0,
                       fm.get("termin", "")[:20], fm.get("status") if fm.get("status") in ("aktywna", "ukryta", "propozycja") else "aktywna", cid))
            if "rodzic" in fm:                                                    # 2.40: podkampania kampanii głównej
                pid = int(fm.get("rodzic") or 0) if (fm.get("rodzic") or "0").isdigit() else 0
                if pid and pid != cid and c.execute("SELECT 1 FROM kampanie WHERE id=? AND rodzic=0", (pid,)).fetchone() \
                        and not c.execute("SELECT 1 FROM kampanie WHERE rodzic=?", (cid,)).fetchone():
                    ptyp = c.execute("SELECT typ FROM kampanie WHERE id=?", (pid,)).fetchone()[0]
                    c.execute("UPDATE kampanie SET rodzic=?, typ=?, status='aktywna' WHERE id=?", (pid, ptyp, cid))
                elif not pid:
                    c.execute("UPDATE kampanie SET rodzic=0 WHERE id=?", (cid,))
            c.execute("UPDATE kampanie SET typ=? WHERE rodzic=?", (typ, cid))
            from . import poczta as PO
            PO.group(c)                                                           # 2.40.2: nowo śledzona → ludzie od razu w kampanii
            c.commit()
        return go(f"/kampania/{cid}", "Zapisane.")

    @app.route(prefix + "/kampania/<int:cid>/scal", methods=["POST"], endpoint="kampanie_scal")
    def campaign_merge(cid):
        into = int(request.form.get("do", "0") or 0)
        with contextlib.closing(M.con(ctx)) as c:
            if into and into != cid and c.execute("SELECT 1 FROM kampanie WHERE id=?", (into,)).fetchone():
                c.execute("UPDATE wyslane SET kampania=? WHERE kampania=?", (into, cid))
                c.execute("UPDATE osoby SET kampania=? WHERE kampania=?", (into, cid))
                c.execute("UPDATE odpowiedzi SET kampania=? WHERE kampania=?", (into, cid))
                c.execute("UPDATE kampanie SET status='ukryta', nazwa=nazwa||' (scalona)' WHERE id=?", (cid,))
                k = c.execute("SELECT klucz FROM kampanie WHERE id=?", (cid,)).fetchone()[0]
                c.execute("UPDATE wyslane SET klucz=(SELECT klucz FROM kampanie WHERE id=?) WHERE klucz=?", (into, k))
                c.commit()
                return go(f"/kampania/{into}", "Kampanie połączone.")
        return go(f"/kampania/{cid}", "Wybierz kampanię docelową.")

    @app.route(prefix + "/kampania/<int:cid>/eksport.csv", endpoint="kampanie_eksport")
    def campaign_csv(cid):
        with contextlib.closing(M.con(ctx)) as c:
            ids = R.family(c, cid)
            rows = c.execute("SELECT o.email, o.nazwa, o.telefon, o.etap, o.etykieta, o.notatka, o.nastepny_krok, "
                             "(SELECT 1 FROM nie_wysylac n WHERE n.email=o.email) blok FROM osoby o "
                             f"WHERE o.email IN (SELECT email FROM wyslane WHERE kampania IN ({','.join('?' * len(ids))})) ORDER BY o.email", ids).fetchall()
        out = io.StringIO()
        w = csv.writer(out, delimiter=";")
        w.writerow(["email", "nazwa", "telefon", "etap", "odpowiedź", "notatka", "następny krok", "nie wysyłać"])
        for r in rows:
            w.writerow([r["email"], r["nazwa"], r["telefon"], R.ETAP.get(r["etap"], r["etap"]), R.ETYKIETY.get(r["etykieta"], ""), r["notatka"],
                        r["nastepny_krok"], "TAK" if r["blok"] else ""])
        return Response("﻿" + out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename=kampania_{cid}.csv"})

    @app.route(prefix + "/osoba", endpoint="kampanie_osoba")
    def person():
        email = R.norm_email(request.args.get("e", ""))
        with contextlib.closing(M.con(ctx)) as c:
            o = c.execute("SELECT o.*, k.nazwa kn, k.typ FROM osoby o LEFT JOIN kampanie k ON k.id=o.kampania WHERE o.email=?", (email,)).fetchone()
            if not o:
                abort(404)
            o = dict(o)
            events = [dict(r) for r in c.execute("SELECT * FROM zdarzenia WHERE email=? ORDER BY kiedy DESC LIMIT 300", (email,))]
            sent = [dict(r) for r in c.execute("SELECT w.*, k.nazwa kn FROM wyslane w LEFT JOIN kampanie k ON k.id=w.kampania "
                                               "WHERE w.email=? ORDER BY kiedy DESC", (email,))]
            open_replies = [dict(r) for r in c.execute("SELECT * FROM odpowiedzi WHERE email=? AND obsluzona=0 ORDER BY kiedy", (email,))]
            blocked = c.execute("SELECT powod, kiedy FROM nie_wysylac WHERE email=?", (email,)).fetchone()
            client = bool(c.execute("SELECT 1 FROM klienci WHERE email=?", (email,)).fetchone())
        draft = session.pop(f"szkic:{email}", None)
        return page("osoba.html", o=o, events=events, sent=sent, open_replies=open_replies, blocked=blocked, client=client,
                    etapy=R.stages(o["typ"] or "rekrutacja") + list(R.ZAMKNIETE), draft=draft)

    @app.route(prefix + "/osoba/zapisz", methods=["POST"], endpoint="kampanie_osoba_zapisz")
    def person_save():
        fm = request.form
        email = R.norm_email(fm.get("e", ""))
        with contextlib.closing(M.con(ctx)) as c:
            o = c.execute("SELECT o.*, k.typ FROM osoby o LEFT JOIN kampanie k ON k.id=o.kampania WHERE o.email=?", (email,)).fetchone()
            if not o:
                abort(404)
            etap = fm.get("etap", o["etap"])
            allowed = R.stages(o["typ"] or "rekrutacja") + list(R.ZAMKNIETE)
            if etap in allowed and etap != o["etap"]:
                c.execute("UPDATE osoby SET etap=?, etap_recznie=1 WHERE email=?", (etap, email))
                R.event(c, f"etap:{email}:{time.time():.0f}", email, time.time(), "etap", o["kampania"], "Etap: " + R.ETAP.get(etap, etap))
            c.execute("UPDATE osoby SET notatka=?, nastepny_krok=?, telefon=?, nazwa=?, zmieniono=? WHERE email=?",
                      (fm.get("notatka", "")[:2000], fm.get("nastepny_krok", "")[:300], R.phone(fm.get("telefon", "")) or fm.get("telefon", "")[:20],
                       fm.get("nazwa", "")[:80], R.stamp(), email))
            if fm.get("nie_wysylac") and not c.execute("SELECT 1 FROM nie_wysylac WHERE email=?", (email,)).fetchone():
                R.dont_send(c, email, "ręcznie")
            elif not fm.get("nie_wysylac"):
                c.execute("DELETE FROM nie_wysylac WHERE email=? AND powod='ręcznie'", (email,))
            c.commit()
        return go(f"/osoba?e={quote(email)}", "Zapisane.")

    @app.route(prefix + "/osoba/szkic", methods=["POST"], endpoint="kampanie_szkic")
    def person_draft():
        email = R.norm_email(request.form.get("e", ""))
        with contextlib.closing(M.con(ctx)) as c:
            d = S.draft(c, email, M.asker(ctx, 900))
        if not d:
            return go(f"/osoba?e={quote(email)}", "Nie ma odpowiedzi tej osoby, do której mógłbym napisać szkic.")
        session[f"szkic:{email}"] = d
        return go(f"/osoba?e={quote(email)}#szkic")

    @app.route(prefix + "/nie-wysylac", methods=["GET", "POST"], endpoint="kampanie_nie_wysylac")
    def blocklist():
        with contextlib.closing(M.con(ctx)) as c:
            if request.method == "POST":
                if request.files.get("klienci") and request.files["klienci"].filename:
                    n = M.import_clients(c, request.files["klienci"].read().decode("utf-8", "ignore"))
                    return go("/nie-wysylac", f"Klienci: {n} adresów.")
                added = 0
                for e in {R.norm_email(x) for x in R.EMAIL.findall(request.form.get("adresy", ""))} - {""}:
                    R.dont_send(c, e, "dopisane ręcznie")
                    added += 1
                c.commit()
                return go("/nie-wysylac", f"Dopisane: {added}.")
            rows = [dict(r) for r in c.execute("SELECT * FROM nie_wysylac ORDER BY kiedy DESC LIMIT 2000")]
            n_clients = c.execute("SELECT COUNT(*) FROM klienci").fetchone()[0]
        return page("nie_wysylac.html", rows=rows, n_clients=n_clients)

    @app.route(prefix + "/nie-wysylac.csv", endpoint="kampanie_nie_wysylac_csv")
    def blocklist_csv():
        with contextlib.closing(M.con(ctx)) as c:
            rows = c.execute("SELECT email FROM nie_wysylac UNION SELECT email FROM klienci ORDER BY 1").fetchall()
        return Response("\n".join(r[0] for r in rows) + "\n", mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=nie_wysylac_i_klienci.csv"})
