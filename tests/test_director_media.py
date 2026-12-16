"""Issue #178: director cards hold the TV series they directed (build.director), so spec.json must say movie AND series;
with media ['movie'] the corrections step (build.apply_corrections) silently skipped every series correction."""
import json
import sys
import unittest
from pathlib import Path

GEN = Path(__file__).resolve().parent.parent / 'generator'
sys.path.insert(0, str(GEN))
import build  # noqa: E402


class DirectorMedia(unittest.TestCase):
    def setUp(self):
        spec = json.loads((GEN / 'spec.json').read_text(encoding='utf-8'))
        self.cards = [c for c in spec['catalogs'] if c['kind'] == 'director']

    def test_every_director_card_holds_movies_and_series(self):
        self.assertTrue(self.cards)
        for c in self.cards:
            self.assertEqual(c['media'], ['movie', 'series'], c['slug'])

    def test_series_correction_reaches_a_director_card(self):
        card = next(c for c in self.cards if c['slug'] == 'dir-wes-craven')
        tid = 1399
        real = build.corrections_of, build.correction_details, build.correction_rule
        build.corrections_of = lambda c: [{'type': 'series', 'tmdb': tid, 'side': 'add', 'title': 'A Show'}]
        build.correction_details = lambda *a, **k: {'id': tid, 'name': 'A Show', 'first_air_date': '2000-01-01'}
        build.correction_rule = lambda *a: None
        try:
            metas, skipped = build.apply_corrections(card, [], None, {})
        finally:
            build.corrections_of, build.correction_details, build.correction_rule = real
        self.assertIn(('series', f'tmdb:{tid}'), [(m['type'], m['id']) for m in metas], skipped)


if __name__ == '__main__':
    unittest.main()
