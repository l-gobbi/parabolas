"""Automated tests for content validation, web bundle generation, and Anki .apkg output."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

import build


class TestParabolasBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.parabolas = build.load_parabolas()
        build.validate_parabolas(cls.parabolas)

    def test_initial_track_count_and_forms(self) -> None:
        self.assertEqual(len(self.parabolas), 12)
        narrativas = sum(1 for p in self.parabolas if p["forma"] == "narrativa")
        figuras = sum(1 for p in self.parabolas if p["forma"] == "figura")
        self.assertEqual(narrativas, 10)
        self.assertEqual(figuras, 2)

    def test_all_seven_areas_covered(self) -> None:
        covered = {
            s["areaDaVida"]
            for p in self.parabolas
            for s in p["situacoesDeConversa"]
        }
        expected = {area["nome"] for area in build.AREAS_DA_VIDA}
        self.assertEqual(covered, expected)

    def test_adr_0002_ara_compliance(self) -> None:
        for p in self.parabolas:
            self.assertRegex(p["linkBiblia"], build.BIBLE_URL_RE)
            versos = p["ancora"]["versiculos"]
            self.assertGreaterEqual(len(versos), 1)
            self.assertLessEqual(len(versos), 2)
            total_len = 0
            for v in versos:
                self.assertIn("(ARA, SBB)", v["referencia"])
                total_len += len(v["texto"])
            self.assertLessEqual(total_len, 450, f"{p['id']} excedeu 450 chars")

    def test_generated_web_artifacts(self) -> None:
        json_path = build.DATA_DIR / "parabolas.json"
        js_path = build.DATA_DIR / "parabolas.js"
        self.assertTrue(json_path.exists(), "data/parabolas.json ausente")
        self.assertTrue(js_path.exists(), "data/parabolas.js ausente")

        data = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertEqual(len(data["parabolas"]), 12)
        total_sit = sum(len(p["situacoesDeConversa"]) for p in data["parabolas"])
        self.assertEqual(total_sit, 24)

        js_text = js_path.read_text(encoding="utf-8")
        self.assertTrue(js_text.startswith("window.PARABOLAS_DATA = "))
        self.assertTrue(js_text.rstrip().endswith(";"))

    def test_apkg_integrity_and_schema(self) -> None:
        apkg_path = build.DOWNLOADS_DIR / "parabolas.apkg"
        self.assertTrue(apkg_path.exists(), "downloads/parabolas.apkg ausente")

        with zipfile.ZipFile(apkg_path, "r") as zf:
            names = set(zf.namelist())
            self.assertEqual(names, {"collection.anki2", "media"})
            self.assertEqual(json.loads(zf.read("media").decode("utf-8")), {})

            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "collection.anki2"
                db_path.write_bytes(zf.read("collection.anki2"))
                conn = sqlite3.connect(db_path)
                try:
                    integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
                    self.assertEqual(integrity, "ok")

                    notes_count = conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
                    cards_count = conn.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
                    self.assertEqual(notes_count, 48)
                    self.assertEqual(cards_count, 48)

                    decks_json, models_json = conn.execute(
                        "SELECT decks, models FROM col WHERE id = 1"
                    ).fetchone()
                    decks = json.loads(decks_json)
                    deck_names = {d["name"] for d in decks.values()}
                    self.assertIn("Default", deck_names)
                    self.assertIn("Parábolas", deck_names)
                    self.assertIn("Parábolas::01 - Trilha Inicial", deck_names)

                    models = json.loads(models_json)
                    self.assertEqual(len(models), 3)
                    for m in models.values():
                        self.assertIn(".nightMode", m["css"])
                        self.assertGreaterEqual(len(m["tmpls"]), 1)
                        self.assertTrue(m["tmpls"][0]["qfmt"].strip())
                        self.assertTrue(m["tmpls"][0]["afmt"].strip())

                    rows = conn.execute("SELECT tags, flds, csum FROM notes").fetchall()
                    for tags, flds, csum in rows:
                        self.assertTrue(tags.startswith(" "), f"Tag sem espaço inicial: {tags!r}")
                        self.assertTrue(tags.endswith(" "), f"Tag sem espaço final: {tags!r}")
                        self.assertIn("trilha::trilha-01-essenciais", tags)
                        self.assertTrue(
                            any(t in tags for t in ("tipo::situacao", "tipo::ancora", "tipo::cena"))
                        )
                        self.assertTrue(
                            any(t in tags for t in ("forma::narrativa", "forma::figura"))
                        )
                        self.assertIn("area::", tags)
                        first_field = flds.split("\x1f")[0]
                        self.assertEqual(csum, build._checksum(first_field))
                finally:
                    conn.close()

    def test_deterministic_ids_across_rebuilds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            p1 = Path(tmp1) / "a.apkg"
            p2 = Path(tmp2) / "b.apkg"
            build.generate_apkg(self.parabolas, p1)
            build.generate_apkg(self.parabolas, p2)

            def extract_ids(apkg: Path) -> tuple[list[tuple[str, int]], list[int]]:
                with zipfile.ZipFile(apkg, "r") as zf:
                    with tempfile.TemporaryDirectory() as td:
                        dbp = Path(td) / "collection.anki2"
                        dbp.write_bytes(zf.read("collection.anki2"))
                        conn = sqlite3.connect(dbp)
                        try:
                            n = conn.execute("SELECT guid, id FROM notes ORDER BY id").fetchall()
                            c = [r[0] for r in conn.execute("SELECT id FROM cards ORDER BY id")]
                            return n, c
                        finally:
                            conn.close()

            self.assertEqual(extract_ids(p1), extract_ids(p2))


if __name__ == "__main__":
    unittest.main()
