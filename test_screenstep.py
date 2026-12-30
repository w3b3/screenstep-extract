import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


class Extraction(unittest.TestCase):
    def test_journey(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp)/'my test.mov'
            source = ("color=white:s=360x780:r=12:d=5,"
                      "drawbox=x=50:y=250:w=20:h=20:c=black:t=fill:enable='between(t,1,1.99)',"
                      "drawbox=x=0:y=0:w=300:h=15:c=black:t=fill:enable='gte(t,2)',"
                      "drawbox=x=0:y=90:w=300:h=500:c=red:t=fill:enable='between(t,3,3.24)',"
                      "drawbox=x=0:y=90:w=300:h=500:c=blue:t=fill:enable='gte(t,4.75)'")
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', source, str(video)], check=True)
            cmd = [sys.executable, 'screenstep.py', str(video), '--zip', '--pq-screen']
            subprocess.run(cmd, check=True)
            out = video.parent/'my test-steps'
            with zipfile.ZipFile(out/'review.zip') as z:
                self.assertIsNone(z.testzip())
                self.assertEqual(len(z.namelist()), 5)
                data = json.loads(z.read('timeline.json'))
                self.assertEqual([(v['state'], v['seconds']) for v in data['visits']],
                                 [(1, 0), (2, 1), (1, 2), (3, 4.75)])
                for v in data['visits']:
                    self.assertTrue(z.read(v['image']).startswith(b'\xff\xd8'))
                    self.assertIn(v['image'], z.read('storyboard.html').decode())
            self.assertIn('exists', subprocess.run(cmd, capture_output=True, text=True).stderr)

    def test_invalid_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp)/'broken.mov'
            bad.touch()
            r = subprocess.run([sys.executable, 'screenstep.py', str(bad)], capture_output=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertFalse((bad.parent/'broken-steps').exists())

    def test_long_selector(self):
        from screenstep import selector
        with tempfile.TemporaryDirectory() as tmp:
            filters = Path(tmp)/'filter.txt'
            filters.write_text(f"select='{selector(list(range(0, 2000, 2)))}'")
            result = subprocess.run(
                ['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=s=16x16:r=20:d=100',
                 '-/filter:v', str(filters), '-fps_mode', 'vfr', '-f', 'rawvideo',
                 '-pix_fmt', 'gray', 'pipe:1'], capture_output=True, check=True)
            self.assertEqual(len(result.stdout), 1000*16*16)
