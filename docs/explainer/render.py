"""Rebuild the README diagram images from build.py.

Usage: python3 docs/explainer/render.py
Writes docs/img/<name>-light.png and <name>-dark.png. Needs Google Chrome for the headless screenshots.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.join(HERE, '..', 'img')
CHROME = os.environ.get('CHROME', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
sys.path.insert(0, HERE)
from build import FIGS, STYLE  # noqa: E402

# GitHub's own page backgrounds, so each image blends into the README in either theme.
BG = {'light': '#ffffff', 'dark': '#0d1117'}
FONTS = ('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700'
         '&family=JetBrains+Mono:wght@500;600&display=swap">')

os.makedirs(IMG, exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    for name, fn in FIGS:
        svg = fn()
        size = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
        assert size, f'{name} has no viewBox'
        w, h = (int(float(v)) for v in size.groups())
        for theme in ('light', 'dark'):
            html = (f'<!doctype html><html data-theme="{theme}"><head><meta charset="utf-8">{FONTS}{STYLE}'
                    f'<style>body{{margin:0;background:{BG[theme]}}} svg{{width:{w}px;display:block}}</style>'
                    f'</head><body>{svg}</body></html>')
            page = os.path.join(tmp, f'{name}-{theme}.html')
            with open(page, 'w') as fh:
                fh.write(html)
            subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars',
                            '--force-device-scale-factor=2', f'--window-size={w},{h}',
                            '--virtual-time-budget=4000',
                            f'--screenshot={os.path.join(IMG, f"{name}-{theme}.png")}', 'file://' + page],
                           check=True, capture_output=True, timeout=60)
print('wrote', len(FIGS) * 2, 'images in', os.path.normpath(IMG))
