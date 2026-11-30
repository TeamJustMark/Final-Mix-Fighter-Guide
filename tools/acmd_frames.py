#!/usr/bin/env python3
"""acmd_frames.py - derive move frame data and hitbox overlays from a fighter's smashline (Rust) ACMD scripts.

Reads the fighter's Rust source, its motion list (motion_list.yml or motion_list.bin), and optionally the
Final Mix balance table and fighter_param patch, then writes

    <out>/frames/<slug>.json      {"records": [...], "notes": "...", "attributes": [...]}
    <out>/collisions/<slug>.json  {motion: {"supported", "reason", "hits"}}

Example:
    acmd_frames.py --slug bomberman --source path/to/plugin/src --motion-list path/to/motion_list.bin \
        --anim-dir path/to/motion/body/c120 --manifest rig-assets/manifest.js \
        --balance slot_balance.txt --balance-kind pacman --balance-slot 120 \
        --fighter-param fighter_param.prcxml --param-row bomberman --out tools/data

Frame model (matches the guide's existing frame data): on game frame 1 the motion frame becomes 1; every later game
frame adds the current motion rate. A script command with trigger frame N runs on the first game frame whose
motion frame is >= N. FT_MOTION_RATE(r) sets rate 1/r, FT_MOTION_RATE_RANGE(a, b, n) sets (b - a) / n.
Frame-library numbers are game frames; collision overlays are animation (script) frames, end = clear frame.
"""
import argparse, json, math, os, re, struct, sys, zlib

EPS = 1e-4
NOHIT = 'no hitboxes'


def h40(s):
    return (len(s) << 32) | zlib.crc32(s.encode())


# ----------------------------------------------------------------------------------------------------------------
# motion lists

