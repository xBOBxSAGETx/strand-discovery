"""Every active accuracy kind must pick at least one card from the committed spec.json, so a folder or kind that is renamed
away can never leave a check silently measuring nothing (issue #167: 'top' picked 0 cards). No network.

    python -m unittest tests.test_accuracy_picks
"""
import json, os, sys, unittest
from pathlib import Path

os.environ.setdefault('TMDB_API_KEY', 'unused-in-tests')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'generator'))
import accuracy_awards as aw  # noqa: E402
import accuracy_frame as af  # noqa: E402
import accuracy_genres as ag  # noqa: E402
import accuracy_people as ap  # noqa: E402
import accuracy_rules as ar  # noqa: E402
import accuracy_works as works  # noqa: E402

SPEC = json.loads((ROOT / 'generator' / 'spec.json').read_text(encoding='utf-8'))


class EveryKindPicksCards(unittest.TestCase):
    def test_frame_genres_and_rules_kinds(self):
        for mod in (af, ag, ar):
            for kind in mod.KINDS:
                self.assertTrue(mod.pick_cards(SPEC, kind, 12, 'audit'), (mod.__name__, kind))

    def test_people_studio_series_and_award_cards(self):
        for kind in ap.PROP:
            self.assertTrue(ap.pick_people(SPEC, kind, 'audit'), kind)
        independent, listed = works.pick_studio_cards(SPEC)
        self.assertTrue(independent)
        self.assertTrue(listed)
        self.assertTrue(works.pick_series_cards(SPEC))
        self.assertLessEqual(set(aw.CARDS), {c['slug'] for c in SPEC['catalogs']})


if __name__ == '__main__':
    unittest.main()
