"""Rebuild the explainer page and the README diagram images.

Usage: python3 docs/explainer/render.py
Writes docs/explainer/page.html (published as the explainer artifact) and docs/img/*-light.png,
*-dark.png. Needs Google Chrome for the headless screenshots.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.join(HERE, '..', 'img')
CHROME = os.environ.get('CHROME', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
NAMES = ['journey', 'presets', 'blind-test', 'fix-filter', 'learning']
# GitHub's own page backgrounds, so each image blends into the README in either theme.
BG = {'light': '#ffffff', 'dark': '#0d1117'}

page = os.path.join(HERE, 'page.html')
subprocess.run([sys.executable, os.path.join(HERE, 'build.py'), page], check=True)
s = open(page).read()
style = re.search(r'<style>.*?</style>', s, re.S).group(0)
links = ''.join(re.findall(r'<link[^>]+>', s))
svgs = re.findall(r'<svg.*?</svg>', s, re.S)
assert len(svgs) == len(NAMES), f'expected {len(NAMES)} diagrams, found {len(svgs)}'

with tempfile.TemporaryDirectory() as tmp:
    for theme in ('light', 'dark'):
        for name, svg in zip(NAMES, svgs):
            w, h = map(int, re.search(r'viewBox="0 0 (\d+) (\d+)"', svg).groups())
            html = (f'<!doctype html><html data-theme="{theme}"><head><meta charset="utf-8">{links}{style}'
                    f'<style>body{{margin:0;padding:0!important;background:{BG[theme]}!important}}'
                    f' svg{{width:{w}px;display:block}}</style></head><body>{svg}</body></html>')
            f = os.path.join(tmp, f'{name}-{theme}.html')
            open(f, 'w').write(html)
            subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars',
                            '--force-device-scale-factor=2', f'--window-size={w},{h}',
                            '--virtual-time-budget=4000',
                            f'--screenshot={os.path.join(IMG, f"{name}-{theme}.png")}', 'file://' + f],
                           check=True, capture_output=True, timeout=60)
print('wrote', page, 'and', len(NAMES) * 2, 'images in', os.path.normpath(IMG))
