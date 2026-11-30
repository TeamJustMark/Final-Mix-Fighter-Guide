#!/usr/bin/env python3
"""build_finalmix.py - turn the HDR v0.50.7 fighter guide into the Final Mix fighter guide.

Reads the pinned base guide page (git show BASE:index.html), then
  * restyles it in the Final Mix palette (warm grey paper, charcoal, the four button colours) and keeps the
    risograph treatment (paper grain, misregistered offsets, duotone portraits),
  * adds the 16 new fighters (roster, portraits, move lists, sourced notes, measured frame data),
  * adds the Final Mix pages (what's new, online, training, music, stages, costumes) and per-fighter tips.
Inputs live in tools/data (see prep_finalmix_data.py); move notes are tools/data/moves/<slug>.json.

Run from the repo root:  python3 tools/build_finalmix.py
"""
import base64, copy, html, json, os, re, subprocess, sys

BASE = '821414d'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'tools', 'data')
esc = lambda s: html.escape(html.unescape(str(s)), quote=True)

src = subprocess.run(['git', '-C', ROOT, 'show', BASE + ':index.html'], capture_output=True, check=True).stdout.decode('utf8')


def get_const(name):
    i = src.index('const %s = ' % name) + len('const %s = ' % name)
    val, end = json.JSONDecoder().raw_decode(src, i)
    return val, i, end


def sub_once(text, old, new, count=1):
    assert text.count(old) == count, (text.count(old), old[:90])
    return text.replace(old, new)


# ------------------------------------------------------------------ the 16 new fighters
# unit (booklet icon / mod name), display name, guide slug, base fighter, goes after, CPU move table
NEWF = [
    ('papermario', 'Paper Mario', 'Olimar', 'Dr. Mario', 'pikmin@64-79'),
    ('conker', 'Conker', 'Mario', 'Banjo & Kazooie', 'mario@32-39'),
    ('dreadsamus', 'Dread Samus', 'Samus', 'Samus', 'samus@120-127'),
    ('bandana', 'Bandana Dee', 'Sephiroth', 'Kirby', 'edge@120-127'),
    ('maskedman', 'Masked Man', 'Lucas', 'Lucas', 'lucas@120-127'),
    ('blood', 'Blood Falcon', 'Captain Falcon', 'Captain Falcon', 'captain@24-31'),
    ('tails', 'Tails', 'Sonic', 'Sonic', None),
    ('knuckles', 'Knuckles', 'Sonic', 'Tails', 'sonic@120-127'),
    ('shadow', 'Shadow', 'Wolf', 'Knuckles', 'wolf@120-127'),
    ('rockmanx', 'X', 'Mega Man', 'Mega Man', 'rockman@95-102'),
    ('phoenix', 'Phoenix Wright', 'Captain Falcon', 'X', 'captain@112-119'),
    ('hunter', 'Monster Hunter', 'Ike', 'Phoenix Wright', 'ike@104-111'),
    ('nu', 'Nu-13', 'Snake', 'Terry', None),
    ('bomberman', 'Bomberman', 'Pac-Man', 'Pac-Man', None),
    ('sans', 'Sans', 'Palutena', 'Steve', 'palutena@120-127'),
    ('cuphead', 'Cuphead', 'Banjo & Kazooie', None, 'buddy@32-39'),
]
slug_of = lambda name: re.sub(r'[^a-z0-9]+', '-', name.lower())
booklet = json.load(open(os.path.join(DATA, 'booklet.json'), encoding='utf8'))
blurbs = {u: (series, text) for u, _n, series, text in booklet['new']}
movedata = json.load(open(os.path.join(DATA, 'slot_movedata.json')))

CHARS, c_i, c_e = get_const('CHARS')
PORTRAITS, p_i, p_e = get_const('PORTRAITS')
CHAR_DATA, d_i, d_e = get_const('CHAR_DATA')
FRAME_LIBRARY, f_i, f_e = get_const('FRAME_LIBRARY')

# roster order: each new fighter follows the fighter the select screen puts it after
for u, name, base, after, _t in NEWF:
    if after:
        CHARS.insert(CHARS.index(after) + 1, name)
    else:
        CHARS.append(name)

# every portrait is the character select screen art (tools/extract_css_art.py)
for name in CHARS:
    PORTRAITS[name] = 'data:image/png;base64,' + base64.b64encode(
        open(os.path.join(DATA, 'portraits', slug_of(name).strip('-') + '.png'), 'rb').read()).decode()

# move list template: Mario's categories and inputs, without his descriptions
TEMPLATE = {}
for cat, moves in CHAR_DATA['Mario']['moves'].items():
    TEMPLATE[cat] = []
    for m in moves:
        if m.get('source') == 'controls':
            TEMPLATE[cat].append(copy.deepcopy(m))
        else:
            t = {'name': m['name'], 'groups': m['groups'], 'source': 'finalmix'}
            if m.get('note'):
                t['note'] = m['note']
            TEMPLATE[cat].append(t)

