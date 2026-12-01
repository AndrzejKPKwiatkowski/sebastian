"""Porównania — zakładka w panelu Andrzeja (bez JavaScriptu, same formularze)."""
import contextlib, secrets
from pathlib import Path

import jinja2
from flask import abort, redirect, request, send_file, session

from . import ekstrakcja as E
from . import rdzen as R

_ENV = jinja2.Environment(loader=jinja2.FileSystemLoader(str(Path(__file__).parent / "szablony")), autoescape=True)
UPLOAD_ENDPOINTS = ("porownania_nowa", "porownania_wycena", "porownania_owu")


def register(app, ctx, prefix="/porownania", back=("/", "← Panel Sebastiana")):
    import importlib
    M = importlib.import_module(__name__.rsplit(".", 1)[0])

    def csrf():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        return session["csrf"]

    def page(name, **kw):
        return _ENV.get_template(name).render(prefix=prefix, back=back, csrf=csrf(), R=R, info=request.args.get("info", ""), **kw)

    def go(path="", info=""):
        return redirect(f"{prefix}{path}" + (f"?info={info}" if info else ""))

    def upload(field):
        f = request.files.get(field)
        return (f, f.filename) if f and f.filename else (None, "")

    @app.route(prefix, endpoint="porownania_lista")
    def index():
        with contextlib.closing(M.con(ctx)) as c:
            cases = [dict(r) for r in c.execute("SELECT id,nazwa,status,zmieniono,blad FROM sprawy ORDER BY id DESC LIMIT 100")]
            prods = c.execute("SELECT status, COUNT(*) n FROM produkty WHERE aktywny=1 GROUP BY status").fetchall()
        return page("lista.html", cases=cases, prods={r["status"]: r["n"] for r in prods})

    @app.route(prefix + "/nowa", methods=["POST"], endpoint="porownania_nowa")
    def new():
        f, name = upload("polisa")
        text = request.form.get("tekst", "")
        if not f and len(text.strip()) < 40:
            return go("", "Dodaj plik polisy albo wklej jej treść.")
        cid = M.new_case(ctx, request.form.get("nazwa", ""), f, name, text)
        return go(f"/{cid}", "Czytam polisę — to potrwa do minuty, strona sama się odświeży.")

    def load(c, cid):
        row = c.execute("SELECT * FROM sprawy WHERE id=?", (cid,)).fetchone()
        if not row:
            abort(404)
        return dict(row)

    @app.route(prefix + "/<int:cid>", endpoint="porownania_sprawa")
    def case(cid):
        with contextlib.closing(M.con(ctx)) as c:
            row = load(c, cid)
            data = R.jload(row["dane"], {})
            quotes = [dict(q, skladniki=R.jload(q["skladniki"], [])) for q in c.execute("SELECT * FROM wyceny WHERE sprawa=? ORDER BY id", (cid,))]
            prods = [dict(p, karta=R.jload(p["karta"], {})) for p in c.execute("SELECT * FROM produkty WHERE aktywny=1 AND status='gotowy' ORDER BY firma, produkt")]
        sheets = [(p["firma"], p["produkt"], E.calculator_sheet(data, p["karta"], p["firma"], p["produkt"])) for p in prods] if data.get("ryzyka") else []
        busy = row["status"] == "czeka" or any(q["status"] == "czeka" for q in quotes)
        return page("sprawa.html", row=row, data=data, quotes=quotes, sheets=sheets, res=R.jload(row["wynik"], {}), busy=busy)

    @app.route(prefix + "/<int:cid>/dane", methods=["POST"], endpoint="porownania_dane")
    def edit(cid):
        fm = request.form
        with contextlib.closing(M.con(ctx)) as c:
            data = R.jload(load(c, cid)["dane"], {})
            risks = {}
            for code in R.CODES:
                v = fm.get(f"r_{code}", "").strip()
                if R.KIND[code] == "flaga":
                    if fm.get(f"r_{code}"):
                        risks[code] = 1
                elif R.parse_pln(v) > 0:
                    risks[code] = R.parse_pln(v)
            data.update({"ryzyka": risks, "skladka": R.parse_pln(fm.get("skladka", "")), "towarzystwo": fm.get("towarzystwo", "").strip()[:80],
                         "produkt": fm.get("produkt", "").strip()[:120], "zawod": fm.get("zawod", "").strip()[:80],
                         "wiek": int(R.parse_pln(fm.get("wiek", ""))) or None})
            c.execute("UPDATE sprawy SET dane=?, nazwa=?, status=CASE WHEN status='czeka' THEN status ELSE 'do_sprawdzenia' END, zmieniono=? WHERE id=?",
                      (R.jdump(data), fm.get("nazwa", "").strip()[:80] or "Klient", R.stamp(), cid))
            c.commit()
        return go(f"/{cid}", "Zapisane.")

    @app.route(prefix + "/<int:cid>/wycena", methods=["POST"], endpoint="porownania_wycena")
    def quote(cid):
        f, name = upload("plik")
        fm = request.form
        rows = []
        for i in range(10):
            suma, skl = R.parse_pln(fm.get(f"suma{i}", "")), R.parse_pln(fm.get(f"skladka{i}", ""))
            if fm.get(f"ryz{i}") and (suma or skl):
                rows.append({"ryzyko": fm[f"ryz{i}"], "nazwa": R.LABEL.get(fm[f"ryz{i}"], ""), "suma": suma, "skladka": skl,
                             "podstawowa": bool(fm.get(f"podst{i}"))})
        if not f and not rows:
            return go(f"/{cid}", "Dodaj plik wyceny albo wpisz składniki.")
        M.add_quote(ctx, cid, f if not rows else None, name, fm.get("firma", ""), fm.get("produkt", ""), rows or None)
        if f and rows:                                                          # ręcznie wpisane + plik jako załącznik
            with contextlib.closing(M.con(ctx)) as c:
                qid = c.execute("SELECT MAX(id) FROM wyceny WHERE sprawa=?", (cid,)).fetchone()[0]
            p = M.save_upload(ctx, "wyceny", qid, name, f)
            with contextlib.closing(M.con(ctx)) as c:
                c.execute("UPDATE wyceny SET plik=? WHERE id=?", (str(p), qid))
                c.commit()
        return go(f"/{cid}", "Wycena dodana." + (" Odczytuję ją w tle." if f and not rows else ""))

    @app.route(prefix + "/<int:cid>/wycena/<int:qid>/usun", methods=["POST"], endpoint="porownania_wycena_usun")
    def quote_del(cid, qid):
        with contextlib.closing(M.con(ctx)) as c:
            c.execute("DELETE FROM wyceny WHERE id=? AND sprawa=?", (qid, cid))
            c.commit()
        return go(f"/{cid}", "Wycena usunięta.")

    @app.route(prefix + "/<int:cid>/policz", methods=["POST"], endpoint="porownania_policz")
    def compute(cid):
        res = M.compute(ctx, cid, request.form.get("max_firm") or None)
        return go(f"/{cid}#wyniki", res["werdykt"][:160])

    @app.route(prefix + "/<int:cid>/propozycja", methods=["POST"], endpoint="porownania_propozycja")
    def proposal(cid):
        try:
            M.proposal(ctx, cid, request.form.get("wariant"))
        except ValueError as e:
            return go(f"/{cid}", str(e))
        return go(f"/{cid}#propozycja", "Propozycja gotowa — PDF i ZIP do pobrania niżej.")

    @app.route(prefix + "/<int:cid>/plik/<which>", endpoint="porownania_plik")
    def file(cid, which):
        with contextlib.closing(M.con(ctx)) as c:
            row = load(c, cid)
        path = Path(row["pdf"] if which == "pdf" else row["zip"] if which == "zip" else "")
        if not path.is_file() or ctx.folder().resolve() not in path.resolve().parents:
            abort(404)
        return send_file(path, as_attachment=which == "zip", download_name=path.name, max_age=0)

    @app.route(prefix + "/<int:cid>/usun", methods=["POST"], endpoint="porownania_usun")
    def delete(cid):
        with contextlib.closing(M.con(ctx)) as c:
            c.execute("DELETE FROM wyceny WHERE sprawa=?", (cid,))
            c.execute("DELETE FROM sprawy WHERE id=?", (cid,))
            c.commit()
        for kind in ("sprawy", "propozycje"):
            import shutil
            shutil.rmtree(ctx.folder() / kind / str(cid), ignore_errors=True)
        return go("", "Sprawa usunięta.")

    running = {}

    @app.route(prefix + "/portale", endpoint="porownania_portale")
    def portals():
        from . import portale as PT
        with contextlib.closing(M.con(ctx)) as c:
            ps = PT.all_portals(c)
        for p in ps:
            p["haslo"] = PT.has_creds(p["id"])
            p["trwa"] = bool(running.get(p["id"]) and running[p["id"]].is_alive())
        return page("portale.html", ps=ps, busy=any(p["trwa"] for p in ps))

    @app.route(prefix + "/portale/<pid>/zaloguj", methods=["POST"], endpoint="porownania_portal_zaloguj")
    def portal_login(pid):
        import threading
        from . import portale as PT

        def job():
            with contextlib.closing(M.con(ctx)) as c:
                try:
                    PT.run_login(ctx, c, pid, log=lambda m: None)
                except Exception as e:
                    PT.remember_result(c, pid, "blad", str(e)[:300])
        if not (running.get(pid) and running[pid].is_alive()):
            running[pid] = threading.Thread(target=job, daemon=True, name=f"portal-{pid}")
            running[pid].start()
        return go("/portale", "Loguję się — wynik pojawi się tu za chwilę. Jeśli portal wyśle SMS, zapytam o kod na WhatsAppie.")

    @app.route(prefix + "/portale/<pid>/zrzut", endpoint="porownania_portal_zrzut")
    def portal_shot(pid):
        path = (ctx.folder() / "przegladarka" / f"{R.safe_name(pid)}_ostatnie.png")
        if not path.is_file():
            abort(404)
        return send_file(path, mimetype="image/png", max_age=0)

    @app.route(prefix + "/produkty", endpoint="porownania_produkty")
    def products():
        with contextlib.closing(M.con(ctx)) as c:
            prods = [dict(p, karta=R.jload(p["karta"], {})) for p in c.execute("SELECT * FROM produkty WHERE aktywny=1 ORDER BY firma, produkt")]
        return page("produkty.html", prods=prods, busy=any(p["status"] == "czeka" for p in prods))

    @app.route(prefix + "/produkty/dodaj", methods=["POST"], endpoint="porownania_owu")
    def product_add():
        f, name = upload("owu")
        if not f or not request.form.get("firma", "").strip():
            return go("/produkty", "Podaj firmę, produkt i plik OWU.")
        M.add_product(ctx, request.form["firma"], request.form.get("produkt", ""), f, name)
        return go("/produkty", "OWU dodane — kartę produktu zrobię w tle (kilka minut).")

    @app.route(prefix + "/produkty/<int:pid>/usun", methods=["POST"], endpoint="porownania_owu_usun")
    def product_del(pid):
        with contextlib.closing(M.con(ctx)) as c:
            c.execute("UPDATE produkty SET aktywny=0 WHERE id=?", (pid,))
            c.commit()
        return go("/produkty", "Produkt wyłączony z porównań.")
