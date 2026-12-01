"""Kalendarz Murena (Nextcloud, CalDAV) — spotkania z ludźmi z kampanii (tylko odczyt).

Spotkanie pasuje do osoby, gdy w wydarzeniu jest jej adres (uczestnik, opis) albo pełne imię i nazwisko.
Hasło: Pęk kluczy „SebastianKalendarz/murena” (polecenie kalendarz-haslo), zapasowo hasło poczty Murena.
"""
import contextlib, datetime as dt, re, time
import xml.etree.ElementTree as ET
from urllib.parse import urljoin

from . import rdzen as R

NS = {"d": "DAV:", "c": "urn:ietf:params:xml:ns:caldav"}
DEFAULT_URL = "https://ecloud.global/remote.php/dav/"


def _xml(text):
    with contextlib.suppress(ET.ParseError):
        return ET.fromstring(text)
    return None


def _propfind(http, url, auth, body, depth="0"):
    r = http("PROPFIND", url, auth=auth, data=body.encode(), headers={"Depth": depth, "Content-Type": "application/xml; charset=utf-8"}, timeout=40)
    if r.status_code == 401:
        raise RuntimeError("Kalendarz odrzucił login/hasło (użyj hasła aplikacji Murena: kalendarz-haslo).")
    if r.status_code >= 400:
        raise RuntimeError(f"Kalendarz odpowiedział błędem {r.status_code}.")
    return r


def calendars(http, base, auth):
    """Adresy kalendarzy użytkownika: principal → calendar-home-set → kolekcje typu calendar."""
    r = _propfind(http, base, auth, '<d:propfind xmlns:d="DAV:"><d:prop><d:current-user-principal/></d:prop></d:propfind>')
    x = _xml(r.text)
    href = x.find(".//d:current-user-principal/d:href", NS) if x is not None else None
    principal = urljoin(base, href.text) if href is not None else base
    r = _propfind(http, principal, auth, '<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop><c:calendar-home-set/></d:prop></d:propfind>')
    x = _xml(r.text)
    home = x.find(".//c:calendar-home-set/d:href", NS) if x is not None else None
    home = urljoin(base, home.text) if home is not None else principal
    r = _propfind(http, home, auth, '<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/><d:displayname/></d:prop></d:propfind>', "1")
    x = _xml(r.text)
    out = []
    for resp in (x.findall("d:response", NS) if x is not None else []):
        if resp.find(".//d:resourcetype/c:calendar", NS) is not None:
            out.append(urljoin(base, resp.find("d:href", NS).text))
    return out


def events(http, url, auth, start, end):
    body = f"""<c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop><c:calendar-data/></d:prop>
<c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT"><c:time-range start="{start:%Y%m%dT%H%M%SZ}" end="{end:%Y%m%dT%H%M%SZ}"/>
</c:comp-filter></c:comp-filter></c:filter></c:calendar-query>"""
    r = http("REPORT", url, auth=auth, data=body.encode(), headers={"Depth": "1", "Content-Type": "application/xml; charset=utf-8"}, timeout=60)
    if r.status_code >= 400:
        return []
    x = _xml(r.text)
    from icalendar import Calendar
    out = []
    for node in (x.findall(".//c:calendar-data", NS) if x is not None else []):
        with contextlib.suppress(Exception):
            cal = Calendar.from_ical(node.text)
            for ev in cal.walk("VEVENT"):
                s = ev.get("dtstart").dt
                s = s if isinstance(s, dt.datetime) else dt.datetime.combine(s, dt.time(9, 0))
                ts = s.timestamp() if s.tzinfo else time.mktime(s.timetuple())
                att = ev.get("attendee") or []
                att = att if isinstance(att, list) else [att]
                out.append({"uid": str(ev.get("uid") or ""), "kiedy": ts, "tytul": str(ev.get("summary") or ""),
                            "tekst": " ".join(str(ev.get(k) or "") for k in ("summary", "description", "location")),
                            "adresy": [R.norm_email(str(a)) for a in att if R.norm_email(str(a))]})
    return out


def match(c, evs, now=None):
    """Wydarzenia → spotkania osób (adres albo pełne imię i nazwisko). → liczba nowych dopasowań."""
    people = [dict(r) for r in c.execute("SELECT o.email, o.nazwa, k.typ FROM osoby o LEFT JOIN kampanie k ON k.id=o.kampania")]
    by_mail = {p["email"]: p for p in people}
    names = []
    for p in people:
        n = R.plain(p["nazwa"]).strip()
        if len(n.split()) >= 2 and len(n) >= 7:
            names.append((re.compile(r"\b" + re.escape(n) + r"\b"), p))
    found = 0
    for ev in evs:
        text = R.plain(ev["tekst"])
        hits = {a for a in ev["adresy"] if a in by_mail} | {e for e in (R.norm_email(x) for x in R.EMAIL.findall(ev["tekst"])) if e in by_mail}
        hits |= {p["email"] for rx, p in names if rx.search(text)}
        for e in hits:
            if R.event(c, f"cal:{ev['uid']}:{int(ev['kiedy'])}", e, ev["kiedy"], "spotkanie", 0, ev["tytul"][:150], ev["tekst"][:300]):
                found += 1
            R.advance(c, e, "spotkanie", by_mail[e]["typ"] or "rekrutacja")
    return found


def sync(c, user, password, base=DEFAULT_URL, http=None, now=None):
    import requests
    http = http or requests.request
    now = now or time.time()
    auth = (user, password)
    start = dt.datetime.fromtimestamp(now - 120 * 86400, dt.timezone.utc)
    end = dt.datetime.fromtimestamp(now + 60 * 86400, dt.timezone.utc)
    evs = []
    for url in calendars(http, base, auth):
        evs += events(http, url, auth, start, end)
    n = match(c, evs, now)
    R.meta_set(c, "kalendarz_ostatnio", R.stamp())
    R.meta_set(c, "kalendarz_wydarzen", len(evs))
    c.commit()
    return len(evs), n
