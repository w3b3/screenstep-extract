#!/usr/bin/env python3
"""Extract stable UI states and a chronological storyboard from a local video."""
import argparse
import json
import subprocess
import tempfile
import zipfile
from pathlib import Path

FF = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror']
W, H = 144, 256


def similar(a, b, limit):
    # Stop early on large changes. Count a pixel once even if all channels change.
    changed = 0
    for i in range(0, len(a), 3):
        if (abs(a[i]-b[i]) > 26 or abs(a[i+1]-b[i+1]) > 26
                or abs(a[i+2]-b[i+2]) > 26):
            changed += 1
            if changed >= limit:
                return False
    return True


def scan(base, args):
    vf = f'fps={args.fps},scale={W}:{H}:flags=area,format=rgb24'
    cmd = base + ['-vf', vf, '-f', 'rawvideo', 'pipe:1']
    states, visits = [], []
    anchor = None
    size = W * H * 3

    def record(index, pixels):
        for k in reversed(range(len(states))):
            if similar(states[k], pixels, args.pixels):
                break
        else:
            k = len(states)
            states.append(pixels)
        if not visits or visits[-1]['state'] != k+1:
            visits.append(dict(state=k+1, sample=index,
                               seconds=round(index/args.fps, 3),
                               image=f'screenshots/{k+1:04}.jpg'))

    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as process:
        n = 0
        while frame := process.stdout.read(size):
            if len(frame) != size:
                raise ValueError('Incomplete video sample')
            pixels = frame[int(H*args.ignore_top/100)*W*3:]
            # Compare dispersed rows first so shared headers rarely delay rejection.
            row = W*3
            pixels = b''.join(pixels[i:i+row] for offset in range(0, row*17, row)
                              for i in range(offset, len(pixels), row*17))
            if anchor is None or not similar(anchor, pixels, args.pixels):
                start, anchor = n, pixels
            if n == 0 or n-start+1 == args.stable:
                record(start, anchor)
            n += 1
            if n % (60*args.fps) == 0:
                print(f'Scanned {n//args.fps} seconds, {len(states)} screens', flush=True)
        if process.wait() or not n:
            raise ValueError('Could not decode video or no samples. Try a higher --fps.')
    record(n-1, pixels)
    return visits, n


def selector(indices):
    # Keep the expression tree shallow enough for long recordings.
    if len(indices) == 1:
        return f'eq(n,{indices[0]})'
    mid = len(indices)//2
    return f'if(lt(n,{indices[mid]}),{selector(indices[:mid])},{selector(indices[mid:])})'


def adjust_pq(shots):
    """Approximate SDR contrast for PQ screen captures with ~100 nit UI white."""
    corrected = shots.parent/'adjusted'
    corrected.mkdir()
    curve = "'255*pow(val/131,2)'"
    vf = f'format=rgb24,lutrgb=r={curve}:g={curve}:b={curve}'
    subprocess.run(FF + ['-i', str(shots/'%04d.jpg'), '-vf', vf,
                         '-q:v', '2', str(corrected/'%04d.jpg')], check=True)
    originals = list(shots.glob('*.jpg'))
    if not all((corrected/p.name).is_file() for p in originals):
        raise ValueError('Incomplete brightness correction')
    for p in originals:
        (corrected/p.name).replace(p)
    corrected.rmdir()


def export(base, args, folder):
    visits, count = scan(base, args)
    shots = folder/'screenshots'
    shots.mkdir()
    first = {}
    for v in visits:
        first.setdefault(v['state'], v['sample'])
    # A second pass avoids saving thousands of intermediate full-size files.
    expr = selector(list(first.values()))
    filters = folder/'select.txt'
    filters.write_text(f"fps={args.fps},select='{expr}',scale='min(1080,iw)':-2")
    subprocess.run(base + ['-/filter:v', str(filters), '-fps_mode', 'vfr',
                           '-q:v', '2', str(shots/'%04d.jpg')], check=True)
    filters.unlink()
    if any(not (folder/v['image']).is_file() for v in visits):
        raise ValueError('Missing screenshot')
    if args.pq_screen:
        adjust_pq(shots)
    data = dict(fps=args.fps, samples=count, unique=len(first), visits=visits)
    (folder/'timeline.json').write_text(json.dumps(data, indent=2))
    page = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Screenstep | Review</title><style>
body{font:16px system-ui;background:#f3f5f7;color:#162d36;margin:4vw}
main{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(270px,100%),1fr));gap:24px}
a{color:inherit;text-decoration:none;background:white;padding:12px;border-radius:12px}
img{width:100%;display:block;margin-top:12px}time{float:right;font-variant-numeric:tabular-nums}
</style>"""
    page += f'<h1>{len(visits)} visits · {len(first)} screenshots</h1><main>'
    seen = set()
    for i, v in enumerate(visits, 1):
        m, s = divmod(v['seconds'], 60)
        k = v['state']
        label = 'Return to' if k in seen else 'Screen'
        seen.add(k)
        page += (f'<a href="{v["image"]}"><time>{int(m):02}:{s:06.3f}</time>'
                 f'{i}. {label} {k}<img loading="lazy" alt="Screen {k}" '
                 f'src="{v["image"]}"></a>')
    (folder/'storyboard.html').write_text(page+'</main>', encoding='utf8')
    if args.zip:
        with zipfile.ZipFile(folder/'review.zip', 'x', zipfile.ZIP_DEFLATED) as z:
            for file in [folder/'timeline.json', folder/'storyboard.html', *shots.glob('*.jpg')]:
                z.write(file, file.relative_to(folder))
    print(f'{count} samples → {len(first)} screenshots, {len(visits)} visits')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('video', type=Path)
    p.add_argument('-o', '--output', type=Path)
    p.add_argument('--fps', type=int, default=4, help='samples per second (4)')
    p.add_argument('--stable', type=int, default=2, help='consecutive matching samples (2)')
    p.add_argument('--pixels', type=int, default=18, help='changed thumbnail pixels (18)')
    p.add_argument('--ignore-top', type=float, default=4, help='top percent ignored for comparison (4)')
    p.add_argument('--pq-screen', action='store_true', help='brighten dim PQ screen captures')
    p.add_argument('--zip', action='store_true', help='also package review.zip')
    a = p.parse_args()
    if not a.video.is_file() or not 1 <= a.fps <= 60 or a.stable < 1 or not 0 <= a.ignore_top <= 90 or not 1 <= a.pixels <= W*H:
        p.error('Expected a local file, fps 1–60, stable >=1, ignore-top 0–90 and pixels 1–36864')
    dest = a.output or a.video.with_name(a.video.stem+'-steps')
    if dest.exists():
        p.error(f'{dest} exists. Choose another -o directory.')
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            folder = Path(tmp)/'result'
            folder.mkdir()
            export(FF + ['-i', str(a.video.resolve()), '-map', '0:v:0'], a, folder)
            folder.rename(dest)
        print(dest/'storyboard.html')
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        p.exit(1, f'Extraction failed: {exc}\n')


if __name__ == '__main__':
    main()