INPUTS = {0: ('attack11', 'Jab', 'Jabs'), 1: ('attacks3', 'Forward Tilt', 'Tilt Attacks'), 2: ('attackhi3', 'Up Tilt', 'Tilt Attacks'),
          3: ('attacklw3', 'Down Tilt', 'Tilt Attacks'), 4: ('attackdash', 'Dash Attack', 'Dash Attack'),
          5: ('attacks4', 'Forward Smash', 'Smash Attacks'), 6: ('attackhi4', 'Up Smash', 'Smash Attacks'),
          7: ('attacklw4', 'Down Smash', 'Smash Attacks'), 8: ('attackairn', 'Neutral Air', 'Aerial Attacks'),
          9: ('attackairf', 'Forward Air', 'Aerial Attacks'), 10: ('attackairb', 'Back Air', 'Aerial Attacks'),
          11: ('attackairhi', 'Up Air', 'Aerial Attacks'), 12: ('attackairlw', 'Down Air', 'Aerial Attacks'),
          13: ('specialn', 'Neutral Special', 'Special Attacks'), 14: ('specials', 'Side Special', 'Special Attacks'),
          15: ('specialhi', 'Up Special', 'Special Attacks'), 16: ('speciallw', 'Down Special', 'Special Attacks')}


def num(x):
    return ('%g' % x)


def frame_records(table):
    out = []
    for m in movedata.get(table, []):
        mid, label, cat = INPUTS[m['input']]
        if m['aerial'] and m['input'] >= 13:
            mid, label = mid.replace('special', 'specialair'), label + ' (Air)'
        hits = [{'Active': ('%d' % w['start']) if w['start'] == w['end'] else '%d-%d' % (w['start'], w['end']),
                 'Damage': num(w['dmg']), 'Angle': 'Sakurai' if w['angle'] == 361 else '%d°' % w['angle'],
                 'BKB / KBG': ('%s fixed' % num(w['kb'])) if w['fixed'] else '%s / %s' % (num(w['kb']), num(w['kbg'])),
                 'On shield': '', 'ID': '', 'Hitbox': 'strongest in window'} for w in m['windows']]
        out.append({'id': mid, 'label': label, 'category': cat, 'source': 'finalmix',
                    'startup': str(m['windows'][0]['start']) if m['windows'] else '',
                    'faf': '' if m['faf'] >= 255 else str(m['faf']), 'landing': '–', 'autocancel': '', 'hits': hits})
    return out


FM_NEW = {}
MOVE_KEY = {'Forward Special': 'Forward Special', 'Side Special': 'Forward Special'}
for u, name, base, _after, table in NEWF:
    slug = slug_of(name)
    path = os.path.join(DATA, 'moves', slug + '.json')
    notes = json.load(open(path, encoding='utf8')) if os.path.exists(path) else {}
    nm = notes.get('moves', {})
    moves = copy.deepcopy(TEMPLATE)
    described = 0
    for cat in moves:
        for m in moves[cat]:
            keys = ['Forward Air', 'Back Air'] if m['name'] == 'Forward / Back Air' else [m['name']]
            if m.get('source') != 'finalmix':
                continue
            got = [(k, nm[k]) for k in keys if k in nm and (nm[k].get('desc') or nm[k].get('alt'))]
            if len(keys) == 1 and got:
                n = got[0][1]
                if n.get('alt'):
                    m['alt'] = esc(n['alt'])
                if n.get('desc'):
                    m['desc'] = esc(n['desc'])
                described += 1
            elif got:
                m['variants'] = [{'label': k + (' — ' + esc(n['alt']) if n.get('alt') else ''), 'desc': esc(n.get('desc', ''))}
                                 for k, n in got]
                described += 1
    tech = []
    if nm.get('Final Smash') and (nm['Final Smash'].get('desc') or nm['Final Smash'].get('alt')):
        fs = nm['Final Smash']
        tech.append({'name': 'Final Smash' + (' — ' + esc(fs['alt']) if fs.get('alt') else ''), 'short': 'Final Smash',
                     'body': [[esc(fs.get('desc') or fs.get('alt')), []]]})
    for t in notes.get('tech', []):
        if t.get('points'):
            tech.append({'name': esc(t['title']), 'short': esc(t['title']), 'body': [[esc(p), []] for p in t['points']]})
    if notes.get('finalMixChanges'):
        tech.append({'name': 'What Final Mix changed', 'short': 'Final Mix changes',
                     'body': [[esc(p), []] for p in notes['finalMixChanges']]})
    entry = {'moves': moves, 'wikiUrl': 'https://www.ssbwiki.com/Super_Smash_Bros._Ultimate'}
    if tech:
        entry['tech'] = tech
    CHAR_DATA[name] = entry
    series, blurb = blurbs[u]
    FM_NEW[name] = {'series': esc(series), 'blurb': blurb, 'measured': bool(table and movedata.get(table))}
    if table and movedata.get(table):
        FRAME_LIBRARY[slug] = frame_records(table)
    print('%-15s moves described %2d  tech %d  frame rows %d' % (name, described, len(tech), len(FRAME_LIBRARY.get(slug, []))))

