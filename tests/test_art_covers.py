"""Issue #188: poster titles stay inside the 4% safe area; cover art comes only from the served catalog."""
import contextlib, io, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'generator'))
os.environ.setdefault('TMDB_API_KEY', 'unused')
import art_plan  # noqa: E402

try:                                    # the renderer needs Pillow (requirements-dev.txt); PR CI does not install it
    import art, art_logo
    from PIL import Image, ImageDraw
except ImportError:
    art = None


@unittest.skipIf(art is None, 'Pillow not installed')
class PosterSafeArea(unittest.TestCase):
    def test_every_people_poster_title_is_inside_the_safe_area(self):
        cards = [c for c in json.loads((ROOT / 'generator' / 'art.json').read_text(encoding='utf-8'))['cards']
                 if c['shape'] == 'poster']
        self.assertEqual(len(cards), 350)
        self.assertIn('dir-christopher-mcquarrie', {c['slug'] for c in cards})
        size = art.SIZES['poster']
        draw = ImageDraw.Draw(Image.new('RGBA', size))
        bad = []
        for card in cards:
            fails = []
            _, boxes = art.draw_text(draw, card, size, fails, {})
            art_logo.check_bounds(boxes, size, fails, {})
            if fails:
                bad.append((card['slug'], fails))
        self.assertEqual(bad, [])


def meta(tid, name):
    return {'id': f'tmdb:{tid}', 'type': 'movie', 'name': name}


class CoverComesFromServedList(unittest.TestCase):
    SERVED = [meta(1, 'Served quiet'), meta(2, 'Served loved'), meta(3, 'Denied'), meta(4, 'Excluded')]
    VOTES = {1: 10, 2: 500, 3: 9000, 4: 8000, 99: 10000}

    def plan(self, pin=None):
        """art_plan.main() over one card; TMDB's unfiltered query would offer the unserved title 99."""
        entry = lambda t: {'type': 'movie', 'tmdb': t}
        card = {'slug': 'gems', 'kind': 'discover', 'sort': 'popular', 'media': ['movie'], 'folders': ['f'],
                'eyebrow': 'Gems', 'title': 'Gems', 'exclude': [entry(4)]}
        spec = {'defaults': {'deny': [entry(3)]}, 'folders': [{'key': 'f', 'shape': 'wide'}], 'catalogs': [card]}
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'spec.json').write_text(json.dumps(spec), encoding='utf-8')
            if pin:
                (Path(d) / 'art_pinned.json').write_text(json.dumps({'pinned': {'gems': pin}}), encoding='utf-8')
            keys = {('movie', t): {'votes': v} for t, v in self.VOTES.items()}
            info = lambda m: {'backdrop': f"/{m['id'][5:]}.jpg", 'genres': [], 'keywords': [],
                              'votes': self.VOTES[int(m['id'][5:])]}
            with mock.patch.object(art_plan, 'HERE', Path(d)), \
                    mock.patch.dict(os.environ, {'SD_SPEC': str(Path(d) / 'spec.json')}), \
                    mock.patch.object(art_plan.build, 'build_one', lambda c, dflt: (list(self.SERVED), '')), \
                    mock.patch.object(art_plan.build, 'discover', lambda *a: [meta(99, 'Not served')]), \
                    mock.patch.object(art_plan.build, 'save_cache', lambda: None), \
                    mock.patch.dict(art_plan.build._keys, keys), \
                    mock.patch.object(art_plan, 'details', info), \
                    contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as done:
                art_plan.main()
            self.assertEqual(done.exception.code, 0)
            return json.loads((Path(d) / 'art.json').read_text(encoding='utf-8'))['cards'][0]['bg']['from']

    def test_most_voted_served_title_wins(self):
        self.assertEqual(self.plan(), 'Served loved (tmdb:2)')

    def test_pin_of_an_unserved_title_is_dropped(self):
        self.assertEqual(self.plan({'kind': 'path', 'path': '/99.jpg', 'from': 'Not served (tmdb:99)'}),
                         'Served loved (tmdb:2)')

    def test_pin_of_a_served_title_stays(self):
        self.assertEqual(self.plan({'kind': 'path', 'path': '/1.jpg', 'from': 'Served quiet (tmdb:1)'}),
                         'Served quiet (tmdb:1)')


if __name__ == '__main__':
    unittest.main()
