"""extract_css_art.py - the character select screen art (chara_7, 454x300) for every fighter in the guide.

For each fighter: the modpack's chara_7_<name>_00 if a mod replaces it, else the game's own from data.arc.
Sora uses his second colour from the modpack (cropped from its full render: that mod ships no chara_7).
Usage: python tools/extract_css_art.py <data.arc> <mods folder> <booklet tools dir>   (needs texture2ddecoder, zstandard, Pillow)
"""
import glob, json, os, subprocess, sys, tempfile
from PIL import Image
arc, mods, btools = sys.argv[1:4]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'tools/data/portraits')
s = open(os.path.join(ROOT, 'rig-assets/manifest.js')).read()
man = json.JSONDecoder().raw_decode(s, s.index('=') + 1)[0]
NEW = {'paper-mario': 'papermario', 'dread-samus': 'dreadsamus', 'bandana-dee': 'bandana', 'masked-man': 'maskedman',
       'blood-falcon': 'blood', 'x': 'rockmanx', 'phoenix-wright': 'naruhodo', 'monster-hunter': 'hunter', 'nu-13': 'nu'}
tmp = tempfile.mkdtemp()
report = {}
for slug, m in sorted(man.items()):
    name = NEW.get(slug, m['internal'] if slug not in ('conker', 'tails', 'knuckles', 'shadow', 'bomberman', 'sans', 'cuphead') else slug)
    name = {'popo': 'ice_climber'}.get(name, name)
    col = '01' if name == 'trail' else '00'
    src = None
    hits = glob.glob(os.path.join(glob.escape(mods), '*', 'ui', 'replace*', 'chara', 'chara_7', 'chara_7_%s_%s.bntx' % (name, col)))
    if hits:
        src, origin = hits[0], 'modpack: ' + hits[0][len(mods):].strip('/').split('/')[0]
    else:
        for folder in ('replace', 'replace_patch'):
            p = 'ui/%s/chara/chara_7/chara_7_%s_%s.bntx' % (folder, name, col)
            subprocess.run([sys.executable, os.path.join(btools, 'arcget.py'), arc, tmp, p], capture_output=True)
            if os.path.exists(os.path.join(tmp, os.path.basename(p))):
                src, origin = os.path.join(tmp, os.path.basename(p)), 'game'
                break
    png = os.path.join(tmp, slug + '.png')
    if name in ('eflame', 'elight'):                      # the select screen has one shared cell: crop each one's own render
        p = 'ui/replace_patch/chara/chara_1/chara_1_%s_only_00.bntx' % name
        subprocess.run([sys.executable, os.path.join(btools, 'arcget.py'), arc, tmp, p], capture_output=True)
        subprocess.run([sys.executable, os.path.join(btools, 'bntx2png.py'), os.path.join(tmp, os.path.basename(p)), png], capture_output=True)
        full = Image.open(png).convert('RGBA'); w = full.width
        box = full.getbbox(); cw = int(w * .62); x0 = max(0, min(w - cw, (box[0] + box[2]) // 2 - cw // 2)); y0 = box[1]
        im = full.crop((x0, y0, x0 + cw, y0 + int(cw * 300 / 454))); origin = 'game (cropped from the full render)'
    elif name == 'trail':                                   # Sora: the modpack's second colour, cropped to the same shape
        hit = glob.glob(os.path.join(glob.escape(mods), '*', 'ui', 'replace*', 'chara', 'chara_1', 'chara_1_trail_01.bntx'))[0]
        subprocess.run([sys.executable, os.path.join(btools, 'bntx2png.py'), hit, png], capture_output=True)
        im = Image.open(png).convert('RGBA').crop((86, 30, 86 + 386, 30 + 255)); origin = 'modpack: ' + hit[len(mods):].strip('/').split('/')[0]
    elif src:
        subprocess.run([sys.executable, os.path.join(btools, 'bntx2png.py'), src, png], capture_output=True)
        im = Image.open(png).convert('RGBA')
    else:
        report[slug] = 'MISSING ' + name; continue
    im = im.resize((330, 218), Image.LANCZOS)
    bg = Image.new('RGBA', im.size, (255, 255, 255, 255)); bg.alpha_composite(im)
    bg.convert('P', palette=Image.ADAPTIVE, colors=128).save(os.path.join(OUT, slug + '.png'), optimize=True)
    report[slug] = origin
json.dump(report, open(os.path.join(ROOT, 'tools/data/portraits/sources.json'), 'w'), indent=1)
print(sum('MISSING' in v for v in report.values()), 'missing of', len(report))
for k, v in report.items():
    if v != 'game': print(' ', k, '<-', v)