# one Final Mix tip per existing fighter (the booklet's picks from the game's loading-screen tips)
ALIAS = {'PAC-MAN': ['Pac-Man'], 'Pyra / Mythra': ['Pyra', 'Mythra'], 'Pokémon Trainer': ['Squirtle', 'Ivysaur', 'Charizard']}
FM_TIPS = {}
for _u, n, title, text in booklet['roster']:
    n = html.unescape(n)
    for name in ALIAS.get(n, [n]):
        assert name in CHARS, name
        FM_TIPS[name] = [html.unescape(title), html.unescape(text)]

# ------------------------------------------------------------------ Final Mix pages (text from the instruction booklet)
T = lambda text, kids=None: [text, kids or []]
B = lambda label, text: '<b>%s</b> — %s' % (label, text)
FM_PAGES = [
    {'short': 'New challengers', 'name': 'New Challengers', 'roster': True, 'body': [
        T('Sixteen fighters join Final Mix, each with a cell on the character select screen and a moveset of their own. Here they are in the order they appear there. Choose one to open its guide.'),
    ]},
    {'short': 'The basics', 'name': 'What Final Mix changes', 'body': [
        T("Final Mix turns Smash Ultimate into a faster, more skilful game in the style of <em>Melee</em> and <em>Project M</em>, and keeps Ultimate's whole cast."),
        T(B('Wavedashing', 'air dodge into the ground to slide along it.')),
        T(B('One air dodge per jump', 'and you can aim it.')),
        T(B('Edge hogging', 'only one fighter can hold a ledge.')),
        T(B('Teching, DI and crouch cancelling', 'ways to survive hits, as in the older games.')),
        T(B('New moves and mechanics', 'for every fighter, and 16 new fighters.')),
        T('Final Mix runs on WindowSmash, which lets Smash Ultimate (version 13.0.5) run on a Windows PC or a Mac with no emulator.'),
    ]},
    {'short': 'Controls', 'name': 'Controls Final Mix adds', 'body': [
        T(B('Parry button', 'press it just as an attack hits. It does not wear down your shield, and the attacker is left open for a moment. Time it on a projectile to send it back.')),
        T(B('Wall jump input', 'flick the stick away from the wall, or hold toward it and press jump.')),
        T(B('Bidou', "hold the button you've chosen and your second stick does a tiny, perfectly timed flick, which makes precise movement much easier.")),
        T(B('Footstool', "jump off an opponent's head by pressing a taunt button, or two jump buttons at once.")),
        T(B('Short hop', 'tap jump, or press two jump buttons at once. Pressing an air attack as you start a jump no longer forces a short hop.')),
        T(B('Salty Runback', 'press L + R + A + Y + Start during a match, or right after it, to restart it. Start or B skips the results screen.')),
        T(B('Stage striking', 'on stage select, hover over a stage and press Z (ZR on a Pro Controller) to strike it. Hold for 3 seconds to unstrike.')),
        T('Hot keys on PC', [T('Esc — the Esc menu (Windows): display, controllers, online lobby and game options'), T('F1 — frame rate on / off; F2 — frame rate details'), T('F3 — screenshot'), T('F11 or Alt + Enter — full screen')]),
    ]},
    {'short': 'Quick reference', 'name': 'Technique quick reference', 'body': [
        T(B(a, b)) for a, b in [
            ('Wavedash', 'jump, then air dodge diagonally down before leaving the ground'),
            ('Waveland', 'air dodge down at an angle just above the ground or a platform'),
            ('Dash dance', 'dash, then dash the other way at the start of the dash'),
            ('Perfect pivot', 'dash back within 3 frames of a dash, then let go'),
            ('DACUS', 'up or down smash right after a dash attack starts (frames 3 to 9)'),
            ('Moonwalk', 'during a dash, half-circle the stick backward'),
            ('Fast fall', 'down at or after the peak of a jump; an air attack no longer stops it'),
            ('Attack cancel', 'jump within the first three frames of a ground attack to turn it into an air attack'),
            ('Tech', 'shield just before hitting a floor, wall or ceiling'),
            ('DI', 'hold a direction while being hit; it works on light hits too'),
            ('Hit shuffling', 'in the split second before a hit sends you flying, you shift toward the direction you hold'),
            ('Crouch cancel', 'crouching makes hits push you 30% less'),
            ('Escape tumble', 'wiggle the stick left and right, then air dodge'),
            ('Shield drop', 'shield on a platform, tilt slowly down'),
            ('Glide toss', 'attack early in an air dodge or roll while holding an item'),
            ('Ledges', 'the first fighter to grab an edge keeps it; you cannot catch the ledge while rising, except during an air dodge or a tether'),
        ]
    ]},
    {'short': 'Training', 'name': 'Training with BEATBREAK', 'body': [
        T("BEATBREAK is the Final Mix Training bot. It plays as player 2 for the whole match, knows all of Final Mix's techniques, and learns how you play."),
        T('What it learns', [T('How you get up, use the ledge, get back to the stage and escape combos.'), T('Every Training game is saved in the recordings folder so it can learn from it. Recordings stay on your PC and are never sent anywhere.')]),
        T('Setting up', [T("In the launcher's Training page, type your name: BEATBREAK keeps what it learns about you under it."), T('Reactions: Instant is the strongest. Human speed waits about a third of a second before reacting.'), T('Press Start training, then choose Smash from the main menu.'), T('On character select, hold the two buttons shown in the booklet to drive player 2 with your controller, pick its fighter, then hold them again to take your controller back.')]),
        T('Use a different name for each player who trains on the same PC, so BEATBREAK learns each of you separately.'),
    ]},
    {'short': 'Online', 'name': 'Playing online', 'body': [
        T('The Final Mix lobby', [T('Sign in from the launcher (top right) with Discord or e-mail.'), T('In Settings > Online lobby, set Play online in to Final Mix lobby and pick a server region: North America, Europe or South America.'), T('Press Launch. In the game, open Local Wireless and create a room, or join one.'), T("Leave the lobby code empty to meet every Final Mix player, or type the same code as your friends to see only each other's rooms."), T('Every player needs their own account, and players must pick the same region to meet.')]),
        T('Battle Arenas', [T('With the Final Mix lobby set up, choose Arena on the main menu.'), T('Create Arena: set the rules and a name. Share the arena ID shown on screen.'), T('Join Arena: choose Enter Arena ID and type the ID your friend gives you.')]),
        T('One-on-one with rollback', [T("Both players open the launcher's Rollback page and swap addresses. One presses Host (player 1), the other Join (player 2), at the same time."), T('In the game choose Smash (not Local Wireless). Pick your own fighter as player 1, keep the default rules (4 stocks). The host picks the stage.'), T('Rollback uses its own stage list. There is no music in rollback matches, but sound effects and voices play.'), T('Both players need the same Final Mix release. The game uses UDP port 39610.')]),
    ]},
    {'short': 'Launcher', 'name': 'The Final Mix Launcher', 'body': [
        T(B('Launch', 'play offline: Final Mix with your music and the offline stage list.')),
        T(B('Training', 'train against BEATBREAK.')),
        T(B('Rollback', 'play one person online with rollback netcode: one hosts, the other joins.')),
        T(B('Tools', 'tournament stages, Prepare Shaders, My Music, logs and Make bug report.')),
        T(B('Update', 'install or update Final Mix. Your saves, settings, music and Training bot data are always kept.')),
        T(B('Settings', 'display, controllers and online lobby: the same pages as the Esc menu in the game.')),
        T('Installing on Windows', [T('You get two files: Final Mix Launcher.exe and a FinalMix-(date).zip. Copy both into a new, empty folder on the PC’s own drive. Do not unzip the ZIP yourself.'), T('Open the launcher, press Update, then Yes. About 60 GB is needed while installing; the game takes about 32 GB.'), T('On the first start the launcher asks whether to prepare shaders. Yes builds them now (an hour or more); No prepares each effect the first time you see it.')]),
        T('On a Mac', [T('Apple Silicon, macOS 14 or newer. Copy the whole FinalMix folder to your home folder or a fast SSD, then open Final Mix Launcher and press Launch.'), T('The Mac has no Esc menu yet: change settings in the launcher.')]),
    ]},
    {'short': 'My Music', 'name': 'My Music', 'body': [
        T('Open Tools > My Music in the launcher. Songs can be MP3, M4A, FLAC, WAV or AIFF; the game works out where each loops and evens out the volume.'),
        T(B('Replace a track', 'add a song and type to find the track it replaces.')),
        T(B('Add new songs', "put them in one of the game's series to play on its stages, or make a new series with a picture as its emblem.")),
        T('56 new songs already in Final Mix', [T('Ace Attorney — 10, its own series with Phoenix’s emblem'), T('BlazBlue — 16, for Nu-13'), T('Cuphead — 6'), T('FINAL FANTASY VII — 3, added to the FINAL FANTASY series'), T('Monster Hunter — 8'), T('Project DIVA — 7 Hatsune Miku songs'), T('Undertale — 6, for Sans')]),
        T('Nine Kingdom Hearts songs by Yoko Shimomura also replace tracks in the Kingdom Hearts series.'),
    ]},
    {'short': 'Stages', 'name': 'Competitive stages', 'body': [
        T('Starters', [T('Battlefield'), T('Hollow Bastion — adjustments by Suddy'), T('Garreg Mach Monastery — by Ginn, layout by JoBen'), T('Smashville'), T('Frigate Husk — by JoBen, inspired by P+DT')]),
        T('Counterpicks', [T('Northern Cave — by Suddy & C#'), T('Realm of Gamecube — by Devory'), T('Bramble Blast — by C#'), T('Sky Sanctuary Zone — by C#')]),
        T("Change the online and offline lists in the launcher's Tools > Tournament Stages. A list can have several pages of up to 7 starters and 7 counterpicks, or use the official Seasonal list."),
        T("Offline, Final Mix's other stages are open too, including Duel Battlefield, Pokémon Stadium 3, Deadline, Ganon's Tower, Royal Sanctum, Bowser's Kingdom, World 1-2, Dinosaur Land, Butter Building, Poké Floats and Wario Land."),
    ]},
]


