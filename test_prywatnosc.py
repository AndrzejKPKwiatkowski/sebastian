"""2.57: Sebastian jest publiczny — w repozytorium nie może być danych osobowych właściciela, zespołu ani klientów.

Lista zakazanych słów jest zapisana jako skróty SHA-256 (z solą), więc sam test niczego nie ujawnia.
Prawdziwe dane trzymamy w data/prywatne.json (folder data/ jest poza repozytorium).
Nowe zakazane słowo: python -c "import hashlib;print(hashlib.sha256(('sebastian-prywatnosc-2.57'+'słowo').encode()).hexdigest()[:20])"
"""
import hashlib, re, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SALT = "sebastian-prywatnosc-2.57"
ZAKAZANE = {
    "56b49c3618aa5cbe7d1a",                                     # zakazane-slowo-testowe (do testu)
    "0a60a963c0166c257ccb",
    "0c4aa1475183091e3bae",
    "0dd3f0a5f9b653adb421",
    "1da0e370a220c530fe1c",
    "1e844e385ff3cdbe5134",
    "3102ef5dddcf42d05126",
    "3d0e3369a5666565c45e",
    "3ea0f66e24f177e843bc",
    "5b39ff488905f7ebdd2f",
    "5c3313b719c2a0bb93d2",
    "6235cdc48340bb7cff84",
    "68dda1b14b03943e6e05",
    "78fc7b35a4bc0a0ffdc4",
    "7ef68f776f1f6735882c",
    "83a96772460fc85f9573",
    "86b18b4662d5cc0aa557",
    "86db20ec2b5ffc15f760",
    "8830075e8ad3cd71b6d5",
    "88e84ca860e1d083e790",
    "8b3691385f1ef4560af1",
    "8c41bf825d7862138df0",
    "8c59c59f843391a0eb22",
    "9477688681dbc1910782",
    "9629d0162b32524cc78c",
    "9817d5644de9946a0b08",
    "9d8c2060f8f4c342a76c",
    "a4b4ffd726faf3720d6d",
    "c42400964bdbdfa86636",
    "cce915c9a82cb251c544",
    "ce91282137e1ef69c0e5",
    "cfdd2bd68bc6649a0b51",
    "ea06ca1c9dc3f72463d3",
    "ea0d9bf25cb67f265ae4",
    "f827d193b300a368507b",
    "fc85d05de1f05466ad75",
}
POMIJAJ = (".pdf", ".pptx", ".png", ".jpg", ".ttf", ".zip")


def h(t):
    return hashlib.sha256((SALT + t).encode()).hexdigest()[:20]


def tokens(text):
    text = re.sub(r"(?<=\d)[ \u00a0-](?=\d)", "", text.casefold())                # 600 123 456 → 600123456
    words = re.findall(r"[\w.@+-]+", text)
    words = [w.strip(".,-+") for w in words]
    for i, w in enumerate(words):
        yield w
        if i + 1 < len(words):
            yield w + " " + words[i + 1]


def _git(*args):
    try:
        out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
        return [ROOT / f for f in out if f]
    except Exception:
        return None


def _ok(p):
    return (p.is_file() and p.suffix.lower() not in POMIJAJ and p.name != "test_prywatnosc.py"
            and not any(x in p.parts for x in (".git", "data", ".venv", "__pycache__", "backups")))


def tracked():
    """Pliki w repozytorium (te idą na GitHuba). Bez gita — wszystko z folderu."""
    files = _git("ls-files", "--cached")
    return [p for p in (files if files is not None else ROOT.rglob("*")) if _ok(p)]


def local_only():
    """Pliki nieśledzone (nowe z aktualizacji przed commitem albo Twoje lokalne skrypty) — tylko ostrzeżenie."""
    return [p for p in (_git("ls-files", "--others", "--exclude-standard") or []) if _ok(p)]


def scan(files):
    found = []
    for p in files:
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if any(h(t) in ZAKAZANE for t in tokens(line)):
                found.append(f"{p.relative_to(ROOT)}:{n}")
    return found


class BezDanychOsobowych(unittest.TestCase):
    def test_repozytorium_bez_danych_osobowych(self):
        found = scan(tracked())
        self.assertEqual(found, [], "Dane osobowe w repozytorium — przenieś je do data/prywatne.json: " + ", ".join(found[:20]))
        local = sorted({f.split(":")[0] for f in scan(local_only())})
        if local:                                                     # lokalne pliki spoza repozytorium — nie blokują
            print(f"\n[prywatność] Pliki tylko na tym komputerze z danymi osobowymi (nie wysyłaj ich na GitHuba): {', '.join(local[:10])}")

    def test_wykrywa(self):
        self.assertTrue(any(h(t) in ZAKAZANE for t in tokens("tu jest zakazane-slowo-testowe.")))

    def test_prywatne_domyslne_neutralne(self):
        import prywatne
        for k, v in prywatne.DOMYSLNE.items():
            self.assertFalse(any(h(t) in ZAKAZANE for t in tokens(str(v))), k)
