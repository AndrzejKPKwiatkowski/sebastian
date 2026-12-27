"""Panel „Nowa praca” (2.48.0) — trasy /praca/… w panelu Agi (ten sam login, prywatna sieć Tailscale).
Nie ma ich w panelach klientów. Wszystko liczy się lokalnie (nowa_praca.py)."""
import contextlib, json, random, threading
from pathlib import Path

from . import nowa_praca as NP
from . import porzadki as PZ


def register(app, ctx):
    from flask import abort, jsonify, redirect, render_template, request, send_file, url_for
    from markupsafe import Markup

    def titles():
        with contextlib.closing(NP.db(ctx)) as c:
            return {r["slug"]: r["tytul"] for r in c.execute("SELECT slug, tytul FROM artykuly")}

    def stats():
        with contextlib.closing(NP.db(ctx)) as c:
            one = lambda q: c.execute(q).fetchone()[0]  # noqa: E731
            return {"pliki": one("SELECT COUNT(*) FROM pliki"), "hasla": one("SELECT COUNT(*) FROM artykuly WHERE gotowy=1"),
                    "pojecia": one("SELECT COUNT(*) FROM pojecia"), "fiszki_dzis": len(NP.cards_due(ctx, 500)),
                    "przeczytane": one("SELECT COUNT(*) FROM postep WHERE przeczytane<>''"),
                    "w_toku": one("SELECT COUNT(*) FROM pliki WHERE status NOT IN ('gotowe','blad')"),
                    "watpliwe": one("SELECT COUNT(*) FROM watpliwosci WHERE status='otwarta'"),
                    "wyciete": one("SELECT COUNT(*) FROM segmenty WHERE zbedne=1"),
                    "do_odswiezenia": one("SELECT COUNT(*) FROM pliki WHERE odswiez<>''")}

    app.jinja_env.globals["np_status"] = NP.status_text
    app.jinja_env.globals["np_czas"] = NP.mmss

    def page(tpl, **kw):
        return render_template(tpl, tab_np=kw.pop("tab_np", ""), np_stats=stats(), **kw)

    # ---------------------------------------------------------------- start
    @app.route("/praca")
    def praca_start():
        with contextlib.closing(NP.db(ctx)) as c:
            files = c.execute("SELECT * FROM pliki ORDER BY kolejnosc DESC").fetchall()
        nxt = next((a for a in NP.course(ctx) if not a["przeczytane"]), None)
        try:
            NP.guard_model(NP.model_name(ctx))
            model_ok = ""
        except NP.Poufne as e:
            model_ok = str(e)
        return page("praca_start.html", files=files, nxt=nxt, model_ok=model_ok, tab_np="start",
                    praca_stanowisko=NP.STANOWISKO_KROTKO, praca_firma=NP.BANK)

    @app.route("/praca/stan")
    def praca_stan():
        with contextlib.closing(NP.db(ctx)) as c:
            return jsonify([{"id": r["id"], "status": r["status"], "tekst": NP.status_text(r), "postep": r["postep"],
                             "zajawka": bool(r["zajawka"])} for r in c.execute("SELECT * FROM pliki")])

    @app.route("/praca/wgraj", methods=["POST"])
    def praca_wgraj():
        out, errors = [], []
        for f in request.files.getlist("plik"):
            if not f or not f.filename:
                continue
            try:
                out.append(NP.add_file(ctx, f.filename, f.save))
            except ValueError as e:
                errors.append(str(e))
        if request.headers.get("X-Requested-With") == "fetch":
            return jsonify({"ok": bool(out), "id": out, "bledy": errors})
        return redirect(url_for("praca_start"))

    @app.route("/praca/plik/<int:fid>")
    def praca_plik(fid):
        with contextlib.closing(NP.db(ctx)) as c:
            f = c.execute("SELECT * FROM pliki WHERE id=?", (fid,)).fetchone()
            if not f:
                abort(404)
            segs = c.execute("SELECT * FROM segmenty WHERE plik=? ORDER BY nr", (fid,)).fetchall()
            arts = c.execute("SELECT DISTINCT a.slug, a.tytul, MIN(n.od) od FROM notatki n JOIN artykuly a ON a.slug=n.artykul "
                             "WHERE n.plik=? GROUP BY a.slug ORDER BY od", (fid,)).fetchall()
        play = NP.folder(ctx) / "pliki" / f"{fid:04d}_odsluch.m4a"
        names = json.loads(f["mowcy"] or "{}")
        with contextlib.closing(NP.db(ctx)) as c:
            doubts = {r["nr"]: dict(r) for r in c.execute("SELECT * FROM watpliwosci WHERE plik=? AND status='otwarta'", (fid,))}
        return page("praca_plik.html", f=f, segs=segs, arts=arts, audio=play.exists(), names=names, t=request.args.get("t", ""), doubts=doubts,
                    pdf=str(f["sciezka"]).lower().endswith(".pdf"))

    @app.route("/praca/plik/<int:fid>/oryginal")
    def praca_oryginal(fid):
        with contextlib.closing(NP.db(ctx)) as c:
            f = c.execute("SELECT * FROM pliki WHERE id=?", (fid,)).fetchone()
        if not f or not Path(f["sciezka"]).exists():
            abort(404)
        return send_file(f["sciezka"], as_attachment=bool(request.args.get("pobierz")), download_name=f["nazwa"], conditional=True)

    # ---------------------------------------------------------------- książki i gotowe materiały (2.48.2)
    @app.route("/praca/ksiazki")
    def praca_ksiazki():
        with contextlib.closing(NP.db(ctx)) as c:
            docs = c.execute("SELECT p.*, (SELECT COUNT(*) FROM rozdzialy r WHERE r.plik=p.id) n_rozdz FROM pliki p "
                             "WHERE rodzaj<>'nagranie' ORDER BY kolejnosc DESC").fetchall()
        return page("praca_ksiazki.html", docs=docs, tab_np="ksiazki")

    @app.route("/praca/ksiazka/<int:fid>")
    def praca_ksiazka(fid):
        with contextlib.closing(NP.db(ctx)) as c:
            f = c.execute("SELECT * FROM pliki WHERE id=?", (fid,)).fetchone()
            if not f:
                abort(404)
            chaps = c.execute("SELECT * FROM rozdzialy WHERE plik=? ORDER BY nr", (fid,)).fetchall()
            notes = c.execute("SELECT n.artykul, n.od, a.tytul FROM notatki n JOIN artykuly a ON a.slug=n.artykul WHERE n.plik=? "
                              "AND a.gotowy=1 ORDER BY n.od", (fid,)).fetchall()
        per = []
        for ch in chaps:
            seen, arts = set(), []
            for n in notes:
                if ch["od"] <= n["od"] <= ch["do_"] and n["artykul"] not in seen:
                    seen.add(n["artykul"])
                    arts.append(n)
            per.append((ch, json.loads(ch["dane"] or "{}"), arts))
        book = NP.course(ctx, fid)
        done = sum(1 for a in book if a["przeczytane"])
        return page("praca_ksiazka.html", f=f, per=per, n_art=len(book), done=done, tab_np="ksiazki",
                    pdf=str(f["sciezka"]).lower().endswith(".pdf"))

    @app.route("/praca/plik/<int:fid>/odsluch")
    def praca_odsluch(fid):
        play = NP.folder(ctx) / "pliki" / f"{fid:04d}_odsluch.m4a"
        if not play.exists():
            abort(404)
        return send_file(play, mimetype="audio/mp4", conditional=True)

    @app.route("/praca/plik/<int:fid>/popraw", methods=["POST"])
    def praca_popraw(fid):
        nr, text = int(request.form.get("nr", -1)), " ".join(request.form.get("tekst", "").split())
        with NP.LOCK, contextlib.closing(NP.db(ctx)) as c:
            s = c.execute("SELECT * FROM segmenty WHERE plik=? AND nr=?", (fid, nr)).fetchone()
            if not s or not text:
                abort(400)
            c.execute("UPDATE segmenty SET tekst=?, poprawiony=1, surowy=CASE WHEN surowy='' THEN ? ELSE surowy END WHERE plik=? AND nr=?",
                      (text, s["tekst"], fid, nr))
            c.execute("DELETE FROM fts_seg WHERE plik=? AND od=?", (fid, s["od"]))
            c.execute("INSERT INTO fts_seg(plik, od, tekst) VALUES(?,?,?)", (fid, s["od"], text))
            c.commit()
        return jsonify({"ok": True})

    @app.route("/praca/plik/<int:fid>/mowca", methods=["POST"])
    def praca_mowca(fid):
        old, new = request.form.get("stary", ""), " ".join(request.form.get("nowy", "").split())[:40]
        with NP.LOCK, contextlib.closing(NP.db(ctx)) as c:
            f = c.execute("SELECT mowcy FROM pliki WHERE id=?", (fid,)).fetchone()
            names = json.loads(f["mowcy"] or "{}")
            if old in names and new:
                names[old] = new
                c.execute("UPDATE pliki SET mowcy=? WHERE id=?", (json.dumps(names, ensure_ascii=False), fid))
                c.commit()
        return redirect(url_for("praca_plik", fid=fid))

    @app.route("/praca/plik/<int:fid>/opracuj", methods=["POST"])
    def praca_opracuj(fid):
        NP.resegment_after_edit(ctx, fid)
        return redirect(url_for("praca_plik", fid=fid))

    @app.route("/praca/plik/<int:fid>/ponow", methods=["POST"])
    def praca_ponow(fid):
        with NP.LOCK, contextlib.closing(NP.db(ctx)) as c:
            c.execute("UPDATE pliki SET status='czeka', postep=0, info='' WHERE id=?", (fid,))
            c.commit()
        return redirect(url_for("praca_start"))

    # ---------------------------------------------------------------- wiki
    @app.route("/praca/wiki")
    def praca_wiki():
        q = request.args.get("q", "").strip()
        arts, segs = NP.search(ctx, q) if q else ([], [])
        with contextlib.closing(NP.db(ctx)) as c:
            alla = c.execute("SELECT slug, tytul, streszczenie FROM artykuly WHERE gotowy=1 ORDER BY tytul COLLATE NOCASE").fetchall()
        return page("praca_wiki.html", q=q, arts=arts, segs=segs, alla=alla, tab_np="wiki", Markup=Markup)

    @app.route("/praca/wiki/<slug>")
    def praca_haslo(slug):
        with contextlib.closing(NP.db(ctx)) as c:
            a = c.execute("SELECT * FROM artykuly WHERE slug=?", (slug,)).fetchone()
            if not a:
                abort(404)
            src = c.execute("SELECT n.plik, MIN(n.od) od, p.nazwa, p.rodzaj FROM notatki n JOIN pliki p ON p.id=n.plik WHERE n.artykul=? "
                            "GROUP BY n.plik, CASE p.rodzaj WHEN 'nagranie' THEN CAST(n.od/60 AS INT) ELSE n.od END "
                            "ORDER BY p.kolejnosc, od", (slug,)).fetchall()
            linked = c.execute("SELECT slug, tytul FROM fts_art WHERE tresc MATCH ? AND slug<>? LIMIT 8",
                               ('"' + a["tytul"].replace('"', "") + '"', slug)).fetchall()
            n_quiz = c.execute("SELECT COUNT(*) FROM pytania WHERE artykul=? AND rodzaj='quiz'", (slug,)).fetchone()[0]
            scenes = c.execute("SELECT id, dane FROM pytania WHERE artykul=? AND rodzaj='scenka'", (slug,)).fetchall()
            prog = c.execute("SELECT * FROM postep WHERE artykul=?", (slug,)).fetchone()
            chat = c.execute("SELECT * FROM czat WHERE watek=? ORDER BY id", (f"wiki:{slug}",)).fetchall()
        ks = request.args.get("ks", type=int)
        course = NP.course(ctx, ks)
        idx = next((i for i, x in enumerate(course) if x["slug"] == slug), None)
        nxt = course[idx + 1] if idx is not None and idx + 1 < len(course) else None
        prv = course[idx - 1] if idx else None
        return page("praca_haslo.html", a=a, body=Markup(NP.md_html(PZ.live_markers(ctx, a["tresc"]), titles())), src=src, linked=linked, n_quiz=n_quiz,
                    scenes=[(s["id"], json.loads(s["dane"])) for s in scenes], prog=prog, chat=chat, nxt=nxt, prv=prv,
                    kurs=request.args.get("kurs") == "1", ks=ks, pos=(idx + 1 if idx is not None else 0), n_course=len(course),
                    loads=json.loads, tab_np="wiki")

    @app.route("/praca/wiki/<slug>/przeczytane", methods=["POST"])
    def praca_przeczytane(slug):
        NP.mark_read(ctx, slug)
        ks = request.form.get("ks", type=int)
        if request.form.get("dalej") == "quiz":
            return redirect(url_for("praca_quiz", slug=slug, kurs=request.form.get("kurs", ""), ks=ks or None))
        return redirect(url_for("praca_kurs", plik=ks or None))

    @app.route("/praca/wiki/<slug>/odswiez", methods=["POST"])
    def praca_odswiez(slug):
        threading.Thread(target=NP.write_article, args=(ctx, slug), daemon=True).start()
        return redirect(url_for("praca_haslo", slug=slug))

    @app.route("/praca/kurs")
    def praca_kurs():
        ks = request.args.get("plik", type=int)
        course = NP.course(ctx, ks)
        nxt = next((a for a in course if not a["przeczytane"]), None)
        if nxt:
            return redirect(url_for("praca_haslo", slug=nxt["slug"], kurs=1, ks=ks or None))
        return page("praca_kurs.html", course=course, ks=ks, tab_np="kurs")

    @app.route("/praca/spis")
    def praca_spis():
        return page("praca_kurs.html", course=NP.course(ctx), tab_np="kurs")

    @app.route("/praca/slowniczek")
    def praca_slowniczek():
        with contextlib.closing(NP.db(ctx)) as c:
            terms = c.execute("SELECT p.*, a.tytul FROM pojecia p LEFT JOIN artykuly a ON a.slug=p.artykul ORDER BY termin COLLATE NOCASE").fetchall()
        return page("praca_slowniczek.html", terms=terms, tab_np="slowniczek")

    # ---------------------------------------------------------------- nauka: quiz, scenki, fiszki
    @app.route("/praca/quiz/<slug>", methods=["GET", "POST"])
    def praca_quiz(slug):
        with contextlib.closing(NP.db(ctx)) as c:
            a = c.execute("SELECT * FROM artykuly WHERE slug=?", (slug,)).fetchone()
            qs = [(r["id"], json.loads(r["dane"])) for r in c.execute("SELECT * FROM pytania WHERE artykul=? AND rodzaj='quiz' ORDER BY id", (slug,))]
            scenes = c.execute("SELECT id FROM pytania WHERE artykul=? AND rodzaj='scenka' ORDER BY id LIMIT 1", (slug,)).fetchone()
        if not a:
            abort(404)
        result = None
        if request.method == "POST":
            good = 0
            result = {}
            for qid, q in qs:
                pick = request.form.get(f"q{qid}")
                ok = pick is not None and str(pick) == str(q.get("dobra"))
                good += ok
                result[qid] = {"wybrana": pick, "ok": ok}
            NP.quiz_result(ctx, slug, good, len(qs))
            result["_wynik"] = (good, len(qs))
        return page("praca_quiz.html", a=a, qs=qs, result=result, scene=scenes["id"] if scenes else None,
                    kurs=request.values.get("kurs") == "1", ks=request.values.get("ks", type=int), tab_np="kurs")

    @app.route("/praca/scenka/<int:sid>", methods=["GET", "POST"])
    def praca_scenka(sid):
        with contextlib.closing(NP.db(ctx)) as c:
            q = c.execute("SELECT * FROM pytania WHERE id=? AND rodzaj='scenka'", (sid,)).fetchone()
            if not q:
                abort(404)
        ev, err = None, ""
        try:
            if request.method == "POST":
                act = request.form.get("akcja")
                if act == "od_nowa":
                    NP.scene_reset(ctx, sid)
                    return redirect(url_for("praca_scenka", sid=sid))
                if act == "ocen":
                    ev = NP.scene_eval(ctx, sid)
                elif request.form.get("tekst", "").strip():
                    NP.scene_reply(ctx, sid, request.form["tekst"].strip())
            else:
                NP.scene_reply(ctx, sid)
        except (NP.Poufne, RuntimeError) as e:
            err = str(e)
        with contextlib.closing(NP.db(ctx)) as c:
            a = c.execute("SELECT slug, tytul FROM artykuly WHERE slug=?", (q["artykul"],)).fetchone()
            hist = c.execute("SELECT * FROM czat WHERE watek=? ORDER BY id", (f"scenka:{sid}",)).fetchall()
            others = c.execute("SELECT id FROM pytania WHERE rodzaj='scenka' AND id<>? ORDER BY RANDOM() LIMIT 1", (sid,)).fetchone()
        return page("praca_scenka.html", d=json.loads(q["dane"]), sid=sid, a=a, hist=hist, ev=ev, err=err,
                    inna=others["id"] if others else None, tab_np="scenki")

    @app.route("/praca/scenki")
    def praca_scenki():
        with contextlib.closing(NP.db(ctx)) as c:
            rows = c.execute("SELECT p.id, p.dane, a.tytul, a.slug FROM pytania p JOIN artykuly a ON a.slug=p.artykul WHERE p.rodzaj='scenka' "
                             "ORDER BY a.kolejnosc, p.id").fetchall()
        return page("praca_scenki.html", rows=[(r["id"], json.loads(r["dane"]), r["tytul"], r["slug"]) for r in rows], tab_np="scenki")

    @app.route("/praca/losowa-scenka")
    def praca_losowa():
        with contextlib.closing(NP.db(ctx)) as c:
            ids = [r["id"] for r in c.execute("SELECT id FROM pytania WHERE rodzaj='scenka'")]
        if not ids:
            return redirect(url_for("praca_scenki"))
        sid = random.choice(ids)
        NP.scene_reset(ctx, sid)
        return redirect(url_for("praca_scenka", sid=sid))

    @app.route("/praca/fiszki", methods=["GET", "POST"])
    def praca_fiszki():
        if request.method == "POST":
            NP.card_answer(ctx, int(request.form["id"]), request.form.get("wiem") == "1")
            return redirect(url_for("praca_fiszki"))
        due = NP.cards_due(ctx, 1)
        card = due[0] if due else None
        with contextlib.closing(NP.db(ctx)) as c:
            total = c.execute("SELECT COUNT(*) FROM fiszki").fetchone()[0]
            a = c.execute("SELECT slug, tytul FROM artykuly WHERE slug=?", (card["artykul"],)).fetchone() if card else None
        if card and not card.get("wyjasnienie"):
            NP.prefetch_explanation(ctx, card["id"])
        expl = Markup(NP.md_html(card["wyjasnienie"], titles())) if card and card.get("wyjasnienie") else ""
        return page("praca_fiszki.html", card=card, total=total, a=a, left=NP.cards_left(ctx), expl=expl,
                    gap=int(ctx.settings().get("praca_fiszki_odstep", 5) or 5), tab_np="fiszki")

    @app.route("/praca/fiszki/<int:cid>/wyjasnienie", methods=["POST"])
    def praca_fiszka_wyjasnienie(cid):
        try:
            text = NP.card_explain(ctx, cid, force=request.form.get("od_nowa") == "1")
        except KeyError:
            abort(404)
        except Exception as e:
            return jsonify({"ok": False, "blad": str(e)[:200]}), 500
        return jsonify({"ok": True, "html": str(NP.md_html(text, titles()))})

    # ---------------------------------------------------------------- czat (obok hasła i ogólny)
    @app.route("/praca/czat", methods=["GET", "POST"])
    def praca_czat():
        if request.method == "GET":
            with contextlib.closing(NP.db(ctx)) as c:
                chat = c.execute("SELECT * FROM czat WHERE watek='ogolny' ORDER BY id DESC LIMIT 40").fetchall()[::-1]
            return page("praca_czat.html", chat=chat, loads=json.loads, tab_np="czat")
        qtext = request.form.get("pytanie", "").strip()[:2000]
        slug = request.form.get("slug") or None
        if not qtext:
            return jsonify({"ok": False, "blad": "Wpisz pytanie."})
        try:
            text, srcs = NP.answer(ctx, qtext, slug=slug, thread=f"wiki:{slug}" if slug else "ogolny")
        except (NP.Poufne, RuntimeError) as e:
            return jsonify({"ok": False, "blad": str(e)})
        return jsonify({"ok": True, "html": NP.md_html(text, titles()), "zrodla": srcs})

    # ---------------------------------------------------------------- 2.50: miejsca do sprawdzenia i wycięte gadanie
    @app.route("/praca/watpliwosci")
    def praca_watpliwosci():
        with contextlib.closing(NP.db(ctx)) as c:
            rows = c.execute("SELECT w.*, p.nazwa, p.rodzaj, s.tekst FROM watpliwosci w JOIN pliki p ON p.id=w.plik "
                             "LEFT JOIN segmenty s ON s.plik=w.plik AND s.nr=w.nr WHERE w.status='otwarta' ORDER BY p.kolejnosc, w.od").fetchall()
            done = c.execute("SELECT w.*, p.nazwa, p.rodzaj FROM watpliwosci w JOIN pliki p ON p.id=w.plik WHERE w.status<>'otwarta' "
                             "ORDER BY w.kiedy DESC LIMIT 30").fetchall()
            terms = c.execute("SELECT termin FROM slownik ORDER BY termin COLLATE NOCASE").fetchall()
        return page("praca_watpliwosci.html", rows=rows, done=done, terms=terms, tab_np="sprawdz")

    @app.route("/praca/watpliwosc/<int:wid>", methods=["GET", "POST"])
    def praca_watpliwosc(wid):
        w = PZ.get(ctx, wid)
        if not w:
            abort(404)
        msg = ""
        if request.method == "POST":
            action = request.form.get("akcja", "popraw")
            try:
                new = PZ.resolve(ctx, wid, request.form.get("tekst", ""), action)
                nxt = PZ.next_open(ctx, wid)
                note = {"popraw": f"Poprawione: „{new}”. Wiedzę z tego pliku przebuduję za chwilę (po kilku poprawkach naraz).",
                        "dobrze": "Zostawiam tak, jak jest.", "pomin": "Pominięte — znacznik znika z wiki i podręcznika."}[action]
                if nxt and request.form.get("dalej"):
                    return redirect(url_for("praca_watpliwosc", wid=nxt, info=note))
                return redirect(url_for("praca_watpliwosci", info=note))
            except ValueError as e:
                msg = str(e)
        play = NP.folder(ctx) / "pliki" / f"{w['plik']:04d}_odsluch.m4a"
        return page("praca_watpliwosc.html", w=w, audio=play.exists(), msg=msg, info=request.args.get("info", ""),
                    pdf=str(w["sciezka"]).lower().endswith(".pdf"), n_open=PZ.count_open(ctx), tab_np="sprawdz")

    @app.route("/praca/dyktuj", methods=["POST"])
    def praca_dyktuj():
        f = request.files.get("nagranie")
        if not f:
            abort(400)
        try:
            return jsonify({"ok": True, "tekst": PZ.dictate(ctx, f.save)})
        except Exception as e:
            ctx.log.exception("Nowa praca: dyktowanie")
            return jsonify({"ok": False, "blad": f"{type(e).__name__}: {str(e)[:200]}"}), 500

    @app.route("/praca/poprawki/zastosuj", methods=["POST"])
    def praca_poprawki_zastosuj():
        PZ.apply_due(ctx, force=True)
        return redirect(request.referrer or url_for("praca_watpliwosci"))

    @app.route("/praca/wyciete")
    def praca_wyciete():
        fid = request.args.get("plik", type=int)
        return page("praca_wyciete.html", ranges=PZ.cut_ranges(ctx, fid), fid=fid, tab_np="sprawdz")

    @app.route("/praca/wyciete/przywroc", methods=["POST"])
    def praca_przywroc():
        PZ.restore(ctx, int(request.form["plik"]), int(request.form["od"]), int(request.form["do"]))
        if request.headers.get("X-Requested-With") == "fetch":
            return jsonify({"ok": True})
        return redirect(request.referrer or url_for("praca_wyciete"))

    @app.route("/praca/plik/<int:fid>/wytnij", methods=["POST"])
    def praca_wytnij(fid):
        a = int(request.form["od"])
        PZ.cut(ctx, fid, a, int(request.form.get("do", a)), "wycięte ręcznie przez Agę")
        return jsonify({"ok": True})

    # ---------------------------------------------------------------- wspólny podręcznik (2.49): jedna książka, PDF + EPUB
    from . import ksiega as KS

    @app.route("/praca/ksiega")
    def praca_ksiega():
        with contextlib.closing(KS.db(ctx)) as c:
            chs = c.execute("SELECT nr, czesc, tytul, cel FROM ksiega ORDER BY nr").fetchall()
        parts = []
        for ch in chs:
            if not parts or parts[-1][0] != ch["czesc"]:
                parts.append((ch["czesc"], []))
            parts[-1][1].append(ch)
        return page("praca_ksiega.html", st=KS.status(ctx), parts=parts, dirty=KS.meta_get(ctx, "ksiega_nieaktualna") == "1",
                    pdf=KS.pdf_path(ctx).exists(), epub=KS.epub_path(ctx).exists(), wstep=bool(KS.meta_get(ctx, "ksiega_wstep")),
                    tab_np="ksiega")

    @app.route("/praca/ksiega/zloz", methods=["POST"])
    def praca_ksiega_zloz():
        KS.mark_dirty(ctx, full=request.form.get("tryb") == "od_nowa")
        return redirect(url_for("praca_ksiega"))

    @app.route("/praca/ksiega/wstep")
    def praca_ksiega_wstep():
        return page("praca_ksiega_rozdzial.html", ch={"nr": 0, "tytul": "Wstęp", "czesc": "", "cel": "", "zrodla": []},
                    body=Markup(KS.blocks_html(KS.meta_get(ctx, "ksiega_wstep"))), prv=None, nxt=1, tab_np="ksiega")

    @app.route("/praca/ksiega/<int:nr>")
    def praca_ksiega_rozdzial(nr):
        book = KS.load_book(ctx)
        chs = book["rozdzialy"]
        ch = next((x for x in chs if x["nr"] == nr), None)
        if not ch:
            abort(404)
        return page("praca_ksiega_rozdzial.html", ch=ch, body=Markup(KS.blocks_html(ch["tresc"])),
                    prv=(nr - 1 if nr > 1 else "wstep"), nxt=(nr + 1 if nr < len(chs) else None), tab_np="ksiega")

    @app.route("/praca/ksiega/pobierz/<fmt>")
    def praca_ksiega_pobierz(fmt):
        path, mime = {"pdf": (KS.pdf_path(ctx), "application/pdf"), "epub": (KS.epub_path(ctx), "application/epub+zip")}.get(fmt, (None, None))
        if not path or not path.exists():
            abort(404)
        return send_file(path, mimetype=mime, as_attachment=fmt == "epub" or bool(request.args.get("pobierz")),
                         download_name=path.name)

    # ---------------------------------------------------------------- podręcznik PDF
    @app.route("/praca/podrecznik.pdf")
    def praca_pdf():
        slugs, title, sub = ([request.args["haslo"]] if request.args.get("haslo") else None), "Mój podręcznik", ""
        ks = request.args.get("plik", type=int)
        if ks:
            with contextlib.closing(NP.db(ctx)) as c:
                f = c.execute("SELECT nazwa FROM pliki WHERE id=?", (ks,)).fetchone()
            slugs, title, sub = [a["slug"] for a in NP.course(ctx, ks)], "Podręcznik do materiału", (f["nazwa"] if f else "")
        tag = f"plik{ks}" if ks else (f"haslo_{slugs[0]}" if slugs else "podrecznik")
        dest = NP.folder(ctx) / "robocze" / f"{tag}.pdf"
        dest.parent.mkdir(exist_ok=True)
        NP.handbook_pdf(ctx, dest, slugs, title=title, subtitle=sub)
        name = "Podrecznik_nowa_praca.pdf" if not slugs else f"Podrecznik_{tag}.pdf"
        return send_file(dest, mimetype="application/pdf", as_attachment=bool(request.args.get("pobierz")), download_name=name)

    return app