# ------------------------------------------------------------------ extracted move data and per-fighter overrides
# tools/data/frames/<slug>.json      {"records": [...], "notes": "...", "attributes": [...], "method": "source|static|measured"}
# tools/data/collisions/<slug>.json  hitbox overlays, merged into rig-assets/collisions.js
# tools/data/overrides/<slug>.json   replacement guide data for an existing fighter (moves, tech, frames, attributes...)
FRAME_EXTRAS, x_i, x_e = get_const('FRAME_EXTRAS')
FM_NOTES = {}
name_of = {slug_of(n).strip('-'): n for n in CHARS}
name_of.update({'banjo-kazooie': 'Banjo & Kazooie', 'rosalina-luma': 'Rosalina & Luma', 'mr-game-watch': 'Mr. Game & Watch'})
for path in sorted(__import__('glob').glob(os.path.join(DATA, 'frames', '*.json'))):
    slug = os.path.basename(path)[:-5]
    d = json.load(open(path, encoding='utf8'))
    if not d.get('records'):
        continue
    FRAME_LIBRARY[slug] = d['records']
    extra = FRAME_EXTRAS.get(slug, {'notes': '', 'attributes': []})
    if d.get('attributes'):
        extra['attributes'] = d['attributes']
    if d.get('notes'):
        extra['notes'] = d['notes']
    FRAME_EXTRAS[slug] = extra
    name = name_of[slug]
    if name in FM_NEW:
        FM_NEW[name]['measured'] = True
        FM_NEW[name]['method'] = d.get('method', 'source')
    print('frames   %-15s %3d records (%s)' % (slug, len(d['records']), d.get('method', 'source')))