def read_motion_list_bin(path, names):
    b = open(path, 'rb').read()
    _magic, _path, count = struct.unpack_from('<QQQ', b, 0)
    o, out = 24, []
    for _ in range(count):
        kind, game, flags, _blend, cnt, size = struct.unpack_from('<QQHBBI', b, o)
        o += 24
        anims = list(struct.unpack_from('<%dQ' % cnt, b, o))
        o += 8 * cnt + (cnt + 3) // 4 * 4
        body = b[o:o + size]
        o += size
        extra = list(body[size // 8 * 8:]) + [0, 0, 0, 0]
        out.append({'kind': names.get(kind, '0x%x' % kind), 'game': names.get(game, '0x%x' % game),
                    'loop': bool(flags & 2), 'anims': [names.get(a, '0x%x' % a) for a in anims],
                    'xlu_start': extra[0], 'xlu_end': extra[1], 'cancel': extra[2]})
    if o != len(b):
        raise SystemExit('motion_list.bin: unexpected layout')
    return out


def read_motion_list_yml(path):
    out, cur, section = [], None, None
    for line in open(path, encoding='utf-8'):
        m = re.match(r'^  ("?)([A-Za-z0-9_]+)\1:\s*$', line)
        if m:
            cur = {'kind': m.group(2), 'game': '', 'loop': False, 'anims': [], 'xlu_start': 0, 'xlu_end': 0, 'cancel': 0}
            out.append(cur)
            continue
        if cur is None:
            continue
        m = re.match(r'^\s+(game_script|loop|xlu_start|xlu_end|cancel_frame):\s*"?([^"\n]*)"?\s*$', line)
        if m:
            k, v = m.groups()
            if k == 'game_script':
                cur['game'] = v
            elif k == 'loop':
                cur['loop'] = v == 'true'
            else:
                cur[{'cancel_frame': 'cancel'}.get(k, k)] = int(v)
        m = re.match(r'^\s+- name:\s*"?([^"\n]*)"?\s*$', line)
        if m:
            cur['anims'].append(m.group(1))
    return out


def anim_frames(path):
    """Frame count of a .nuanmb (final frame index + 1), or None."""
    try:
        b = open(path, 'rb').read(64)
    except OSError:
        return None
    i = b.find(b'MINA')
    if i < 0:
        return None
    v = struct.unpack_from('<f', b, i + 8)[0]
    return v + 1 if 0 <= v < 100000 else None


def anim_key(name):
    """c00attack11.nuanmb / nu_attack11.nuanmb -> attack11 (the rig manifest's motion key)."""
    n = name.lower()
    if n.endswith('.nuanmb'):
        n = n[:-7]
    n = re.sub(r'^[a-z]\d\d', '', n)
    n = re.sub(r'^[a-z0-9]+_', '', n)
    return n


# ----------------------------------------------------------------------------------------------------------------
# Rust script parsing

def strip_comments(src):
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c == '"':
            j = i + 1
            while j < n and src[j] != '"':
                j += 2 if src[j] == '\\' else 1
            out.append(src[i:j + 1])
            i = j + 1
        elif src.startswith('//', i):
            j = src.find('\n', i)
            i = n if j < 0 else j
        elif src.startswith('/*', i):
            j = src.find('*/', i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def match_close(s, i, open_c='{', close_c='}'):
    depth = 0
    while i < len(s):
        c = s[i]
        if c == '"':
            i += 1
            while i < len(s) and s[i] != '"':
                i += 2 if s[i] == '\\' else 1
        elif c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(s) - 1


def split_args(s):
    args, depth, cur = [], 0, ''
    i = 0
    while i < len(s):
        c = s[i]
        if c == '"':
            j = i + 1
            while j < len(s) and s[j] != '"':
                j += 2 if s[j] == '\\' else 1
            cur += s[i:j + 1]
            i = j + 1
            continue
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
        if c == ',' and depth == 0:
            args.append(cur.strip())
            cur = ''
        else:
            cur += c
        i += 1
    if cur.strip():
        args.append(cur.strip())
    return args


def parse_block(s):
    """Statements of a Rust block body -> nodes: ('call', path, name, args) | ('if', cond, then, else) | ('for', n, body)."""
    nodes, i, n = [], 0, len(s)
    while i < n:
        if s[i].isspace() or s[i] == ';':
            i += 1
            continue
        m = re.match(r'(if|for|while|loop|unsafe|else)\b', s[i:])
        if m and m.group(1) in ('if', 'for', 'while', 'loop', 'unsafe'):
            j, depth = i, 0
            while j < n and not (s[j] == '{' and depth == 0):
                if s[j] in '([':
                    depth += 1
                elif s[j] in ')]':
                    depth -= 1
                j += 1
            head = s[i + len(m.group(1)):j].strip()
            k = match_close(s, j)
            body = parse_block(s[j + 1:k])
            i = k + 1
            if m.group(1) == 'if':
                els = []
                m2 = re.match(r'\s*else\b\s*', s[i:])
                if m2:
                    i += m2.end()
                    if s.startswith('if', i):
                        # else-if chain: parse the rest as one nested statement
                        rest = parse_block_one(s, i)
                        els, i = rest
                    else:
                        k2 = match_close(s, i)
                        els = parse_block(s[i + 1:k2])
                        i = k2 + 1
                nodes.append(('if', head, body, els))
            elif m.group(1) == 'for':
                m3 = re.search(r'in\s+(\d+)\s*\.\.(=?)\s*(\d+)', head)
                cnt = None
                if m3:
                    cnt = int(m3.group(3)) - int(m3.group(1)) + (1 if m3.group(2) else 0)
                nodes.append(('for', cnt, body))
            elif m.group(1) == 'unsafe':
                nodes.extend(body)
            else:
                nodes.append(('for', None, body))
            continue
        if s[i] == '{':
            k = match_close(s, i)
            nodes.extend(parse_block(s[i + 1:k]))
            i = k + 1
            continue
        # plain statement up to ';' at depth 0
        j, depth = i, 0
        while j < n:
            c = s[j]
            if c == '"':
                j += 1
                while j < n and s[j] != '"':
                    j += 2 if s[j] == '\\' else 1
            elif c in '([{':
                depth += 1
            elif c in ')]}':
                depth -= 1
            elif c == ';' and depth == 0:
                break
            j += 1
        stmt = s[i:j].strip()
        i = j + 1
        m = re.match(r'^(?:let\s+\w+\s*=\s*)?((?:[\w]+::)*)(\w+!?)\s*\((.*)\)\s*$', stmt, re.S)
        if m and not stmt.startswith('let '):
            nodes.append(('call', m.group(1), m.group(2), split_args(m.group(3))))
    return nodes


def parse_block_one(s, i):
    """Parse a single `if ... {} [else ...]` statement starting at i; return ([node], next index)."""
    j, depth = i, 0
    while j < len(s) and not (s[j] == '{' and depth == 0):
        if s[j] in '([':
            depth += 1
        elif s[j] in ')]':
            depth -= 1
        j += 1
    k = match_close(s, j)
    end = k + 1
    m2 = re.match(r'\s*else\b\s*', s[end:])
    while m2:
        p = end + m2.end()
        if s.startswith('if', p):
            q = p
            depth = 0
            while q < len(s) and not (s[q] == '{' and depth == 0):
                q += 1
            end = match_close(s, q) + 1
        else:
            end = match_close(s, p) + 1
            break
        m2 = re.match(r'\s*else\b\s*', s[end:])
    return parse_block(s[i:end]), end


class Source:
    def __init__(self, dirs):
        self.funcs = {}      # (file, name) -> nodes
        self.byname = {}     # name -> [(file, nodes)]
        self.scripts = []    # (group, script, file, fn)
        self.strings = set()
        for d in dirs:
            for root, _dirs, files in os.walk(d):
                if 'target' in root.split(os.sep):
                    continue
                for f in sorted(files):
                    if f.endswith('.rs'):
                        self.read(os.path.join(root, f))

    def read(self, path):
        text = strip_comments(open(path, encoding='utf-8', errors='replace').read())
        stem = os.path.splitext(os.path.basename(path))[0]
        self.strings |= set(re.findall(r'"([A-Za-z0-9_.]+)"', text))
        for m in re.finditer(r'\bfn\s+(\w+)\s*(?:<[^>]*>)?\s*\(', text):
            p = match_close(text, m.end() - 1, '(', ')')
            q = p + 1
            while q < len(text) and text[q] not in '{;':
                q += 1
            if q >= len(text) or text[q] == ';':
                continue
            k = match_close(text, q)
            nodes = None
            self.funcs[(path, m.group(1))] = (text, q + 1, k)
            self.byname.setdefault(m.group(1), []).append(path)
        for m in re.finditer(r'\bacmd\(\s*"(\w+)"\s*,\s*(\w+)', text):
            agents = [a for a in re.finditer(r'Agent::new\(\s*"(\w+)"\s*\)', text[:m.start()])]
            fn_start = max((f.start() for f in re.finditer(r'\bfn\s+\w+', text[:m.start()])), default=0)
            agents = [a for a in agents if a.start() > fn_start]
            group = agents[-1].group(1) if agents else 'file:' + stem
            self.scripts.append((group, m.group(1), path, m.group(2)))

    def nodes(self, path, name):
        v = self.funcs.get((path, name))
        if v is None:
            for p in self.byname.get(name, []):
                v = self.funcs[(p, name)]
                path = p
                break
        if v is None:
            return None
        if isinstance(v, tuple):
            text, a, b = v
            v = parse_block(text[a:b])
            self.funcs[(path, name)] = v
        return v


# ----------------------------------------------------------------------------------------------------------------
# script evaluation

def num(a):
    a = a.strip()
    m = re.match(r'^Some\((.*)\)$', a)
    if m:
        a = m.group(1).strip()
    try:
        if a.lower().startswith('0x'):
            return float(int(a, 16))
        return float(a.replace('_', '').rstrip('f32').rstrip('_') if a.endswith('f32') else a)
    except ValueError:
        return None


def hashname(a):
    m = re.search(r'"([^"]*)"', a)
    return m.group(1).lower() if m else None


def has_timing(nodes):
    for nd in nodes:
        if nd[0] == 'call' and nd[2] in ('frame', 'wait'):
            return True
        if nd[0] == 'if' and (has_timing(nd[2]) or has_timing(nd[3])):
            return True
        if nd[0] == 'for' and has_timing(nd[2]):
            return True
    return False


class Run:
    """One pass over a script in one mode (alt = Turnabout-style alternate mode on/off)."""

    def __init__(self, src, alt, alt_fn):
        self.src, self.alt, self.alt_fn = src, alt, alt_fn
        self.cur = 0.0
        self.events = []          # (trigger, kind, payload, conditional)
        self.cond_hits = []       # ATTACKs inside state-dependent timed branches
        self.flags = set()
        self.cond = 0
        self.depth = 0

    def emit(self, kind, payload=None):
        self.events.append((self.cur, kind, payload, self.cond > 0))

    def walk(self, nodes, path):
        for nd in nodes:
            if nd[0] == 'if':
                self.branch(nd, path)
            elif nd[0] == 'for':
                cnt, body = nd[1], nd[2]
                if not has_timing(body):
                    self.walk(body, path)
                    continue
                self.flags.add('loop')
                reps = cnt if cnt is not None and cnt <= 40 else 3
                if cnt is None or cnt > 40:
                    self.flags.add('loop_truncated')
                for _ in range(reps):
                    self.walk(body, path)
            else:
                self.call(nd, path)

    def branch(self, nd, path):
        cond = re.sub(r'\s+', '', nd[1])
        if re.match(r'^(macros::)?is_excute\(\w+\)$', cond):
            return self.walk(nd[2], path)
        m = re.match(r'^(!?)%s\(\w+\)$' % re.escape(self.alt_fn), cond) if self.alt_fn else None
        if m:
            self.flags.add('alt')
            if (m.group(1) == '!') != self.alt:
                self.walk(nd[2], path)
            else:
                self.walk(nd[3], path)
            return
        if cond == 'true':
            return self.walk(nd[2], path)
        if cond == 'false':
            return self.walk(nd[3], path)
        self.flags.add('conditional')
        if has_timing(nd[2]) or has_timing(nd[3]):
            self.flags.add('branch')
            self.collect(nd[2], nd[1])
            self.collect(nd[3], 'not: ' + nd[1])
            return
        self.cond += 1
        self.walk(nd[2], path)
        self.cond -= 1
        self.collect(nd[3], 'not: ' + nd[1])

    def collect(self, nodes, why):
        for nd in nodes:
            if nd[0] == 'if':
                self.collect(nd[2], why)
                self.collect(nd[3], why)
            elif nd[0] == 'for':
                self.collect(nd[2], why)
            elif nd[2] == 'ATTACK':
                h = attack_args(nd[3])
                if h:
                    self.cond_hits.append(h)

    def call(self, nd, path):
        _t, prefix, name, args = nd
        if name == 'frame' and len(args) == 2:
            v = num(args[1])
            if v is None:
                self.flags.add('nonliteral')
            else:
                self.cur = max(self.cur, v)
        elif name == 'wait' and len(args) == 2:
            v = num(args[1])
            if v is None:
                self.flags.add('nonliteral')
            else:
                self.cur += v
        elif name == 'FT_MOTION_RATE' and len(args) == 2:
            v = num(args[1])
            if v:
                self.emit('rate', 1.0 / v)
        elif name == 'FT_MOTION_RATE_RANGE' and len(args) == 4:
            a, b, n = num(args[1]), num(args[2]), num(args[3])
            if None not in (a, b, n) and n > 0 and b > a:
                self.emit('rate', (b - a) / n)
        elif name == 'set_rate' and 'MotionModule' in prefix:
            v = num(args[-1])
            if v:
                self.emit('rate', v)
        elif name == 'set_frame' and 'MotionModule' in prefix:
            self.flags.add('loop')
        elif name == 'ATTACK':
            h = attack_args(args)
            if h is None:
                self.flags.add('nonliteral')
            else:
                self.emit('attack', h)
        elif name == 'ATTACK_ABS':
            v = [num(a) for a in args[1:8]]
            kind = args[1]
            is_throw = 'KIND_THROW' in kind or kind.strip() == '0'
            self.emit('abs', {'throw': is_throw, 'id': v[1], 'dmg': v[2], 'angle': v[3], 'kbg': v[4], 'fkb': v[5], 'bkb': v[6]})
        elif name == 'ATK_HIT_ABS':
            self.emit('release')
        elif name == 'CATCH':
            v = [num(a) for a in args[3:10]]
            self.emit('catch', {'id': num(args[1]), 'bone': hashname(args[2]), 'size': v[0], 'p': v[1:4],
                                'q': v[4:7] if v[4] is not None else v[1:4]})
        elif name == 'clear_all' and 'AttackModule' in prefix:
            self.emit('clear')
        elif name == 'clear' and 'AttackModule' in prefix:
            self.emit('clear_id', num(args[1]))
        elif (name == 'clear_all' and 'GrabModule' in prefix) or (name == 'grab!' and ('CLEAR_ALL' in args[-1] or args[-1].strip() == '10002')):
            self.emit('grab_clear')
        elif name == 'enable_cancel' and 'CancelModule' in prefix:
            self.emit('cancel')
        elif name == 'set_power_mul_status':
            self.emit('power', num(args[-1]))
        elif name in ('on_flag', 'off_flag') and 'WorkModule' in prefix:
            a = args[-1].strip().lower()
            if 'enable_landing' in a or a == '0x2100000c':
                self.emit('landing_' + name[:-5])
        elif name == 'set_status_all' and 'HitModule' in prefix or name == 'WHOLE_HIT':
            joined = ' '.join(args)
            self.emit('xlu' if ('XLU' in joined or 'INVINCIBLE' in joined) else 'xlu_off')
        elif name == 'generate_article':
            m = re.findall(r'[A-Za-z_][A-Za-z0-9_]*', args[1]) if len(args) > 1 else []
            art = m[-1] if m else 'article'
            art = re.sub(r'^.*GENERATE_ARTICLE_', '', art).lower()
            self.emit('article', art)
        elif name == 'set_catch_only_all':
            self.emit('catch_only')
        elif self.depth < 3 and args and re.match(r'^(agent|fighter|weapon)$', args[0].strip()) \
                and name in self.src.byname and not prefix:
            body = self.src.nodes(path, name)
            if body:
                self.depth += 1
                self.walk(body, path)
                self.depth -= 1


def attack_args(args):
    if len(args) < 16:
        return None
    v = [num(a) for a in args[4:16]]
    hid, bone = num(args[1]), hashname(args[3])
    if hid is None or bone is None or None in v[1:9]:
        return None
    q = v[9:12] if v[9] is not None else v[6:9]
    return {'id': int(hid), 'bone': bone, 'dmg': v[0], 'angle': v[1], 'kbg': v[2], 'fkb': v[3], 'bkb': v[4],
            'size': v[5], 'p': v[6:9], 'q': [q[i] if q[i] is not None else v[6 + i] for i in range(3)]}


class Timeline:
    """Game frame <-> motion frame for one simulated script."""

    def __init__(self, events):
        self.f = [0.0]
        rate, g, out = 1.0, 0, []
        for trig, kind, payload, cond in events:
            while g == 0 or self.f[g] + EPS < trig:
                if g > 4000:
                    break
                g += 1
                self.f.append(self.f[g - 1] + rate)
            out.append((g, trig, kind, payload, cond))
            if kind == 'rate':
                rate = payload
        self.rate, self.events = rate, out

    def at(self, frame):
        """First game frame whose motion frame is >= frame."""
        g = 1
        while True:
            if g >= len(self.f):
                if g > 6000 or self.rate <= 0:
                    return None
                self.f.append(self.f[-1] + self.rate)
            if self.f[g] + EPS >= frame:
                return g
            g += 1

    @property
    def rated(self):
        return any(e[2] == 'rate' for e in self.events)


# ----------------------------------------------------------------------------------------------------------------
# formatting

def fnum(v, places=2):
    if v is None:
        return 'varies'
    s = '%.*f' % (places, v)
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    return s if s not in ('', '-0') else '0'


def span(a, b):
    return str(a) if b <= a else '%d-%d' % (a, b)


def angle_text(a):
    return 'Sakurai' if a == 361 else '%s°' % fnum(a)


def kb_text(h):
    if h['fkb']:
        return '%s fixed' % fnum(h['fkb'])
    return '%s / %s' % (fnum(h['bkb']), fnum(h['kbg']))


def flat(text):
    return {'Active': text, 'Damage': text, 'Angle': text, 'BKB / KBG': text, 'On shield': text, 'ID': '–', 'Hitbox': '–'}


LABELS = [
    (r'^attack_1(\d)$', lambda m: ('Jab %s' % m.group(1), 'Jabs')),
    (r'^attack_100(_start|_end)?$', lambda m: ('Rapid Jab' + {None: '', '_start': ' (Start)', '_end': ' (Finisher)'}[m.group(1)], 'Jabs')),
    (r'^attack_dash$', lambda m: ('Dash Attack', 'Dash Attack')),
    (r'^attack_s3_(s|hi|lw)$', lambda m: ('Forward Tilt' + {'s': '', 'hi': ' (Up)', 'lw': ' (Down)'}[m.group(1)], 'Tilt Attacks')),
    (r'^attack_hi3$', lambda m: ('Up Tilt', 'Tilt Attacks')),
    (r'^attack_lw3$', lambda m: ('Down Tilt', 'Tilt Attacks')),
    (r'^attack_s4_(s|hi|lw)$', lambda m: ('Forward Smash' + {'s': '', 'hi': ' (Up)', 'lw': ' (Down)'}[m.group(1)], 'Smash Attacks')),
    (r'^attack_(s|hi|lw)4_hold$', lambda m: ({'s': 'Forward', 'hi': 'Up', 'lw': 'Down'}[m.group(1)] + ' Smash (Charge)', 'Smash Attacks')),
    (r'^attack_hi4$', lambda m: ('Up Smash', 'Smash Attacks')),
    (r'^attack_lw4$', lambda m: ('Down Smash', 'Smash Attacks')),
    (r'^attack_air_(n|f|b|hi|lw)(\d?)$', lambda m: ({'n': 'Neutral', 'f': 'Forward', 'b': 'Back', 'hi': 'Up', 'lw': 'Down'}[m.group(1)] + ' Air' + (' ' + m.group(2) if m.group(2) else ''), 'Aerial Attacks')),
    (r'^catch$', lambda m: ('Grab', 'Grabs')),
    (r'^catch_dash$', lambda m: ('Dash Grab', 'Grabs')),
    (r'^catch_turn$', lambda m: ('Pivot Grab', 'Grabs')),
    (r'^catch_attack$', lambda m: ('Pummel', 'Grabs')),
    (r'^catch_(\w+)$', lambda m: ('Grab (%s)' % m.group(1).title(), 'Grabs')),
    (r'^throw_(f|b|hi|lw)$', lambda m: ({'f': 'Forward', 'b': 'Back', 'hi': 'Up', 'lw': 'Down'}[m.group(1)] + ' Throw', 'Throws')),
    (r'^cliff_attack', lambda m: ('Ledge Attack', 'Defensive')),
    (r'^cliff_escape', lambda m: ('Ledge Roll', 'Defensive')),
    (r'^down_attack_(u|d)$', lambda m: ('Get-Up Attack (%s)' % {'u': 'Face Up', 'd': 'Face Down'}[m.group(1)], 'Defensive')),
    (r'^slip_attack$', lambda m: ('Trip Attack', 'Defensive')),
    (r'^escape$', lambda m: ('Spot Dodge', 'Defensive')),
    (r'^escape_f$', lambda m: ('Forward Roll', 'Defensive')),
    (r'^escape_b$', lambda m: ('Back Roll', 'Defensive')),
    (r'^escape_air', lambda m: ('Air Dodge', 'Defensive')),
    (r'^special_(air_)?(n|s|hi|lw)(?:_(\w+))?$', lambda m: ({'n': 'Neutral', 's': 'Forward', 'hi': 'Up', 'lw': 'Down'}[m.group(2)] + ' Special' + variant(m.group(1), m.group(3)), 'Special Attacks')),
    (r'^special_(\w+)$', lambda m: ('Special (%s)' % m.group(1).replace('_', ' ').title(), 'Special Attacks')),
    (r'^appeal_(hi|s|lw)', lambda m: ({'hi': 'Up', 's': 'Side', 'lw': 'Down'}[m.group(1)] + ' Taunt', 'Other')),
    (r'^final_(air_)?(\w+)$', lambda m: ('Final Smash' + variant(m.group(1), m.group(2)), 'Other')),
    (r'^final', lambda m: ('Final Smash', 'Other')),
]


def variant(air, rest):
    out = ' \u2014 ' + rest.replace('_', ' ') if rest else ''
    return out + (' (air)' if air else '')


MOVES = [
    (r'^attack_1\d|^attack_100', 'Jab'), (r'^attack_hi3', 'Up Tilt'), (r'^attack_lw3', 'Down Tilt'), (r'^attack_s3', 'Forward Tilt'),
    (r'^attack_dash$', 'Dash Attack'), (r'^attack_hi4', 'Up Smash'), (r'^attack_lw4', 'Down Smash'), (r'^attack_s4', 'Forward Smash'),
    (r'^attack_air_n', 'Neutral Air'), (r'^attack_air_f', 'Forward Air'), (r'^attack_air_b', 'Back Air'),
    (r'^attack_air_hi', 'Up Air'), (r'^attack_air_lw', 'Down Air'),
    (r'^special_(air_)?n(_|$)', 'Neutral Special'), (r'^special_(air_)?s(_|$)', 'Forward Special'),
    (r'^special_(air_)?hi(_|$)', 'Up Special'), (r'^special_(air_)?lw(_|$)', 'Down Special'),
    (r'^catch_attack$', 'Pummel'), (r'^catch(_|$)', 'Grab'),
    (r'^throw_f$', 'Forward Throw'), (r'^throw_b$', 'Back Throw'), (r'^throw_hi$', 'Up Throw'), (r'^throw_lw$', 'Down Throw'),
]


def move_for(kind, overrides):
    """The guide move a motion belongs to (from the motion kind, i.e. the input that plays it), or None."""
    if kind in overrides:
        return overrides[kind]
    for pat, move in MOVES:
        if re.match(pat, kind):
            return move
    return None


def label_for(kind, overrides):
    if kind in overrides:
        return tuple(overrides[kind])
    base = kind
    suffix = ''
    m = re.match(r'^(.*)_turnabout$', kind)
    if m:
        base, suffix = m.group(1), ' (Turnabout)'
    for pat, fn in LABELS:
        m = re.match(pat, base)
        if m:
            lab, cat = fn(m)
            return lab + suffix, cat
    return kind.replace('_', ' ').title(), 'Other'


def _nu_drive():
    out, moves = {}, {}
    names = {'n': 'neutral', 'f': 'forward', 'b': 'back', 'd': 'down', 'an': 'air, neutral', 'au': 'air, up', 'al': 'air, down'}
    for k, word in names.items():
        out['nu_drive_' + k] = ('Neutral Special — Sword Summoner (%s)' % word, 'Special Attacks')
        out['nu_drive_' + k + 'd'] = ('Neutral Special — Sword Summoner (%s, follow-up)' % word, 'Special Attacks')
        moves['nu_drive_' + k] = moves['nu_drive_' + k + 'd'] = 'Neutral Special'
    return out, moves


_NU_LABELS, _NU_MOVES = _nu_drive()

# Hand-written names for motions the generic tables cannot name or place. Keys are motion kinds.
#   labels:   kind -> (label, category)
#   moves:    kind -> guide move (None = belongs to no single move); everything else is placed by MOVES
#   articles: script group -> article name; article_parts: script (without game_) -> what that script is
PROFILES = {
    'phoenix-wright': {
        'alt_fn': 'is_turnabout', 'alt_name': 'Turnabout',
        'alt_only': ('attack_hi3_turnabout', 'attack_lw3_turnabout', 'attack_air_b2', 'attack_air_lw2'),
        'labels': {
            'attack_air_f2': ('Forward Air — second swing', 'Aerial Attacks'),
            'attack_air_b2': ('Back Air (Turnabout)', 'Aerial Attacks'),
            'attack_air_lw2': ('Down Air (Turnabout)', 'Aerial Attacks'),
            'special_n': ('Neutral Special — Objection!', 'Special Attacks'),
            'special_air_n': ('Neutral Special — Objection! (air)', 'Special Attacks'),
            'special_n_hold_it': ('Neutral Special — Hold It!', 'Special Attacks'),
            'special_air_n_hold_it': ('Neutral Special — Hold It! (air)', 'Special Attacks'),
            'special_s_throw': ('Forward Special — Evidence (toss)', 'Special Attacks'),
            'special_s_present': ('Forward Special — Evidence (present)', 'Special Attacks'),
            'special_hi': ('Up Special', 'Special Attacks'),
            'special_air_hi': ('Up Special (air)', 'Special Attacks'),
            'special_hi_fall': ('Up Special — fall', 'Special Attacks'),
            'special_lw': ('Down Special — Investigate (collect evidence)', 'Special Attacks'),
            'special_lw_counter': ('Down Special — Counter (Turnabout only)', 'Special Attacks'),
            'special_lw_counter_hit': ('Down Special — Counter attack', 'Special Attacks'),
            'special_air_lw_counter_hit': ('Down Special — Counter attack (air)', 'Special Attacks'),
            'special_mayoi_shield': ('Maya assist — shield', 'Special Attacks'),
            'special_mayoi_attack': ('Maya assist — attack', 'Special Attacks'),
            'special_mayoi_gun': ('Forward Special — Maya assist: gun (Turnabout only)', 'Special Attacks'),
            'catch_pull': ('Grab — pull in', 'Grabs'),
            'visual_scene01': ('Final Smash — cutscene 1', 'Other'),
            'visual_scene02': ('Final Smash — cutscene 2', 'Other'),
            'visual_scene03': ('Final Smash — cutscene 3', 'Other'),
            'entry_r': ('Entrance', 'Other'),
        },
        # Maya's shield and attack come from an attack-button command, not from one special; the gun is the
        # forward special input during Turnabout.
        'moves': {'special_mayoi_shield': None, 'special_mayoi_attack': None, 'special_mayoi_gun': 'Forward Special'},
        'articles': {'desk': 'Desk', 'evidenceget': 'Evidence in hand', 'evidenceshot': 'Thrown evidence', 'mayoi': 'Maya',
                     'missile': 'Missile', 'paperwork': 'Paperwork'},
        'article_parts': {
            'attacklw4_fall_desk': 'Down Smash, falling desk', 'throw_evidence': 'toss', 'shot_phone': 'phone',
            'shot_document': 'document', 'shot_vase': 'vase', 'shot_knife': 'knife', 'shot_photo': 'photo', 'shot_watch': 'watch',
            'shot_mayaplush': 'Maya plush', 'explode_document': 'document explosion', 'explode_mayaplush': 'Maya plush explosion',
            'specialmayoishield_loop': 'shield', 'specialmayoi_attack': 'attack', 'specialmayoi_attack_super': 'super attack',
            'specialmayoi_gun1': 'gun shot 1', 'specialmayoi_gun2': 'gun shot 2', 'specialmayoi_gun3': 'gun shot 3',
            'mayoi_shield_counter': 'shield counter', 'appeallw_mayoi': 'down taunt', 'throwf_missile': 'Forward Throw',
            'throwb_missile': 'Back Throw', 'attacks3_paperwork': 'Forward Tilt', 'attacks3lw_paperwork': 'Forward Tilt (down)',
            'attackhi4_paperwork': 'Up Smash', 'downattackd_paperwork': 'Get-Up Attack (face down)'},
    },
    'nu-13': {
        'labels': dict(_NU_LABELS, **{
            'attack_s4_s': ('Forward Smash — startup', 'Smash Attacks'),
            'attack_s4_hold': ('Forward Smash — charge', 'Smash Attacks'),
            'nu_s4_release': ('Forward Smash', 'Smash Attacks'),
            'attack_hi4': ('Up Smash — startup', 'Smash Attacks'),
            'nu_hi4_release': ('Up Smash', 'Smash Attacks'),
            'attack_lw4': ('Down Smash — startup', 'Smash Attacks'),
            'nu_lw4_strike': ('Down Smash', 'Smash Attacks'),
            'nu_spike_chaser': ('Ledge Attack — Spike Chaser variant', 'Defensive'),
            'special_hi_start': ('Up Special', 'Special Attacks'),
            'special_air_hi_start': ('Up Special (air)', 'Special Attacks'),
            'special_air_lw_start': ('Down Special (air)', 'Special Attacks'),
            'catch_wait': ('Grab — hold', 'Grabs'),
        }),
        'moves': dict(_NU_MOVES, nu_s4_release='Forward Smash', nu_hi4_release='Up Smash', nu_lw4_strike='Down Smash'),
        'articles': {'nu_c4': 'Sickle Storm disc'},
        'article_parts': {'storm': 'flight'},
    },
    'bomberman': {
        'labels': {
            'special_n_shoot': ('Neutral Special — Charge Shot (release)', 'Special Attacks'),
            'special_air_n_shoot': ('Neutral Special — Charge Shot (release, air)', 'Special Attacks'),
            'special_s_start': ('Forward Special — Dash Grab (startup)', 'Special Attacks'),
            'special_air_s_start': ('Forward Special — Dash Grab (startup, air)', 'Special Attacks'),
            'special_s_dash': ('Forward Special — Dash Grab (dash)', 'Special Attacks'),
            'special_air_s_dash': ('Forward Special — Dash Grab (dash, air)', 'Special Attacks'),
            'special_s_end': ('Forward Special — Dash Grab (blast after the carry)', 'Special Attacks'),
            'special_hi_loop': ('Up Special — Blast Jump (rise)', 'Special Attacks'),
            'special_air_hi_loop': ('Up Special — Blast Jump (rise, air)', 'Special Attacks'),
            'special_lw': ('Down Special — Bomb (place)', 'Special Attacks'),
            'special_air_lw': ('Down Special — Bomb (place, air)', 'Special Attacks'),
            'special_lw_failure': ('Down Special — Bomb (detonate)', 'Special Attacks'),
            'special_air_lw_failure': ('Down Special — Bomb (detonate, air)', 'Special Attacks'),
            'final_start': ('Final Smash', 'Other'),
            'final_air_start': ('Final Smash (air)', 'Other'),
        },
        'articles': {'pacman_firehydrant': 'Bomb'},
        'article_parts': {'fly': 'contact hit while thrown', 'fall': 'contact hit while falling', 'down': 'contact hit on the ground'},
        'notes': ['Neutral Special release damage is set at runtime: 6 plus up to 10 by charge (6 to 16); shown as "varies".',
                  'The bomb\'s explosion is not in the bomb scripts read here (they hold only its 1-damage contact hit), so it is not listed.'],
    },
}

CORE = ['attack_11', 'attack_12', 'attack_13', 'attack_dash', 'attack_s3_s', 'attack_s3_hi', 'attack_s3_lw', 'attack_hi3',
        'attack_lw3', 'attack_s4_s', 'attack_s4_hi', 'attack_s4_lw', 'attack_s4_hold', 'attack_hi4', 'attack_hi4_hold',
        'attack_lw4', 'attack_lw4_hold', 'attack_air_n', 'attack_air_f', 'attack_air_b', 'attack_air_hi', 'attack_air_lw',
        'catch', 'catch_dash', 'catch_turn', 'catch_attack', 'throw_f', 'throw_b', 'throw_hi', 'throw_lw',
        'cliff_attack_quick', 'down_attack_u', 'down_attack_d', 'slip_attack', 'escape', 'escape_f', 'escape_b', 'escape_air']

ORDER = ['Jabs', 'Tilt Attacks', 'Dash Attack', 'Smash Attacks', 'Aerial Attacks', 'Special Attacks', 'Grabs', 'Throws',
         'Defensive', 'Other']


# ----------------------------------------------------------------------------------------------------------------
# balance + params

def read_balance(path, kind, slot):
    out = {'move': {}, 'tmove': {}, 'param': {}, 'endlag': {}, 'recover': None, 'trecover': None}
    if not path or kind is None:
        return out
    for line in open(path, encoding='utf-8'):
        f = line.split('#')[0].split()
        if len(f) < 5 or f[1] != kind or not (int(f[2]) <= slot <= int(f[3])):
            continue
        if f[0] in ('move', 'tmove') and len(f) == 9:
            out[f[0]].setdefault(f[4], tuple(float(x) for x in f[5:9]))
        elif f[0] == 'param' and len(f) >= 7:
            out['param'].setdefault(f[4], (float(f[5]), float(f[6])))
        elif f[0] == 'endlag' and len(f) >= 6:
            out['endlag'].setdefault(f[4], float(f[5]))
        elif f[0] in ('recover', 'trecover') and len(f) >= 8:
            out[f[0]] = f[4:8]
    return out


ATTRS = [
    ('Weight & Size', [('Weight', 'weight'), ('Shield Radius', 'shield_radius')]),
    ('Ground Movement', [('Walk Speed', 'walk_speed_max'), ('Walk Accel (mul)', 'walk_accel_mul'), ('Walk Accel (add)', 'walk_accel_add'),
                         ('Initial Dash', 'dash_speed'), ('Run Speed', 'run_speed_max'), ('Run Accel (mul)', 'run_accel_mul'),
                         ('Run Accel (add)', 'run_accel_add'), ('Traction', 'ground_brake')]),
    ('Jumps', [('Jumpsquat', 'jump_squat_frame'), ('Jump Initial Y', 'jump_initial_y'), ('Full Hop Height', 'jump_y'),
               ('Short Hop Height', 'mini_jump_y'), ('Air Jump Height', 'jump_aerial_y'), ('Jump Count', 'jump_count_max'),
               ('Horizontal Jump Speed', 'jump_speed_x_max')]),
    ('Air Movement', [('Air Speed', 'air_speed_x_stable'), ('Air Accel (add)', 'air_accel_x_add'), ('Air Accel (mul)', 'air_accel_x_mul'),
                      ('Air Friction', 'air_brake_x'), ('Gravity', 'air_accel_y'), ('Fall Speed', 'air_speed_y_stable'),
                      ('Fast Fall Speed', 'dive_speed_y')]),
    ('Landing Lag', [('Nair', 'landing_attack_air_frame_n'), ('Fair', 'landing_attack_air_frame_f'), ('Bair', 'landing_attack_air_frame_b'),
                     ('Uair', 'landing_attack_air_frame_hi'), ('Dair', 'landing_attack_air_frame_lw'),
                     ('Empty Landing', 'landing_frame_light'), ('Heavy Landing', 'landing_frame')]),
]


def read_param_row(path, row):
    """One fighter's row of a fighter_param.prcxml patch -> {param name or hash: value}; the row is found by the
    `<!-- name (...) -->` comment in front of its <struct>."""
    if not path or not row:
        return {}
    text = open(path, encoding='utf-8').read()
    m = re.search(r'<!--\s*%s\b[^>]*-->\s*<struct[^>]*>(.*?)</struct>' % re.escape(row), text, re.S)
    if not m:
        return {}
    vals = {}
    for t, k, v in re.findall(r'<(float|int|bool|sbyte|byte|short|uint)\s+hash="([^"]+)">([^<]*)<', m.group(1)):
        vals[k] = v
    out = {}
    names = [n for _g, items in ATTRS for _l, n in items]
    for n in names:
        for key in (n, '0x%010x' % h40(n)):
            if key in vals:
                out[n] = float(vals[key]) if vals[key] not in ('true', 'false') else vals[key]
    return out


# ----------------------------------------------------------------------------------------------------------------
# record building

def simulate(src, path, fn, alt, alt_fn):
    nodes = src.nodes(path, fn)
    run = Run(src, alt, alt_fn)
    run.walk(nodes or [], path)
    return run, Timeline(run.events)


def build(kind, entry, run, tl, length, rule, landing, alt_label=None):
    """-> (record fields, collision hits, facts)"""
    active, grabs = {}, {}
    hits, grab_rows, col = [], [], []
    absolute, release = [], None
    cancel_g, power, power_g = None, 1.0, 0
    land_on = land_off = None
    xlu, xlu_rows, articles = None, [], []
    catch_only = False
    end_g = tl.at(length) if length else None

    def close(table, key, g, trig, rows, grab):
        st = table.pop(key, None)
        if st is None:
            return
        g0, t0, h, cond = st
        if g > g0 or trig > t0:
            rows.append((g0, max(g, g0 + 1), h, cond))
            col.append({'bone': h['bone'], 'p': h['p'], 'q': h['q'], 'radius': h['size'], 'start': t0, 'end': trig, 'grab': grab})

    for g, trig, ev, payload, cond in tl.events:
        if ev == 'attack':
            close(active, payload['id'], g, trig, hits, False)
            active[payload['id']] = (g, trig, payload, cond)
        elif ev == 'clear':
            for k in list(active):
                close(active, k, g, trig, hits, False)
        elif ev == 'clear_id':
            close(active, int(payload) if payload is not None else None, g, trig, hits, False)
        elif ev == 'catch':
            close(grabs, payload['id'], g, trig, grab_rows, True)
            grabs[payload['id']] = (g, trig, payload, cond)
        elif ev == 'grab_clear':
            for k in list(grabs):
                close(grabs, k, g, trig, grab_rows, True)
        elif ev == 'abs':
            absolute.append(payload)
        elif ev == 'release' and release is None:
            release = g
        elif ev == 'cancel' and cancel_g is None:
            cancel_g = g
        elif ev == 'power' and payload:
            power, power_g = payload, g
        elif ev == 'landing_on' and land_on is None:
            land_on = g
        elif ev == 'landing_off':
            land_off = g
        elif ev == 'xlu':
            xlu = g
        elif ev == 'xlu_off' and xlu is not None:
            xlu_rows.append((xlu, g - 1))
            xlu = None
        elif ev == 'article':
            articles.append((g, payload))
        elif ev == 'catch_only':
            catch_only = True
    open_ended = bool(active or grabs)
    last_g = end_g or (max([e[0] for e in tl.events] + [1]) + 1)
    last_t = length or (max([e[1] for e in tl.events] + [1]) + 1)
    for k in list(active):
        close(active, k, last_g, last_t, hits, False)
    for k in list(grabs):
        close(grabs, k, last_g, last_t, grab_rows, True)

    dmul, kmul, badd, fadd = rule or (1.0, 1.0, 0.0, 0.0)
    rows, groups = [], {}
    for g0, g1, h, cond in hits:
        mul = power if g1 > power_g else 1.0
        sensor = h['dmg'] is not None and not (h['dmg'] or h['kbg'] or h['bkb'] or h['fkb'])
        dmg = None if h['dmg'] is None else h['dmg'] * mul * dmul
        hh = dict(h, kbg=round(h['kbg'] * kmul), bkb=max(0, h['bkb'] + badd))
        key = (g0, g1, fnum(dmg), h['angle'], kb_text(hh), cond, sensor)
        groups.setdefault(key, []).append(h)
    for key in sorted(groups, key=lambda k: (k[0], min(h['id'] for h in groups[k]))):
        g0, g1, dmg, ang, kb, cond, sensor = key
        hs = sorted(groups[key], key=lambda h: h['id'])
        bones = []
        for h in hs:
            if h['bone'] not in bones:
                bones.append(h['bone'])
        box = ', '.join(bones)
        if sensor:
            box += ' (0-damage contact sensor)'
        if cond:
            box += ' (conditional)'
        if catch_only:
            box += ' (hits the grabbed fighter only)'
        rows.append({'Active': span(g0, g1 - 1), 'Damage': dmg, 'Angle': angle_text(ang), 'BKB / KBG': kb,
                     'On shield': '', 'ID': ', '.join(str(h['id']) for h in hs), 'Hitbox': box})
    seen = set()
    for h in run.cond_hits:
        hh = dict(h, kbg=round(h['kbg'] * kmul), bkb=max(0, h['bkb'] + badd))
        key = (fnum(None if h['dmg'] is None else h['dmg'] * power * dmul), h['angle'], kb_text(hh), h['bone'], h['id'])
        if key in seen:
            continue
        seen.add(key)
        rows.append({'Active': 'state-dependent', 'Damage': key[0], 'Angle': angle_text(h['angle']), 'BKB / KBG': key[2],
                     'On shield': '', 'ID': str(h['id']), 'Hitbox': h['bone'] + ' (conditional)'})
    grouped = {}
    for g0, g1, h, cond in grab_rows:
        grouped.setdefault((g0, g1), []).append(h)
    for (g0, g1), hs in sorted(grouped.items()):
        rows.append({'Active': span(g0, g1 - 1), 'Damage': '–', 'Angle': '–', 'BKB / KBG': '– / –', 'On shield': '–',
                     'ID': ', '.join(str(int(h['id'])) for h in hs), 'Hitbox': 'grab'})
    is_throw = release is not None and any(a['throw'] for a in absolute)
    if is_throw:
        for a in absolute:
            hh = dict(a, kbg=round(a['kbg'] * kmul), bkb=max(0, a['bkb'] + badd))
            if a['throw']:
                rows.append({'Active': str(release), 'Damage': fnum(a['dmg'] * dmul), 'Angle': angle_text(a['angle']), 'BKB / KBG': kb_text(hh),
                             'On shield': '–', 'ID': fnum(a['id']), 'Hitbox': 'throw (release)'})
            else:
                rows.append({'Active': span(1, release - 1), 'Damage': fnum(a['dmg']), 'Angle': angle_text(a['angle']), 'BKB / KBG': kb_text(a),
                             'On shield': '–', 'ID': fnum(a['id']), 'Hitbox': 'bystander collateral'})
    for a, b in xlu_rows:
        rows.append(flat('intangible %d–%d' % (a, b)))
    if not rows:
        if articles:
            rows.append(flat('spawns ' + ', '.join(dict.fromkeys(a for _g, a in articles))))
        else:
            rows.append(flat(NOHIT))

    starts = [g0 for g0, _g1, h, _c in hits if h['dmg'] is None or h['dmg'] or h['kbg'] or h['bkb'] or h['fkb']] + [g0 for g0, *_r in grab_rows]
    startup = str(release) if is_throw else (str(min(starts)) if starts else '–')

    cands = []
    if cancel_g:
        cands.append(cancel_g)
    c = entry['cancel']
    if c:
        v = tl.at(c + (fadd if fadd < 0 else 0))
        if v:
            cands.append(v)
    faf_src = 'cancel'
    if cancel_g and 'loop' in run.flags:
        cands = [cancel_g]
    if cands and end_g and min(cands) > end_g and not entry['loop']:
        cands, faf_src = [end_g], 'length'
    if cands:
        faf = str(min(cands))
    elif entry['loop']:
        faf, faf_src = '–', 'loop'
    elif end_g:
        faf, faf_src = str(end_g), 'length'
    else:
        faf, faf_src = '', 'unknown'

    rec_landing, autocancel = '–', ''
    if kind.startswith('attack_air_'):
        rec_landing = landing if landing is not None else ''
        if land_on:
            parts = []
            if land_on > 1:
                parts.append(span(1, land_on - 1))
            if land_off:
                parts.append('%d–' % land_off)
            autocancel = ', '.join(parts)
    facts = {'open_ended': open_ended, 'articles': articles, 'faf_src': faf_src, 'has_fighter_hits': bool(hits or grab_rows),
             'release': release}
    return {'startup': startup, 'faf': faf, 'landing': rec_landing, 'autocancel': autocancel, 'hits': rows}, col, facts


def collision_entry(run, col, facts):
    flags = run.flags
    if 'nonliteral' in flags:
        return {'supported': False, 'reason': 'Script uses nonliteral geometry or timing'}
    if 'loop' in flags or 'branch' in flags:
        return {'supported': False, 'reason': 'Looped or branching move script'}
    if 'conditional' in flags and (col or run.cond_hits):
        return {'supported': False, 'reason': 'Conditional game state affects this script'}
    if not col:
        return {'supported': False, 'reason': 'No fighter hitboxes in this script', 'hits': []}
    return {'supported': True, 'reason': '', 'hits': [
        {'bone': c['bone'], 'p': [float(x) for x in c['p']], 'q': [float(x) for x in c['q']], 'radius': float(c['radius']),
         'start': float(c['start']), 'end': float(c['end']), 'grab': c['grab']} for c in col]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--slug', required=True)
    ap.add_argument('--source', action='append', required=True, help='Rust source dir (repeatable)')
    ap.add_argument('--motion-list', required=True, help='motion_list.yml or motion_list.bin of the body')
    ap.add_argument('--anim-dir', help='folder of the body .nuanmb files (frame counts)')
    ap.add_argument('--manifest', help='rig-assets/manifest.js')
    ap.add_argument('--labels', help='optional ParamLabels.csv to name hashes in a .bin motion list')
    ap.add_argument('--balance', help='slot_balance.txt')
    ap.add_argument('--balance-kind')
    ap.add_argument('--balance-slot', type=int)
    ap.add_argument('--fighter-param', help='fighter_param.prcxml patch holding this fighter\'s row')
    ap.add_argument('--param-row', help='row name in the patch\'s comments')
    ap.add_argument('--extra-notes', help='text file appended to the notes')
    ap.add_argument('--out', required=True, help='output data folder (frames/ and collisions/ are created in it)')
    a = ap.parse_args()

    profile = PROFILES.get(a.slug, {})
    alt_fn, alt_name = profile.get('alt_fn'), profile.get('alt_name', 'alternate mode')
    src = Source(a.source)

    manifest = {}
    if a.manifest:
        text = open(a.manifest, encoding='utf-8').read()
        manifest = json.JSONDecoder().raw_decode(text[text.index('=') + 1:])[0].get(a.slug, {})
    man_motions = manifest.get('motions', {})

    if a.motion_list.endswith('.bin'):
        names = {}
        if a.labels:
            for line in open(a.labels, encoding='utf-8', errors='replace'):
                p = line.strip().split(',')
                if len(p) >= 2:
                    try:
                        names[int(p[0], 16)] = p[1]
                    except ValueError:
                        pass
        for s in src.strings:
            names[h40(s)] = s
        for _g, s, _p, _f in src.scripts:
            names[h40(s)] = s
        if a.anim_dir:
            for f in os.listdir(a.anim_dir):
                names[h40(f)] = f
        for v in man_motions.values():
            f = os.path.basename(v.get('path', ''))
            names[h40(f)] = f
        mlist = read_motion_list_bin(a.motion_list, names)
    else:
        mlist = read_motion_list_yml(a.motion_list)

    def length_of(anim):
        if a.anim_dir:
            v = anim_frames(os.path.join(a.anim_dir, anim))
            if v:
                return v
        k = anim_key(anim)
        return man_motions.get(k, {}).get('frames')

    # which registered scripts belong to the body (the groups most of whose game scripts the motion list names)
    games = {e['game'] for e in mlist}
    groups = {}
    for group, script, path, fn in src.scripts:
        if script.startswith('game_'):
            groups.setdefault(group, []).append((script, path, fn))
    body, other = {}, []
    for group, items in groups.items():
        hit = sum(1 for s, _p, _f in items if s in games)
        if hit * 2 > len(items):
            for s, p, f in items:
                if s in games:
                    body.setdefault(s, (p, f))
                else:
                    other.append((group, s, p, f))
        else:
            other.extend((group, s, p, f) for s, p, f in items)

    balance = read_balance(a.balance, a.balance_kind, a.balance_slot)
    params = read_param_row(a.fighter_param, a.param_row)
    for name, (mul, add) in balance['param'].items():
        if name in params and isinstance(params[name], float):
            params[name] = params[name] * mul + add

    aliases = manifest.get('aliases', {})
    back = {'attacks3s': 'attacks3', 'attacks4s': 'attacks4'}   # record ids use the guide's names for these two clips

    def norm(k):
        return back.get(k, k)

    bound = [e for e in mlist if e['game'] in body and e['anims']]
    natural = {}
    for e in mlist:
        if not e['anims']:
            continue
        k = anim_key(e['anims'][0])
        if k in man_motions and norm(e['kind'].replace('_', '')) == norm(k):
            natural[k] = e['kind']
    claimed, ids = {}, {}
    for e in bound:
        k = anim_key(e['anims'][0])
        if natural.get(k) == e['kind']:
            ids[e['kind']] = (norm(k), k)
        elif k in man_motions and k not in natural and k not in claimed:
            claimed[k] = e['kind']
            ids[e['kind']] = (norm(k), k)
        else:
            ids[e['kind']] = (e['kind'].replace('_', ''), None)

    records, collisions, notes, rank = [], {}, [], {}
    rated, conditional, looped, lengths, open_end, alt_variants, unknown_faf, spawns = [], [], [], [], [], [], [], []
    landing_names = {'n': 'landing_attack_air_frame_n', 'f': 'landing_attack_air_frame_f', 'b': 'landing_attack_air_frame_b',
                     'hi': 'landing_attack_air_frame_hi', 'lw': 'landing_attack_air_frame_lw'}
    used_rules = {}
    for e in bound:
        kind = e['kind']
        path, fn = body[e['game']]
        rid, clip = ids[kind]
        label, cat = label_for(kind, profile.get('labels', {}))
        length = length_of(e['anims'][0])
        landing = None
        m = re.match(r'^attack_air_(n|f|b|hi|lw)', kind)
        if m and landing_names[m.group(1)] in params:
            landing = fnum(params[landing_names[m.group(1)]], 0)
        variants = [(False, rid, label, balance['move'].get(kind))]
        if kind in profile.get('alt_only', ()):
            variants = [(True, rid, label, balance['tmove'].get(kind) if balance['tmove'] else balance['move'].get(kind))]
        elif alt_fn:
            trule = balance['tmove'].get(kind) if balance['tmove'] else balance['move'].get(kind)
            variants.append((True, rid + alt_name.lower(), '%s (%s)' % (label, alt_name), trule))
        base = None
        for alt, vid, vlabel, rule in variants:
            run, tl = simulate(src, path, fn, alt, alt_fn)
            fields, col, facts = build(kind, e, run, tl, length, rule, landing)
            only = len(variants) == 1
            if alt and not only:
                if 'alt' not in run.flags or (fields == base):
                    continue
                alt_variants.append(label)
            else:
                base = fields
                if clip:
                    collisions[clip] = collision_entry(run, col, facts)
            alt = alt and not only
            if rule and rule != (1.0, 1.0, 0.0, 0.0):
                used_rules[(kind, alt)] = rule
            rec = dict({'id': vid, 'label': vlabel, 'category': cat, 'source': 'finalmix'}, **fields)
            move = move_for(kind, profile.get('moves', {}))
            if move:
                rec['move'] = move
            records.append(rec)
            rank[vid] = (CORE.index(kind) if kind in CORE else len(CORE), len(records))
            if not alt:
                if tl.rated:
                    rated.append(label)
                if 'conditional' in run.flags or run.cond_hits:
                    conditional.append(label)
                if 'loop' in run.flags:
                    looped.append(label)
                if facts['faf_src'] == 'length':
                    lengths.append(label)
                if facts['faf_src'] == 'unknown':
                    unknown_faf.append(label)
                if facts['open_ended']:
                    open_end.append(label)
                if facts['articles']:
                    spawns.append('%s (%s)' % (label, ', '.join('%s on frame %d' % (n, g) for g, n in facts['articles'])))

    # scripts of spawned articles and other agents: their own timeline, counted from the article's script start
    seen = set()
    for group, script, path, fn in other:
        if (script, fn) in seen:
            continue
        seen.add((script, fn))
        variants = [(False, '')] + ([(True, ' (%s)' % alt_name)] if alt_fn else [])
        base = None
        owner = group[5:] if group.startswith('file:') else group
        for alt, suffix in variants:
            run, tl = simulate(src, path, fn, alt, alt_fn)
            entry = {'cancel': 0, 'loop': True}
            fields, _col, facts = build('article', entry, run, tl, None, None, None)
            if not facts['has_fighter_hits'] and not run.cond_hits:
                continue
            if alt and ('alt' not in run.flags or fields == base):
                continue
            if not alt:
                base = fields
            fields['faf'] = '–'
            for h in fields['hits']:
                if facts['open_ended'] and h['Active'] not in ('state-dependent',):
                    h['Hitbox'] += ' (lasts until the article ends)' if '-' not in h['Active'] or True else ''
            name = script[5:]
            records.append(dict({'id': ('article' + owner + name + ('alt' if alt else '')).replace('_', ''),
                                 'label': '%s (article) \u2014 %s%s' % (
                                     profile.get('articles', {}).get(owner, owner.replace('_', ' ').title()),
                                     profile.get('article_parts', {}).get(name, name.replace('_', ' ')), suffix),
                                 'category': 'Other',
                                 'source': 'finalmix'}, **fields))
    records.sort(key=lambda r: (ORDER.index(r['category']), rank.get(r['id'], (999, 0))))

    # motions the fighter has but whose game script is not in this source
    have = {e['kind'] for e in bound}
    listed = {e['kind']: e for e in mlist}
    missing = [k for k in CORE if k not in have and k in listed]
    absent = [k for k in CORE if k not in listed]

    out = []
    out.append('Derived from the fighter\'s smashline ACMD scripts and its motion list by tools/acmd_frames.py. '
               'Frames are game frames; a hitbox created on script frame N is first active on the game frame the motion reaches N, '
               'and a clear on frame C makes C-1 the last active frame.')
    if rated:
        out.append('Motion-rate changes are folded in (frames shown are real game frames, not animation frames): ' + ', '.join(rated) + '.')
    out.append('FAF is the first game frame the motion list\'s cancel frame (or the script\'s own cancel) is reached.')
    if lengths:
        out.append('No cancel frame is set for these, so FAF is the animation length: ' + ', '.join(lengths) + '.')
    if unknown_faf:
        out.append('FAF unknown (no cancel frame and no animation length found): ' + ', '.join(unknown_faf) + '.')
    if used_rules:
        bits = []
        for (kind, alt), (d, k, b, f) in sorted(used_rules.items()):
            ch = []
            if d != 1:
                ch.append('damage x%s' % fnum(d))
            if k != 1:
                ch.append('KBG x%s' % fnum(k))
            if b:
                ch.append('BKB %+d' % b)
            if f:
                ch.append('FAF %+d' % f)
            bits.append('%s%s: %s' % (kind, ' [%s]' % alt_name if alt else '', ', '.join(ch)))
        out.append('Final Mix balance multipliers (slot_balance.txt) are applied; the values shown are the shipped ones. '
                   'They scale the fighter\'s own hitboxes only, not hits owned by spawned articles; a negative FAF value is taken off the '
                   'motion\'s cancel frame in animation frames. Rows applied: ' + '; '.join(bits) + '.')
    elif a.balance:
        out.append('slot_balance.txt has no move rows that change this fighter\'s scripted moves.')
    if balance['param']:
        out.append('Balance param rows applied to the attributes: ' + ', '.join('%s x%s %+g' % (n, fnum(m), ad) for n, (m, ad) in balance['param'].items()) + '.')
    for key in ('recover', 'trecover'):
        if balance[key]:
            r = balance[key]
            out.append('Recovery limit%s (slot_balance.txt): rise x%s, drift x%s, max %s frames, helpless %s.'
                       % (' in %s' % alt_name if key == 'trecover' else '', r[0], r[1], r[2] if r[2] != '0' else 'unlimited', 'forced' if r[3] == '1' else 'unchanged'))
    if alt_fn and alt_variants:
        out.append('%s variants are listed as separate records where the script changes in %s (speed, damage multiplier, hitboxes or cancel frame): %s. '
                   'set_power_mul_status multipliers in those scripts are folded into the damage shown. Hitbox overlays show the standard mode.'
                   % (alt_name, alt_name, ', '.join(dict.fromkeys(alt_variants))))
    if conditional:
        out.append('Parts of these scripts depend on game state the generator cannot evaluate (hit confirmation, facing, button holds); '
                   'such hits are marked conditional or state-dependent: ' + ', '.join(dict.fromkeys(conditional)) + '.')
    if looped:
        out.append('Looping scripts were unrolled for the timing shown: ' + ', '.join(dict.fromkeys(looped)) + '.')
    if open_end:
        out.append('The script never clears these hitboxes; they are shown lasting to the end of the animation: ' + ', '.join(dict.fromkeys(open_end)) + '.')
    if spawns:
        out.append('Moves that spawn articles: ' + '; '.join(spawns) + '. Article hitboxes are listed as separate "Article" records, '
                   'timed from the article\'s own script start, not from the move\'s first frame.')
    if missing:
        out.append('No Rust game script for these motions; the mod uses the base fighter\'s own script unchanged, so no values are given: '
                   + ', '.join(missing) + '.')
    if absent:
        out.append('Not in this fighter\'s motion list: ' + ', '.join(absent) + '.')
    out.append('Shield advantage is not computed. Landing lag comes from the fighter\'s param row where one was readable; '
               'autocancel windows come from the script\'s landing-lag flag.')
    out.extend(profile.get('notes', []))
    seen_labels = {}
    for r in records:
        if r['label'] in seen_labels:
            sys.stderr.write('duplicate label %r: %s, %s\n' % (r['label'], seen_labels[r['label']], r['id']))
            r['label'] += ' [%s]' % r['id']
        seen_labels[r['label']] = r['id']
    if a.extra_notes:
        out.append(open(a.extra_notes, encoding='utf-8').read().strip())

    attributes = []
    for group, items in ATTRS:
        vals = [[lab, fnum(params[n], 3)] for lab, n in items if isinstance(params.get(n), float)]
        if vals:
            attributes.append({'group': group, 'values': vals})

    os.makedirs(os.path.join(a.out, 'frames'), exist_ok=True)
    os.makedirs(os.path.join(a.out, 'collisions'), exist_ok=True)
    doc = {'records': records, 'notes': ' '.join(out)}
    if attributes:
        doc['attributes'] = attributes
    json.dump(doc, open(os.path.join(a.out, 'frames', a.slug + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(collisions, open(os.path.join(a.out, 'collisions', a.slug + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    sup = sum(1 for c in collisions.values() if c['supported'])
    print('%s: %d records, %d overlays (%d supported)' % (a.slug, len(records), len(collisions), sup))


if __name__ == '__main__':
    main()
