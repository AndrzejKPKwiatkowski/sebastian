"""Kalkulacje — zakładka w panelu Andrzeja: formularz klienta, wyniki z portali, 3 propozycje, slajdy do pobrania."""
import contextlib, importlib, json, secrets
from pathlib import Path
from urllib.parse import quote

import jinja2
from flask import abort, redirect, request, send_file, session

from . import dobor as D
from . import rdzen as R

_ENV = jinja2.Environment(loader=jinja2.FileSystemLoader(str(Path(__file__).parent / "szablony")), autoescape=True)
_ENV.filters["zl"] = R.money
STATUS = {"czeka": "w kolejce", "liczy": "liczę w portalach", "gotowa": "gotowa", "czesciowo": "gotowa (bez części portali)", "blad": "błąd"}
POLA = ["doradca", "okno_przegladarki", "warta_url", "warta_api", "vienna_url", "simplea_url", "simplea_szablon", "leadenhall_url",
        "cel_zycie", "cel_pz", "cel_tu", "poziomy_zycie", "poziomy_pz", "poziomy_tu", "poziomy_lh", "lh_maks_proc", "simplea_zycie", "simplea_pz",
        "simplea_tu", "vienna_szpital", "vienna_tu_mnoznik", "vienna_nowotwor", "vienna_pz_wariant", "vienna_nz_kod", "vienna_nz_wariant", "lh_zawod_zycie", "rozszerzony_proc", "budzetowy_proc"]