for path in sorted(__import__('glob').glob(os.path.join(DATA, 'overrides', '*.json'))):
    slug = os.path.basename(path)[:-5]
    d = json.load(open(path, encoding='utf8'))
    name = name_of[slug]
    entry = CHAR_DATA[name]
    for cat, moves in (d.get('moves') or {}).items():
        entry['moves'][cat] = moves
    if d.get('tech'):
        entry['tech'] = d['tech']
    if 'schemeNote' in d:
        if d['schemeNote']:
            entry['schemeNote'] = d['schemeNote']
        else:
            entry.pop('schemeNote', None)
    if d.get('frames'):
        FRAME_LIBRARY[slug] = d['frames']
    extra = FRAME_EXTRAS.get(slug, {'notes': '', 'attributes': []})
    if d.get('attributes'):
        extra['attributes'] = d['attributes']
    if d.get('notes'):
        extra['notes'] = d['notes']
    FRAME_EXTRAS[slug] = extra
    if d.get('summary'):
        FM_NOTES[name] = esc(d['summary'])
    print('override %-15s moves %s tech %s frames %s' % (slug, list((d.get('moves') or {}).keys()), bool(d.get('tech')), bool(d.get('frames'))))
cpath = os.path.join(ROOT, 'rig-assets', 'collisions.js')
ctext = open(cpath, encoding='utf8').read()
cprefix = ctext[:ctext.index('=') + 1]
collisions = json.JSONDecoder().raw_decode(ctext, len(cprefix))[0]
changed = False
for path in sorted(__import__('glob').glob(os.path.join(DATA, 'collisions', '*.json'))):
    slug = os.path.basename(path)[:-5]
    d = json.load(open(path, encoding='utf8'))
    merged = dict(collisions.get(slug, {})); merged.update(d)
    if merged != collisions.get(slug):
        collisions[slug] = merged; changed = True
    print('overlays %-15s %3d motions (%d supported)' % (slug, len(d), sum(1 for v in d.values() if v.get('supported'))))
if changed:
    open(cpath, 'w', encoding='utf8').write(cprefix + json.dumps(collisions, ensure_ascii=False, separators=(',', ':')) + ';')

