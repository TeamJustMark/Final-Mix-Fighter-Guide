"""prep_finalmix_data.py - one-off: copy Final Mix reference material into this repo (tools/data, brand/).

Sources (on the machine that holds the Final Mix project):
  BOOKLET   the Final Mix instruction booklet project (build.py text, assets/fighters icons, logo)
  MOVEDATA  the CPU bot's movedata.bin (in-game measured hit windows for the added fighters), parsed to JSON
Run:  python3 tools/prep_finalmix_data.py <booklet dir> <movedata.json>
"""
import json, re, shutil, sys, os
from PIL import Image
booklet, movedata = sys.argv[1:3]
here = os.path.dirname(os.path.abspath(__file__)); data = os.path.join(here, 'data'); root = os.path.dirname(here)
src = open(os.path.join(booklet, 'build.py'), encoding='utf8').read()
env = {'arrow': lambda d: {'down': '↓', 'downright': '↘', 'right': '→'}[d]}
for name in ('ROSTER', 'NEW'):
    m = re.search(r'^%s = \[\n.*?^\]\n' % name, src, re.S | re.M)
    exec(m.group(0), env)
json.dump({'roster': env['ROSTER'], 'new': env['NEW']}, open(os.path.join(data, 'booklet.json'), 'w'), indent=1, ensure_ascii=False)
Image.open(os.path.join(booklet, 'assets/smash-ball-sfc.png')).convert('RGBA').resize((256, 256), Image.LANCZOS).save(os.path.join(root, 'brand/smash-ball.png'), optimize=True)
md = json.load(open(movedata))
json.dump({k: v for k, v in md.items() if '@' in k}, open(os.path.join(data, 'slot_movedata.json'), 'w'))
print('ok', len(env['ROSTER']), len(env['NEW']))
