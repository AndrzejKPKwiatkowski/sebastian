"""Silnik wzoru prezentacji (PPTX): znaczniki {klucz} w tekstach i tabelach, akapity-listy [[klucz]] (pogrubiony początek + reszta
w stylu akapitu-wzoru), kopiowanie i usuwanie slajdów, podmiana obrazów w ramkach „WZOR:…” z zachowaniem proporcji."""
import copy, re
from pathlib import Path

TOKEN = re.compile(r"\{([a-z0-9_]+)\}")
LIST = re.compile(r"^\[\[([a-z0-9_]+)\]\]$")
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
LAYOUT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout"
NOTES = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide"


def walk(shapes):
    for sh in shapes:
        yield sh
        if sh.shape_type == 6:
            yield from walk(sh.shapes)


def text_frames(slide):
    for sh in walk(slide.shapes):
        if sh.has_text_frame:
            yield sh.text_frame
        if getattr(sh, "has_table", False) and sh.has_table:
            for row in sh.table.rows:
                for cell in row.cells:
                    yield cell.text_frame


def tagged(slide, name):
    for sh in walk(slide.shapes):
        if sh.name == "WZOR:" + name:
            return sh
    return None


def find_slide(prs, needle=None, tag=None):
    for s in prs.slides:
        if tag and tagged(s, tag) is not None:
            return s
        if needle and any(needle in tf.text for tf in text_frames(s)):
            return s
    return None


def slide_index(prs, slide):
    return list(prs.slides).index(slide)


# ------------------------------------------------------------------ teksty

def fill_lists(slide, lists):
    """Akapit „[[klucz]]” → po akapicie na pozycję; pozycja = tekst albo (pogrubione, reszta)."""
    for tf in list(text_frames(slide)):
        for para in list(tf.paragraphs):
            m = LIST.match(para.text.strip())
            if not m:
                continue
            items = lists.get(m.group(1)) or []
            anchor = para._p
            for item in items:
                bold, rest = (item if isinstance(item, (list, tuple)) else ("", item))
                new = copy.deepcopy(para._p)
                anchor.addnext(new)
                anchor = new
                runs = new.findall("{http://schemas.openxmlformats.org/drawingml/2006/main}r")
                texts = [bold, rest] if len(runs) > 1 else [f"{bold}{rest}"]
                for r, t in zip(runs, texts):
                    r.find("{http://schemas.openxmlformats.org/drawingml/2006/main}t").text = t
                if len(runs) > 1 and not bold:
                    runs[0].getparent().remove(runs[0])
            para._p.getparent().remove(para._p)


def fill_tokens(slide, values):
    for tf in text_frames(slide):
        for para in tf.paragraphs:
            for r in para.runs:
                if "{" in r.text:
                    r.text = TOKEN.sub(lambda m: str(values.get(m.group(1), m.group(0))), r.text)


def leftover(slide):
    return sorted({m.group(0) for tf in text_frames(slide) for m in TOKEN.finditer(tf.text)} |
                  {p.text.strip() for tf in text_frames(slide) for p in tf.paragraphs if LIST.match(p.text.strip())})


def scrub(slide):
    """Znaczniki bez wartości znikają (żaden „{…}” nie trafi do klienta)."""
    fill_lists(slide, {})
    for tf in text_frames(slide):
        for para in tf.paragraphs:
            for r in para.runs:
                if "{" in r.text:
                    r.text = TOKEN.sub("", r.text)


def set_paragraphs(shape, items):
    """Cała treść kształtu = akapity w stylu pierwszego akapitu (pozycja: tekst albo (pogrubione, reszta))."""
    tf = shape.text_frame
    proto = tf.paragraphs[0]._p
    for para in tf.paragraphs[1:]:
        para._p.getparent().remove(para._p)
    a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    runs = proto.findall(a + "r")
    for r in runs[1:]:
        proto.remove(r)
    anchor = proto
    for item in items:
        bold, rest = (item if isinstance(item, (list, tuple)) else ("", item))
        new = copy.deepcopy(proto)
        anchor.addnext(new)
        anchor = new
        r0 = new.find(a + "r")
        if bold:
            r1 = copy.deepcopy(r0)
            r0.addnext(r1)
            r0.find(a + "t").text = bold
            rpr = r0.find(a + "rPr")
            if rpr is not None:
                rpr.set("b", "1")
            r1.find(a + "t").text = rest
            rpr1 = r1.find(a + "rPr")
            if rpr1 is not None:
                rpr1.set("b", "0")
        else:
            r0.find(a + "t").text = rest
    proto.getparent().remove(proto)


# ------------------------------------------------------------------ tabele

def table_rows(table, proto_idx, rows):
    """Wiersz-wzór (proto_idx) powielony dla każdego wiersza: lista wartości kolumn, styl komórek z wzoru."""
    tbl = table._tbl
    trs = list(tbl.tr_lst)
    proto = trs[proto_idx]
    anchor = proto
    a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    for values in rows:
        new = copy.deepcopy(proto)
        anchor.addnext(new)
        anchor = new
        for tc, v in zip(new.findall(a + "tc"), values):
            paras = tc.findall(f"{a}txBody/{a}p")
            for extra in paras[1:]:
                extra.getparent().remove(extra)
            p0 = paras[0]
            runs = p0.findall(a + "r")
            if runs:
                for extra in runs[1:]:
                    p0.remove(extra)
                runs[0].find(a + "t").text = str(v)
            else:
                from lxml import etree
                r = etree.SubElement(p0, a + "r")
                t = etree.SubElement(r, a + "t")
                t.text = str(v)
                end = p0.find(a + "endParaRPr")
                if end is not None:
                    p0.remove(end)
                    rpr = copy.deepcopy(end)
                    rpr.tag = a + "rPr"
                    r.insert(0, rpr)
                    p0.append(end)
    tbl.remove(proto)