# ------------------------------------------------------------------ this is the Final Mix guide: no base-mod names, no version breakdown
def scrub(o):
    if isinstance(o, str):
        o = o.replace('Character notes from the HDR document', 'Character notes').replace('HDR character notes', 'Character notes')
        o = re.sub(r'HewDraw Remix|\bHDR\b', 'Final Mix', o)
        o = re.sub(r'\s*\[[^\]]*\b0\.\d\d(\.\d+)?[^\]]*\]', '', o)
        return re.sub(r'\s*\(?v0\.50(\.\d+)?( prerelease| beta)?\)?', '', o) if re.search(r'v0\.50', o) else o
    if isinstance(o, list):
        return [scrub(x) for x in o]
    if isinstance(o, dict):
        return {k: (v if k in ('wikiUrl', 'sourceUrl') else scrub(v)) for k, v in o.items()
                if k != 'releaseNotes' and not (k == 'sourceUrl' and ('HewDraw' in v or 'docs.google' in v))}
    return o


CHAR_DATA = scrub(CHAR_DATA)
FM_NEW = scrub(FM_NEW)
FRAME_EXTRAS = scrub(FRAME_EXTRAS)
FM_NOTES = scrub(FM_NOTES)
ADV, a_i, a_e = get_const('ADV')
ADV = scrub(ADV)

# ------------------------------------------------------------------ rebuild the page
out = src
for name, val, (i, e) in sorted([('CHARS', CHARS, (c_i, c_e)), ('PORTRAITS', PORTRAITS, (p_i, p_e)), ('CHAR_DATA', CHAR_DATA, (d_i, d_e)),
                                 ('FRAME_LIBRARY', FRAME_LIBRARY, (f_i, f_e)),
                                 ('FRAME_EXTRAS', FRAME_EXTRAS, (x_i, x_e)), ('ADV', ADV, (a_i, a_e))], key=lambda x: -x[2][0]):
    out = out[:i] + json.dumps(val, ensure_ascii=False, separators=(',', ':')) + out[e:]

css = open(os.path.join(ROOT, 'tools', 'finalmix.css'), encoding='utf8').read()
js = open(os.path.join(ROOT, 'tools', 'finalmix.js'), encoding='utf8').read()

# palette: hard-coded riso inks in the old stylesheet -> Final Mix inks
head_end = out.index('</style>')
style = out[:head_end]
for old, new in [('242,207,91', '238,178,31'), ('144,137,204', '45,91,176'), ('178,58,94', '58,57,62'),
                 ('124,200,106', '44,154,69'), ('216,75,90', '208,54,47'), ('58,36,54', '42,42,45')]:
    style = style.replace(old, new)
out = style + css + out[head_end:]

out = sub_once(out, '<title>HDR Fighter Guide</title>',
               '<title>Final Mix Fighter Guide</title>\n<meta name="description" content="Move reference and training guide for Final Mix: every fighter, the 16 new challengers, techniques, frame data and animated previews.">\n<link rel="icon" href="brand/smash-ball.png">')

# riso duotone inks: charcoal, and the four button colours
filters = ''
for fid, dark, mid in [('duo-red', (.33, .06, .05), (.816, .212, .184)), ('duo-ink', (.165, .165, .176), (.60, .59, .66)),
                       ('duo-blue', (.086, .125, .227), (.176, .357, .69)), ('duo-green', (.06, .22, .11), (.173, .604, .271)),
                       ('duo-yellow', (.227, .224, .243), (.933, .698, .122))]:
    light = (.827, .820, .863)   # the grey stock
    rows = ''.join('<feFunc%s type="table" tableValues="%s"/>' % (ch, ' '.join('%.3f' % c[k] for c in (dark, mid, light)))
                   for k, ch in enumerate('RGB'))
    filters += ('<filter id="%s" color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="0.2126 0.7152 0.0722 0 0 '
                '0.2126 0.7152 0.0722 0 0 0.2126 0.7152 0.0722 0 0 0 0 0 1 0"/><feComponentTransfer>%s</feComponentTransfer></filter>\n' % (fid, rows))
a = out.index('<filter id="duo-red"'); b = out.index('</filter>', a) + len('</filter>')
out = out[:a] + filters + out[b:]

# viewer backdrop: the launcher's ground colour
out = out.replace('background:#282535', 'background:#29282c')

# script: data + behaviour
inject = ('const FM_NEW = %s;\nconst FM_TIPS = %s;\nconst FM_PAGES = %s;\nconst FM_NOTES = %s;\n' % tuple(
    json.dumps(x, ensure_ascii=False, separators=(',', ':')) for x in (FM_NEW, FM_TIPS, FM_PAGES, FM_NOTES))) + js
out = sub_once(out, '\nrender();\n</script>', '\n' + inject + '\nrender();\n</script>')

