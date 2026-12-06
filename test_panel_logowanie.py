"""2.45.9 — panel: „Zapamiętaj to urządzenie” (bez klucza przez 180 dni) i wylogowanie wszystkich przeglądarek."""
import os
import pathlib
import tempfile
import unittest

os.environ.setdefault("SEBASTIAN_TESTY", "1")
import sebastian as s  # noqa: E402

BASE = "http://127.0.0.1:8765"


class PanelLogowanie(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old = s.DATA
        s.DATA = pathlib.Path(self.temp.name)
        s.init()
        self.app = s.make_app()
        self.app.testing = True
        self.token = (s.DATA / "panel.token").read_text().strip()

    def tearDown(self):
        s.DATA = self.old
        self.temp.cleanup()

    def cookie(self, c):
        return next(x for x in c._cookies.values() if x.key == "session")

    def test_zapamietane_urzadzenie(self):
        c = self.app.test_client()
        c.post("/login", data={"token": self.token, "zapamietaj": "1"}, base_url=BASE)
        ck = self.cookie(c)
        self.assertIsNotNone(ck.expires)                                           # ciasteczko trwałe, nie do zamknięcia przeglądarki
        self.assertEqual(c.get("/", base_url=BASE).status_code, 200)

    def test_bez_zapamietania_ciasteczko_sesyjne(self):
        c = self.app.test_client()
        c.post("/login", data={"token": self.token}, base_url=BASE)
        self.assertIsNone(self.cookie(c).expires)

    def test_wyloguj_wszystkie(self):
        c = self.app.test_client()
        c.post("/login", data={"token": self.token, "zapamietaj": "1"}, base_url=BASE)
        self.assertEqual(c.get("/", base_url=BASE).status_code, 200)
        s.panel_wyloguj_wszystkie()
        r = c.get("/", base_url=BASE)
        self.assertEqual((r.status_code, r.headers["Location"].endswith("/login")), (302, True))

    def test_zly_klucz(self):
        c = self.app.test_client()
        r = c.post("/login", data={"token": "zly", "zapamietaj": "1"}, base_url=BASE)
        self.assertIn("Niepoprawny klucz", r.get_data(as_text=True))
        self.assertEqual(c.get("/", base_url=BASE).status_code, 302)


if __name__ == "__main__":
    unittest.main()
