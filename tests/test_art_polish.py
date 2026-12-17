"""Issue #198: card labels, name wraps, comedian portraits, logo weight, brand colours, theme covers, scrims."""
import json, os, sys, unittest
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

CARDS = json.loads((ROOT / 'generator' / 'art.json').read_text(encoding='utf-8'))['cards']
BY_SLUG = {c['slug']: c for c in CARDS}


class PlanRules(unittest.TestCase):
    def test_label_only_when_two_categories_share_a_name(self):
        self.assertTrue(BY_SLUG['dir-clint-eastwood']['disambiguate'])
        self.assertTrue(BY_SLUG['actor-clint-eastwood']['disambiguate'])
        self.assertNotIn('disambiguate', BY_SLUG['streaming-netflix'])      # no Network twin any more (#197)
        self.assertNotIn('disambiguate', BY_SLUG['theme-heist'])
        self.assertNotIn('disambiguate', BY_SLUG['comic-chris-rock'])
        same = art_plan.apply_rules([{'title': 'Netflix', 'eyebrow': 'Streaming'}, {'title': 'Netflix', 'eyebrow': 'Streaming'}])
        self.assertFalse(any('disambiguate' in c for c in same))     # New / Top of one brand: the badge tells them apart

    def test_one_field_colour_source_per_brand(self):
        for c in CARDS:
            if c['slug'].startswith('network-') and f"streaming-{c['slug'][8:]}" in BY_SLUG:
                self.assertEqual(c['icon_provider'], BY_SLUG[f"streaming-{c['slug'][8:]}"]['icon_provider'], c['slug'])
        self.assertTrue(BY_SLUG['streaming-netflix']['icon_provider'])

    def test_comedians_use_their_portrait(self):
        comics = [c for c in CARDS if c['slug'].startswith('comic-')]
        self.assertTrue(comics)
        self.assertEqual([c['slug'] for c in comics if c['bg']['kind'] != 'person' or not c.get('portrait')],
                         ['comic-ralph-barbosa'])     # no TMDB profile photo

    def test_theme_covers_are_distinct_and_at_most_one_is_marvel(self):
        covers = [c['bg'] for c in CARDS if c['slug'].startswith('theme-')]
        self.assertEqual(len({b['path'] for b in covers}), len(covers))
        marvel = ('WandaVision', 'Guardians of the Galaxy', 'Ant-Man', 'Avengers', 'Iron Man', 'Captain', 'Thor', 'Deadpool')
        self.assertLessEqual(sum(b['from'].startswith(marvel) for b in covers), 1)


@unittest.skipIf(art is None, 'Pillow not installed')
class Rendering(unittest.TestCase):
    def setUp(self):
        self.draw = ImageDraw.Draw(Image.new('RGBA', (1280, 720)))

    def lines(self, text, max_w=520, start=72):
        return art.fit_lines(self.draw, text, max_w, start, 'ExtraBold')[1]

    def test_names_wrap_balanced_and_keep_particles_with_the_name(self):
        self.assertEqual(self.lines('Robert De Niro', 400), ['Robert', 'De Niro'])
        self.assertEqual(self.lines('Daniel Day-Lewis', 400), ['Daniel', 'Day-Lewis'])
        self.assertEqual(self.lines('Heat'), ['Heat'])
        for card in CARDS:
            if card['shape'] == 'poster':
                got = self.lines(card['title'])
                self.assertFalse(len(got) == 2 and got[0].split()[-1].lower() in art.PARTICLES, got)

    def test_label_is_drawn_only_when_disambiguating(self):
        card = {'shape': 'poster', 'title': 'Clint Eastwood', 'eyebrow': 'Director'}
        names = lambda c: [n for n, _ in art.draw_text(self.draw, c, (600, 900), [], {})[1]]
        self.assertNotIn('label', names(card))
        self.assertIn('label', names({**card, 'disambiguate': True}))

    def test_duplicate_label_is_a_large_solid_badge(self):
        for shape, size, smallest in (('poster', (600, 900), 56), ('wide', (1280, 720), 64)):
            img = Image.new('RGBA', size, (255, 255, 255, 255))         # worst case behind the label
            card = {'shape': shape, 'title': 'Clint Eastwood', 'eyebrow': 'Director', 'disambiguate': True}
            fails = []
            boxes = dict(art.draw_text(ImageDraw.Draw(img), card, size, fails, {})[1])
            x0, y0, x1, y1 = boxes['label']
            self.assertGreaterEqual(art.LABEL_PX[shape], smallest)
            self.assertGreater(y1 - y0, art.LABEL_PX[shape])
            self.assertLessEqual(y1, boxes['title line 1'][1])          # clear of the title
            self.assertEqual(img.getpixel((int(x0) + 8, int(y0 + y1) // 2))[:3], art.ACCENT)
            art_logo.check_bounds(list(boxes.items()), size, fails, {})
            self.assertEqual(fails, [])
        self.assertGreaterEqual(art_logo.contrast(art.LABEL_INK, art.ACCENT), 7)

    def test_text_keeps_contrast_on_a_white_photo_and_dark_photos_get_the_lightest_scrim(self):
        card = {'shape': 'poster', 'title': 'Clint Eastwood', 'eyebrow': 'Director', 'disambiguate': True}
        _, ratio = art.shade_for_text(Image.new('RGBA', (600, 900), (255, 255, 255, 255)), card)
        self.assertGreaterEqual(ratio, art.MIN_TEXT_CONTRAST)
        grey = Image.new('RGBA', (600, 900), (90, 90, 90, 255))
        out, _ = art.shade_for_text(grey, card)
        self.assertEqual(list(out.getdata()), list(art.scrim(grey, 'poster', art.SCRIM_STEPS[0]).getdata()))
        self.assertLessEqual(art.gradient((600, 900), 'poster').getextrema()[1], int(0.80 * 255))

    def test_portrait_card_shows_the_whole_photo_top_to_bottom(self):
        photo = Image.new('RGBA', (600, 900), (10, 10, 200, 255))
        photo.paste((200, 0, 0, 255), (0, 0, 600, 40))                  # the top of the head
        out = art.portrait_canvas(photo, (1280, 720))
        self.assertGreater(out.getpixel((1270, 5))[0], 150)

    def test_wide_wordmark_weight_is_capped_near_an_icon_tile(self):
        s = art_logo.fit_scale(1000, 268, 768, 259, art_logo.LOGO_AREA['wide'])
        tile = round(720 * art_logo.ICON_SIDE) ** 2
        self.assertLess(1000 * 268 * s * s / tile, 1.3)

    def test_small_svg_logo_is_rasterized_from_the_svg(self):
        small = {'file_path': '/x.png', 'file_type': '.svg', 'width': 143}
        with mock.patch.object(art_logo, 'rasterize_svg', lambda p, w: ('svg', p, w)), \
                mock.patch.object(art, 'fetch_image', lambda p, s: ('png', p)):
            self.assertEqual(art_logo.logo_asset(small), ('svg', '/x.png', 1600))
            self.assertEqual(art_logo.logo_asset({**small, 'width': 2000}), ('png', '/x.png'))
            self.assertEqual(art_logo.logo_asset({**small, 'file_type': '.png'}), ('png', '/x.png'))


if __name__ == '__main__':
    unittest.main()