out = sub_once(out, "  chartech: ['select','training','chartech']\n};", "  chartech: ['select','training','chartech'],\n  finalmix: ['select','finalmix']\n};")
out = sub_once(out, "  chartech:'Character Specific Tech'\n};", "  chartech:'Character Specific Tech', finalmix:'Final Mix'\n};")
out = sub_once(out, "  if(r!=='select' && !currentChar){ r='select'; }", "  if(r!=='select' && r!=='finalmix' && !currentChar){ r='select'; }")
out = sub_once(out, "  if(route==='select') renderSelect();", "  if(route==='select') renderSelect();\n  else if(route==='finalmix') renderFinalMix();")
out = sub_once(out, "document.title=(route==='select' ? 'Character Select' : currentChar+' · '+CRUMB_LABEL[route])+' · HDR Fighter Guide';",
               "document.title=(route==='select' ? 'Character Select' : route==='finalmix' ? 'What\\'s in Final Mix' : currentChar+' · '+CRUMB_LABEL[route])+' · Final Mix Fighter Guide';")
out = sub_once(out, "  if(route==='chartech'){\n    const T = getTech();",
               "  if(route==='finalmix'){\n    if(e.key==='ArrowRight' || e.key==='ArrowDown'){ fmIdx=(fmIdx+1)%FM_PAGES.length; renderFmTags(); renderFmStage(); e.preventDefault(); }\n    else if(e.key==='ArrowLeft' || e.key==='ArrowUp'){ fmIdx=(fmIdx-1+FM_PAGES.length)%FM_PAGES.length; renderFmTags(); renderFmStage(); e.preventDefault(); }\n    return;\n  }\n  if(route==='chartech'){\n    const T = getTech();")

# character select: masthead, Final Mix entry, roster filter
out = sub_once(out, "'<header><h1>Character Select</h1><p class=\"release-version\">HEWDRAW REMIX · v0.50.7 · Ultimate 13.0.5</p></header>' + releaseOverview() +",
               "'<header><h1>Character Select</h1><p class=\"release-version\">SUPER SMASH BROS. FINAL MIX · Ver. 0.01 · Ultimate 13.0.5</p></header>' + fmEntry() +")
out = sub_once(out, "<p id=\"fighter-count\" role=\"status\"", "<div class=\"fm-filter\" id=\"fm-filter\"></div><p id=\"fighter-count\" role=\"status\"")
out = sub_once(out, "  const matches=CHARS.filter(name=>normalize(name).includes(normalize(fighterQuery)));",
               "  const matches=CHARS.filter(name=>normalize(name).includes(normalize(fighterQuery)) && (!fmOnlyNew || FM_NEW[name]));\n  fmRenderFilter();fmInkPrev=-1;")
out = sub_once(out, "const f=document.createElement('button');f.className='fighter';f.type='button';",
               "const f=document.createElement('button');f.className='fighter ink'+fmInk(name)+(FM_NEW[name]?' new':'');f.type='button';if(FM_NEW[name])f.setAttribute('aria-label',name+', new challenger');")
out = sub_once(out, "'<span class=\"fname\">'+name+'</span>';\n    f.onclick", "(FM_NEW[name]?'<span class=\"fm-new\" aria-hidden=\"true\">NEW</span>':'')+'<span class=\"fname\">'+name+'</span>';\n    f.onclick")
out = sub_once(out, "document.getElementById('fighter-count').textContent=matches.length+' of '+CHARS.length+' fighters';",
               "document.getElementById('fighter-count').textContent=matches.length+' of '+CHARS.length+' fighters · '+Object.keys(FM_NEW).length+' new in Final Mix';")

out = sub_once(out, "'<img class=\"riso\" loading=\"lazy\" decoding=\"async\" src=\"'+PORTRAITS[name]+'\" alt=\"\">'",
               "'<span class=\"pwrap\"><img class=\"riso\" loading=\"lazy\" decoding=\"async\" src=\"'+PORTRAITS[name]+'\" alt=\"\"><img class=\"full\" loading=\"lazy\" decoding=\"async\" src=\"'+PORTRAITS[name]+'\" alt=\"\"></span>'")

out = sub_once(out, "b.innerHTML = '<span class=\"badge\">SET UP</span><span class=\"tname\">Recommended Controls</span>';",
               "b.innerHTML = '<span class=\"gicon paper\" aria-hidden=\"true\"><img src=\"brand/icons/controls.png\" alt=\"\" width=\"256\" height=\"256\"></span><span class=\"tname\">Recommended Controls</span>';")

# fighter page: Final Mix card
out = sub_once(out, "'<header><h1>'+currentChar+'</h1><p class=\"sub\">Training guide</p></header>' +",
               "'<header><h1>'+currentChar+'</h1><p class=\"sub\">'+(FM_NEW[currentChar]?'New challenger · '+FM_NEW[currentChar].series:'Training guide')+'</p></header>' + fmFighterCard() +")

# move source badge and frame tables for the new fighters
out = sub_once(out, "function moveSource(m){\n", "function moveSource(m){\n  if(m.source==='finalmix') return '<span class=\"move-badge fm-source\">FINAL MIX</span>';\n")
out = sub_once(out, " function table(record){\n", " function table(record){\n  if(FM_NEW[currentChar]){get('anim-timing').textContent=fmTiming(record);get('anim-data').innerHTML=fmTable(record);return;}\n")
out = sub_once(out, "if(!manifest||!options.length){host.innerHTML=", "if(!manifest||!options.length){if(FM_NEW[currentChar]){fmNoRig(host,m);return;}host.innerHTML=")