def register(app, ctx, prefix="/kalkulacje", back=("/", "← Panel Sebastiana"), owner=None, admin=True):
    """owner — funkcja zwracająca (id, imię i nazwisko) zalogowanego asystenta (panel Gwarantów, 2.45.17): widzi i liczy tylko swoje
    kalkulacje, bez ustawień portali. Bez owner (panel Andrzeja) — wszystko, z dopiskiem, kto zlecił."""
    M = importlib.import_module(__name__.rsplit(".", 1)[0])
    who = (lambda: owner()[0]) if owner else (lambda: None)

    def csrf():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        return session["csrf"]

    def page(name, **kw):
        return _ENV.get_template(name).render(prefix=prefix, back=back, csrf=csrf(), R=R, D=D, STATUS=STATUS, admin=admin,
                                              info=request.args.get("info", ""), **kw)

    def go(path="", info=""):
        return redirect(f"{prefix}{path}" + ("?info=" + quote(info) if info else ""))

    def load(c, kid):
        row = c.execute("SELECT * FROM kalkulacje WHERE id=?", (kid,)).fetchone()
        if not row or (owner and (row["wlasciciel"] or "") != who()):    # asystent widzi tylko swoje
            abort(404)
        return dict(row)

    @app.route(prefix, endpoint="kalkulacje_lista")
    def index():
        src = {}
        with contextlib.closing(M.con(ctx)) as c:
            if owner:
                rows = [dict(r) for r in c.execute("SELECT id, klient, status, zmieniono, blad, propozycje, wlasciciel_nazwa FROM kalkulacje "
                                                   "WHERE wlasciciel=? ORDER BY id DESC LIMIT 60", (who(),))]
            else:
                rows = [dict(r) for r in c.execute("SELECT id, klient, status, zmieniono, blad, propozycje, wlasciciel_nazwa FROM kalkulacje "
                                                   "ORDER BY id DESC LIMIT 60")]
            if request.args.get("z"):
                with contextlib.suppress(Exception):
                    src = R.jload(load(c, int(request.args["z"]))["dane"], {})
        for r in rows:
            best = next((p for p in R.jload(r.pop("propozycje"), []) if p.get("najlepsza")), None)
            r["best"] = best
        st = M.settings(ctx)
        missing = [n for n, k in (("Warta — adres kalkulacji-szablonu", "warta_url"), ("Simplea — kalkulacja-szablon", "simplea_szablon")) if not st.get(k)]
        return page("lista.html", rows=rows, src=src, missing=missing, st=st, busy=any(r["status"] in ("czeka", "liczy") for r in rows))

    @app.route(prefix + "/nowa", methods=["POST"], endpoint="kalkulacje_nowa")
    def new():
        try:
            dane = M.parse_form(request.form)
        except ValueError as e:
            return go("", str(e))
        kid = M.new_job(ctx, dane, *(owner() if owner else ("", "")))
        return go(f"/{kid}", "Liczę — Sebastian otwiera portale po kolei. Strona odświeża się sama.")

    @app.route(prefix + "/<int:kid>", endpoint="kalkulacje_kalkulacja")
    def detail(kid):
        with contextlib.closing(M.con(ctx)) as c:
            row = load(c, kid)
        dane, wyniki = R.jload(row["dane"], {}), R.jload(row["wyniki"], {})
        props, files = R.jload(row["propozycje"], []), R.jload(row["pliki"], {})
        pdfs = sorted(Path(p).name for per in (files.get("pdfy") or {}).values() if isinstance(per, dict)
                      for f in per.values() if isinstance(f, dict) for p in f.values())
        crops = [Path(p).name for p in files.get("wycinki", [])]
        with contextlib.closing(M.con(ctx)) as c:
            przed = c.execute("SELECT COUNT(*) FROM kalkulacje WHERE status IN ('czeka','liczy') AND id<?", (kid,)).fetchone()[0]
        return page("kalkulacja.html", przed=przed, row=row, dane=dane, wyniki=wyniki, props=props, files=files, pdfs=pdfs, crops=crops,
                    busy=row["status"] in ("czeka", "liczy"))

    @app.route(prefix + "/<int:kid>/budzet", methods=["POST"], endpoint="kalkulacje_budzet")
    def budget(kid):
        fm = request.form
        with contextlib.closing(M.con(ctx)) as c:
            row = load(c, kid)
            dane = R.jload(row["dane"], {})
            dane.update({"budzet": R.kwota(fm.get("budzet")), "stale": R.pozycje(fm.get("stale"))})
            M._save(c, kid, dane=dane)
        if not R.jload(row["wyniki"], {}):
            return go(f"/{kid}", "Zapisane — propozycje powstaną po policzeniu w portalach.")
        try:
            M.recompute(ctx, kid)
        except Exception as e:
            return go(f"/{kid}", f"Nie przeliczyłem: {str(e)[:200]}")
        return go(f"/{kid}", "Propozycje i slajdy przeliczone na nowy budżet (bez ponownego liczenia w portalach).")

    @app.route(prefix + "/<int:kid>/ponow", methods=["POST"], endpoint="kalkulacje_ponow")
    def again(kid):
        with contextlib.closing(M.con(ctx)) as c:
            load(c, kid)
            M._save(c, kid, status="czeka", blad="")
        return go(f"/{kid}", "Liczę ponownie w portalach.")

    @app.route(prefix + "/<int:kid>/plik/<kind>/<path:name>", endpoint="kalkulacje_plik")
    def file(kid, kind, name):
        with contextlib.closing(M.con(ctx)) as c:
            row = load(c, kid)
        base = M.folder(ctx, kid, row["klient"]).resolve()
        sub = {"pdf": base / "pdf", "wycinek": base / "wycinki", "wynik": base}.get(kind)
        if not sub:
            abort(404)
        path = (sub / name).resolve()
        if base not in path.parents or not path.is_file():
            abort(404)
        inline = path.suffix.lower() in (".png", ".pdf")
        return send_file(path, as_attachment=not inline, download_name=path.name, max_age=0)

    if not admin:                                             # asystent nie zmienia ustawień portali
        return

    @app.route(prefix + "/ustawienia", methods=["GET", "POST"], endpoint="kalkulacje_ustawienia")
    def setup():
        if request.method == "POST":
            bad = []
            for k in POLA:
                v = request.form.get(k, "")
                if k in ("okno_przegladarki", "vienna_nowotwor"):
                    v = "tak" if v else "nie"
                if isinstance(ctx.manifest["ustawienia"].get(k), (int, float)) and not isinstance(ctx.manifest["ustawienia"].get(k), bool):
                    v = str(int(R.kwota(v))) if R.kwota(v) else str(ctx.manifest["ustawienia"][k])
                try:
                    ctx.set_setting(k, v.strip())
                except Exception as e:
                    bad.append(f"{k}: {e}")
            return go("/ustawienia", "Zapisane." + (" Uwaga: " + "; ".join(bad) if bad else ""))
        return page("ustawienia.html", st=M.settings(ctx), pola=POLA)
