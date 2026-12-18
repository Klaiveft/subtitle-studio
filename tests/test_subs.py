"""Run: python3 -m unittest discover -s tests"""
import json, os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUBS = os.path.join(ROOT, 'plugins', 'subtitle-studio', 'skills', 'subtitle-studio', 'scripts', 'subs.py')
EXAMPLE = os.path.join(ROOT, 'examples', 'episode_ocr.srt')
sys.path.insert(0, os.path.dirname(SUBS))
import subs  # noqa: E402


def run(*args):
    r = subprocess.run([sys.executable, '-I', SUBS, *args], capture_output=True, text=True)
    if r.returncode:
        raise AssertionError(r.stderr or r.stdout)
    return r.stdout


class Parsing(unittest.TestCase):
    def test_srt(self):
        cues = subs.load(EXAMPLE)
        self.assertEqual(len(cues), 14)
        self.assertEqual(cues[1]['lines'], ["That's impossible. Kaito", 'disappeared three years ago.'])
        self.assertEqual(cues[0]['start'], 1000)

    def test_vtt(self):
        with tempfile.NamedTemporaryFile('w', suffix='.vtt', delete=False) as f:
            f.write('WEBVTT\n\n00:01.000 --> 00:02.500\nHello\n')
        self.assertEqual(subs.load(f.name), [{'start': 1000, 'end': 2500, 'lines': ['Hello']}])

    def test_ass_skips_karaoke(self):
        ass = ('[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n'
               'Dialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,{\\i1}Hi\\Nthere\n'
               'Dialogue: 0,0:00:03.00,0:00:04.00,OP Karaoke,,0,0,0,,la la\n')
        with tempfile.NamedTemporaryFile('w', suffix='.ass', delete=False) as f:
            f.write(ass)
        cues = subs.load(f.name)
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0]['lines'], ['Hi', 'there'])


class Lyrics(unittest.TestCase):
    def test_romaji_detection(self):
        self.assertTrue(subs.looks_romaji('Hoshi no kakera wo atsumete'))
        self.assertFalse(subs.looks_romaji("I'll form an army"))
        self.assertFalse(subs.looks_romaji('Ashford Academy starting today.'))

    def test_extract_drops_song_block_only(self):
        with tempfile.TemporaryDirectory() as d:
            out = run('extract', EXAMPLE, '-o', f'{d}/w.json', '--drop-lyrics')
            self.assertIn('4 lyric cues dropped', out)
            kept = json.load(open(f'{d}/w.json'))['cues']
            self.assertEqual(len(kept), 10)
            self.assertFalse(any('kakera' in ' '.join(c['lines']) for c in kept))


class Clean(unittest.TestCase):
    def test_report_guesses_eaten_capital(self):
        out = run('clean', EXAMPLE, '--report')
        self.assertIn('! aito -> Kaito', out)

    def test_fix(self):
        with tempfile.TemporaryDirectory() as d:
            run('clean', EXAMPLE, '-o', f'{d}/c.srt', '--bang', 'aito=Kaito')
            text = open(f'{d}/c.srt', encoding='utf-8').read()
            self.assertIn('Kaito, wait!', text)
            self.assertIn('You always say that, Kaito.', text)
            self.assertIn('I... I just need some air.', text)
            self.assertIn('Ask R.K about it.', text)
            self.assertIn("you're impossible", text)
            self.assertNotIn('! aito', text)


class BuildAndMerge(unittest.TestCase):
    def test_build_bilingual_and_numbering_guard(self):
        with tempfile.TemporaryDirectory() as d:
            run('extract', EXAMPLE, '-o', f'{d}/w.json', '--drop-lyrics')
            n = len(json.load(open(f'{d}/w.json'))['cues'])
            with open(f'{d}/t.txt', 'w', encoding='utf-8') as f:
                for i in range(1, n + 1):
                    f.write(f'{i}\t译文{i}\\n第二行\n' if i == 1 else f'{i}\t译文{i}\n')
            run('build', f'{d}/w.json', f'{d}/t.txt', '-o', f'{d}/o.srt')
            cues = subs.load(f'{d}/o.srt')
            self.assertEqual(cues[0]['lines'][:2], ['译文1', '第二行'])
            self.assertEqual(cues[0]['lines'][2], 'Have you heard? Kaito is back.')
            self.assertIn('OK', run('check', f'{d}/o.srt', '--source', f'{d}/w.json', '--target-script', 'cjk'))
            with open(f'{d}/bad.txt', 'w', encoding='utf-8') as f:
                f.write('1\tseulement une ligne\n')
            with self.assertRaises(AssertionError):
                run('build', f'{d}/w.json', f'{d}/bad.txt', '-o', f'{d}/x.srt')

    def test_merge_with_offset(self):
        with tempfile.TemporaryDirectory() as d:
            a = [{'start': 1000, 'end': 3000, 'lines': ['Bonjour']}, {'start': 4000, 'end': 6000, 'lines': ['Au revoir']}]
            b = [{'start': 1300, 'end': 3200, 'lines': ['Hello']}, {'start': 4300, 'end': 6100, 'lines': ['Goodbye']}]
            subs.write_srt(a, f'{d}/a.srt'); subs.write_srt(b, f'{d}/b.srt')
            run('merge', f'{d}/a.srt', f'{d}/b.srt', '-o', f'{d}/m.srt', '--shift-b', '-300')
            m = subs.load(f'{d}/m.srt')
            self.assertEqual([c['lines'] for c in m], [['Bonjour', 'Hello'], ['Au revoir', 'Goodbye']])


if __name__ == '__main__':
    unittest.main()