# no base-mod names or version breakdown in the page's own wording
out = sub_once(out, "(data.releaseNotes?'<details class=\"release-overview\"><summary>'+releaseEscape(currentChar)+' · v0.50.7 changes</summary>'+renderTechBody(data.releaseNotes,0)+'<p><a href=\"'+FRAME_META.releaseUrl+'\" target=\"_blank\" rel=\"noopener noreferrer\">Release notes</a></p></details>':'')+", "")
out = sub_once(out, "<summary>v0.50.7 fighter attributes</summary>", "<summary>Fighter attributes</summary>")
out = sub_once(out, "  if(m.releaseNotes) info += '<div class=\"release-move-notes\"><h3>v0.50.7 changes</h3>'+renderTechBody(m.releaseNotes,0)+'</div>';\n", "")
out = sub_once(out, "<summary>v0.50.7 frame data &amp; source notes</summary>", "<summary>Frame data &amp; source notes</summary>")
out = sub_once(out, "const label = isHdr ? 'HEWDRAW REMIX' : 'ULTIMATE';", "const label = isHdr ? 'FINAL MIX' : 'ULTIMATE';\n  if(isHdr) return '<span class=\"move-badge fm-source\">FINAL MIX</span>';")
out = sub_once(out, "? 'https://docs.google.com/document/d/1dv7XGIRGmmYVPWyREW39VAehTUFeXqRGn2Zch5O-Fyw/edit'", "? ''")
out = sub_once(out, "const HDR_BADGE = ' <span class=\"hdr\">HewDraw Remix</span>';", "const HDR_BADGE = ' <span class=\"hdr\">Final Mix</span>';")
out = sub_once(out, "Hitboxes follow the literal commands in the HDR move script. ", "Hitboxes follow the literal commands in the move script. ")
out = sub_once(out, "'no supported HDR collision script'", "'no supported collision script'")
a = out.index("'</p></details><p><a href=\"https://github.com/HDR-Development/HewDraw-Remix/tree/'+FRAME_META.sourceCommit")
b = out.index("</a></p>';", a) + len("</a></p>';")
out = out[:a] + "'</p></details>';" + out[b:]
# the old schematic viewer is unused; drop its wording too
out = out.replace("(record.source==='hdr'?'HEWDRAW REMIX':'ULTIMATE')", "(record.source==='hdr'?'FINAL MIX':'ULTIMATE')")
a = out.index("'<a href=\"https://hdr-mod.com/prerelease/'"); b = out.index("</a>. '", a) + len("</a>. '")
out = out[:a] + "'the frame table. '" + out[b:]
a = out.index("<p><a href=\"https://github.com/HDR-Development/HewDraw-Remix/tree/4c1bdf2"); b = out.index("</a></p>'", a) + len("</a></p>")
out = out[:a] + out[b:]
a = out.index("<!-- Source and license attribution (non-displayed):"); b = out.index("-->", a) + 3
out = out[:a] + out[b:]
out = re.sub(r'const FRAME_META = \{[^\n]*\};', 'const FRAME_META = {"ultimate":"13.0.5"};', out)
a = out.index("function releaseOverview(){"); b = out.index("function fighterReleaseOverview(){")
out = out[:a] + out[b:]
out = re.sub(r'const RELEASE_CHANGES = [^\n]*\n', '', out)

out = sub_once(out, "'Motion: '+motion.source+'. '", "'Motion: '+fmSrc(motion.source)+'. '")
out = sub_once(out, "(collision?.reason||'no supported collision script')", "(fmSrc(collision?.reason||'')||'no supported collision script')")

# a record may name the guide move it belongs to ("move"); that decides placement instead of its clip name
out = sub_once(out, "const found=all.filter(x=>code?code.test(motionCode(x)):x.label.toLowerCase()===n.toLowerCase());",
               "const found=all.filter(x=>x.move?x.move===n:(code?code.test(motionCode(x)):x.label.toLowerCase()===n.toLowerCase()));")

# footer: fan-project notice on every page
out = sub_once(out, '<main id="page" tabindex="-1"></main>',
               '<main id="page" tabindex="-1"></main>\n  <footer class="fm-foot"><div class="fm-stripe" aria-hidden="true"></div><p><b>Super Smash Bros. Final Mix Fighter Guide.</b> An unofficial, fan-made guide. Final Mix is a free fan modification of Super Smash Bros. Ultimate; neither it nor this guide is made, endorsed or sold by Nintendo. Characters and artwork are the property of their owners.</p></footer>')

open(os.path.join(ROOT, 'index.html'), 'w', encoding='utf8').write(out)
print('index.html', len(out) // 1024, 'KB', len(CHARS), 'fighters')
