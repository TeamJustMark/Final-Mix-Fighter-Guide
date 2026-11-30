"""make_icons.py - recolour the move-group icons (tools/data/icons-src) into the guide's inks -> brand/icons.
Outlines become charcoal, fills snap to red / yellow / blue, white and the pink backdrop become transparent.
Throws and the shield get the four-colour Smash ball (brand/smash-ball.png)."""
import os
import numpy as np
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC, OUT = os.path.join(ROOT, 'tools/data/icons-src'), os.path.join(ROOT, 'brand/icons')
INK, RED, YEL, BLUE = (51, 50, 58), (208, 54, 47), (238, 178, 31), (45, 91, 176)
SIZE = 256


def recolour(name, light_fill=None):
    im = Image.open(os.path.join(SRC, name + '.png')).convert('RGBA')
    bg = Image.new('RGBA', im.size, (255, 255, 255, 255)); bg.alpha_composite(im)
    a = np.asarray(bg.convert('RGB')).astype(float)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(-1), a.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1)
    out = np.zeros(a.shape[:2] + (4,), float)
    dark = np.clip((150 - mx) / 90, 0, 1)                       # outline coverage (soft edge)
    out[..., :3] = INK; out[..., 3] = dark * 255
    col = (sat > .28) & (mx > 150)
    red = col & (r > g + 40) & (r > b + 40) & (g < 140)
    yel = col & (r > 180) & (g > 140) & (b < 140)
    blu = col & (b > r + 15)
    pink = (r > 235) & (b > 235) & (g < 235) & (g > 190)        # the backdrop orb
    for mask, c in ((red, RED), (yel, YEL), (blu, BLUE)):
        keep = mask & (dark < .5)
        out[keep, :3] = c; out[keep, 3] = 255
    if light_fill:                                               # pale fills (the wing) print as a light tint
        pale = (mx > 200) & (sat < .12) & (mn < 250) & (dark < .5)
        out[pale, :3] = light_fill; out[pale, 3] = 255
    out[pink & (dark < .5), 3] = 0
    return Image.fromarray(out.astype('uint8')).resize((SIZE, SIZE), Image.LANCZOS)


def ball(d):
    return Image.open(os.path.join(ROOT, 'brand/smash-ball.png')).convert('RGBA').resize((d, d), Image.LANCZOS)


GREEN = (44, 154, 69)


def riso(im, spot, shift=(5, 3)):
    """Print the icon as a two-colour risograph: a charcoal plate over one spot-ink plate that sits slightly out
    of register, with grainy, uneven coverage on both. Fills print in the spot ink (paler originals as a lighter
    screen of it); an icon with no fills gets its own silhouette as the spot plate."""
    a = np.asarray(im).astype(float)
    rgb, al = a[..., :3], a[..., 3]
    is_ink = (np.abs(rgb - np.array(INK)).sum(-1) < 40) & (al > 0)
    rng = np.random.default_rng(13)

    def grain(strength, specks):
        fine = rng.random(al.shape)
        coarse = np.kron(rng.random((al.shape[0] // 4 + 1, al.shape[1] // 4 + 1)), np.ones((4, 4)))[:al.shape[0], :al.shape[1]]
        g = 1 - strength * (0.6 * fine + 0.4 * coarse)
        g[fine < specks] *= 0.25                                   # pinholes where the ink missed
        return g

    fill = (~is_ink) & (al > 60)
    plate = np.zeros_like(a); plate[..., :3] = spot
    if fill.sum() > 400:
        luma = rgb @ np.array([.299, .587, .114])
        screen = np.clip(1 - (luma - 150) / 160, .38, 1)           # pale fills become a lighter screen
        plate[..., 3] = np.where(fill, al * screen, 0)
    else:
        plate[..., 3] = np.where(is_ink, al, 0)                    # line icon: ghost of the outline
    plate = np.roll(np.roll(plate, shift[1], 0), shift[0], 1)
    plate[..., 3] *= 0.92 * grain(0.34, 0.035)
    ink = a.copy(); ink[~is_ink, 3] = 0
    ink[..., 3] *= grain(0.22, 0.02)
    out = Image.fromarray(plate.astype('uint8'))
    out.alpha_composite(Image.fromarray(ink.astype('uint8')))
    return out


riso(recolour('hammer'), YEL).save(os.path.join(OUT, 'smash.png'))
riso(recolour('fist'), RED).save(os.path.join(OUT, 'tilts.png'))
riso(recolour('fireball'), RED).save(os.path.join(OUT, 'specials.png'))
riso(recolour('wing', light_fill=(236, 234, 241)), BLUE).save(os.path.join(OUT, 'aerials.png'))
riso(recolour('shoe'), YEL).save(os.path.join(OUT, 'movement.png'))
riso(recolour('laugh'), GREEN).save(os.path.join(OUT, 'taunts.png'))
riso(recolour('arrows'), YEL).save(os.path.join(OUT, 'controls.png'))
sh = recolour('shield'); b = ball(104); sh.alpha_composite(b, ((SIZE - 104) // 2, 66)); riso(sh, GREEN).save(os.path.join(OUT, 'defense.png'))
th = recolour('baseball'); px = np.asarray(th).copy()
px[:, int(SIZE * .455):, 3] = 0                                   # keep the motion lines, drop the baseball
th = Image.fromarray(px); b = ball(118); th.alpha_composite(b, (SIZE - 118 - 18, 36)); riso(th, BLUE).save(os.path.join(OUT, 'throws.png'))
sheet = Image.new('RGB', (SIZE * 5, SIZE * 2), (211, 209, 220))
for k, n in enumerate(['controls', 'tilts', 'smash', 'specials', 'aerials', 'defense', 'throws', 'movement', 'taunts']):
    im = Image.open(os.path.join(OUT, n + '.png')); sheet.paste(im, (SIZE * (k % 5), SIZE * (k // 5)), im)
sheet.save(os.path.join(ROOT, 'tools/data/icons-sheet.png'))