def set_cell(cell, text):
    """Tekst komórki w stylu jej pierwszego fragmentu (reszta akapitów i fragmentów znika)."""
    paras = cell.text_frame.paragraphs
    for extra in paras[1:]:
        extra._p.getparent().remove(extra._p)
    p0 = paras[0]
    if p0.runs:
        for r in p0.runs[1:]:
            r._r.getparent().remove(r._r)
        p0.runs[0].text = text
    else:
        p0.text = text


def table_list(table, items, header_rows=1):
    """Tabela-lista (Zalety / Wady): nagłówek zostaje, wiersze = pozycje (styl pierwszego wiersza pod nagłówkiem)."""
    trs = list(table._tbl.tr_lst)
    for tr in trs[header_rows + 1:]:
        table._tbl.remove(tr)
    table_rows(table, header_rows, [[x] for x in items])


# ------------------------------------------------------------------ slajdy

def clone_slide(prs, src, after=None):
    """Kopia slajdu (kształty, obrazy, linki) wstawiona za `after` (domyślnie za źródłem)."""
    new = prs.slides.add_slide(src.slide_layout)
    for shp in list(new.shapes):
        shp._element.getparent().remove(shp._element)
    mapping = {}
    for rid, rel in src.part.rels.items():
        if rel.reltype in (LAYOUT, NOTES):
            if rel.reltype == LAYOUT:
                mapping[rid] = next(r for r, x in new.part.rels.items() if x.reltype == LAYOUT)
            continue
        if rel.is_external:
            mapping[rid] = new.part.relate_to(rel.target_ref, rel.reltype, is_external=True)
        else:
            mapping[rid] = new.part.relate_to(rel.target_part, rel.reltype)
    src_csld = src._element.cSld
    new_csld = new._element.cSld
    if src_csld.bg is not None:
        new_csld.insert(0, copy.deepcopy(src_csld.bg))
    for el in src.shapes._spTree.iterchildren():
        tag = el.tag.split("}")[-1]
        if tag in ("nvGrpSpPr", "grpSpPr"):
            continue
        new.shapes._spTree.append(copy.deepcopy(el))
    for el in new._element.iter():
        for k, v in list(el.attrib.items()):
            if k.startswith("{" + R_NS + "}") and v in mapping:
                el.set(k, mapping[v])
    move_slide(prs, new, slide_index(prs, after if after is not None else src) + 1)
    return new


def move_slide(prs, slide, index):
    ids = prs.slides._sldIdLst
    me = next(x for x in ids if prs.part.related_part(x.rId) is slide.part)
    ids.remove(me)
    ids.insert(index, me)


def delete_slide(prs, slide):
    ids = prs.slides._sldIdLst
    for x in list(ids):
        if prs.part.related_part(x.rId) is slide.part:
            prs.part.drop_rel(x.rId)
            ids.remove(x)
            return


def remove_shape(shape):
    el = shape._element
    el.getparent().remove(el)


# ------------------------------------------------------------------ obrazy

def place_image(slide, frame, png, border=None):
    """Obraz w miejscu ramki (proporcje zachowane, wyśrodkowany); ramka znika. Bez pliku — ramka znika."""
    x, y, w, h = frame.left, frame.top, frame.width, frame.height
    remove_shape(frame)
    if not png or not Path(png).is_file():
        return None
    return add_image(slide, png, x, y, w, h, border)


def add_image(slide, png, x, y, w, h, border=None):
    from PIL import Image
    with Image.open(png) as im:
        iw, ih = im.size
    sc = min(w / iw, h / ih)
    pw, ph = int(iw * sc), int(ih * sc)
    pic = slide.shapes.add_picture(str(png), int(x + (w - pw) / 2), int(y + (h - ph) / 2), pw, ph)
    if border:
        from pptx.dml.color import RGBColor
        from pptx.util import Pt
        pic.line.color.rgb = RGBColor.from_string(border)
        pic.line.width = Pt(0.75)
    return pic


def place_grid(slide, pngs, x0, y0, w, h, border=None, gap=None):
    """Obrazy w obszarze tak, żeby były jak największe: sprawdza układy 1–3 kolumn i wybiera ten z największą skalą."""
    from PIL import Image
    from pptx.util import Inches
    if not pngs:
        return
    gap = gap or Inches(0.08)
    sizes = []
    for p in pngs:
        with Image.open(p) as im:
            sizes.append(im.size)
    best = None
    for cols in range(1, min(3, len(pngs)) + 1):
        rows = (len(pngs) + cols - 1) // cols
        cw, ch = (w - gap * (cols - 1)) / cols, (h - gap * (rows - 1)) / rows
        scale = min(min(cw / iw, ch / ih) for iw, ih in sizes)
        if best is None or scale > best[0]:
            best = (scale, cols, rows, cw, ch)
    _, cols, rows, cw, ch = best
    for k, png in enumerate(pngs):
        add_image(slide, png, int(x0 + (k % cols) * (cw + gap)), int(y0 + (k // cols) * (ch + gap)), int(cw), int(ch), border)
