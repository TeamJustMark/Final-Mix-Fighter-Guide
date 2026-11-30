#!/usr/bin/env python3
"""nro_acmd_extract.py: move data out of a compiled smashline moveset plugin (plugin.nro), with no source code.

How it works
  The plugin is loaded into the Unicorn CPU emulator (aarch64) with every import stubbed. Its `main` (and the
  arcropolis callback it registers) is run so the plugin itself reports its script table through
  smashline_install_acmd_script[_costume]; each "game" script function is then run once against a fake agent.
  The stubs record what the script asks the game to do: sv_animcmd::frame / wait, the L2CValue arguments pushed for
  sv_animcmd::ATTACK / CATCH / ATTACK_ABS / FT_MOTION_RATE ..., and lua_bind calls such as AttackModule::clear_all,
  MotionModule::set_rate, WorkModule::on_flag. Nothing is pattern-matched from disassembly: the values are the ones
  the compiled code really passes. motion_list.bin gives motion -> game script and the cancel frame (FAF).

FAF
  motion_list.bin's cancel frame is an animation frame; it is converted to a game frame through the script's
  motion-rate changes (motion frame 1 on game frame 1, FT_MOTION_RATE(r) = rate 1/r), then the balance rules' faf add
  and endlag rows are applied. With --faf validated the result is checked against the measured table. The table can
  be older than the pack's current motion list (cancel frames edited later) and balance rules, so --orig-motion-list
  and --orig-balance name them as they were then: the check uses those, without endlag rows; the output uses the
  shipped ones. Where the check still
  misses by more than a frame the measured FAF is written, moved by the shipped-minus-original difference.

Limits
  - A script runs once with every game query answering 0 / false and is_excute true, so only that path is seen:
    charge levels, held-button branches, mode flags and hit-dependent branches are not explored.
  - Hitboxes set from status code (Rust status scripts, opff) or from the base fighter's own scripts are not seen;
    weapon (article) scripts are not listed (dump shows them).
  - A hitbox still on when the script ends is closed at the motion's cancel frame when known, else marked open ("+").

Usage (needs `pip install unicorn`)
  nro_acmd_extract.py dump <plugin.nro> [script ...]          raw event log of the named game scripts (all: no names)
  nro_acmd_extract.py validate <plugin.nro> <rust src dir>    compare with the plugin's own Rust source (ground truth)
  nro_acmd_extract.py extract <mod folder> --fighter <dir> --slug <slug> [--kind <base kind> --slot <costume>]
        [--balance slot_balance.txt] [--measured slot_movedata.json --table <kind@a-b>] [--manifest manifest.js]
        [--frames out.json] [--collisions out.json] [--faf validated --orig-motion-list <motion_list.bin> --orig-balance <txt>]
  <mod folder> holds plugin.nro and fighter/<dir>/motion/body/cNN/motion_list.bin. With --balance the shipped
  per-slot rules (move: damage mul, kbg mul, bkb add, faf add; endlag; landing param rows) are applied to the script
  values. --measured adds landing lag (not in scripts) from the CPU bot's measured table, which already includes
  the landing-lag rules.
"""
import argparse, glob, json, math, os, re, struct, sys, zlib

BASE, STUB, HEAP, STACK, FAKE, SENT = 0x8000000, 0x60000000, 0x70000000, 0x7f000000, 0x50000000, 0x6ff00000
ENABLE_LANDING = 0x2100000C          # FIGHTER_STATUS_ATTACK_AIR_FLAG_ENABLE_LANDING
GRAB_CLEAR_ALL, GRAB_CLEAR = 0x2712, 0x2711


def hash40(s):
    return zlib.crc32(s.encode()) | (len(s) << 32)


# ---------------------------------------------------------------- NRO
class NRO:
    def __init__(s, path):
        d = s.d = open(path, 'rb').read()
        if d[0x10:0x14] != b'NRO0':
            raise ValueError('not an NRO: ' + path)
        s.size = struct.unpack_from('<I', d, 0x18)[0]
        s.text, s.ro, s.data = (struct.unpack_from('<II', d, o) for o in (0x20, 0x28, 0x30))
        s.bss = struct.unpack_from('<I', d, 0x38)[0]
        mod = struct.unpack_from('<I', d, 4)[0]
        dyn = mod + struct.unpack_from('<i', d, mod + 4)[0]
        s.dyn = {}
        while True:
            t, v = struct.unpack_from('<QQ', d, dyn)
            dyn += 16
            if t == 0:
                break
            s.dyn.setdefault(t, v)
        st, sy = s.dyn[5], s.dyn[6]
        s.syms = []
        for i in range((st - sy) // 24 if st > sy else 0):
            nm, info, _o, shn, val, _sz = struct.unpack_from('<IBBHQQ', d, sy + 24 * i)
            e = d.index(b'\0', st + nm)
            s.syms.append((d[st + nm:e].decode('latin1'), shn, val))
        s.relocs = []
        for tab, szk in ((7, 8), (23, 2)):
            if tab in s.dyn:
                for i in range(s.dyn[szk] // 24):
                    off, info, add = struct.unpack_from('<QQq', d, s.dyn[tab] + 24 * i)
                    s.relocs.append((off, info & 0xffffffff, info >> 32, add))


# ---------------------------------------------------------------- emulator
class Emu:
    def __init__(s, path):
        from unicorn import Uc, UcError, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
        import unicorn.arm64_const as A
        s.A, s.UcError = A, UcError
        n = s.n = NRO(path)
        mu = s.mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        mu.mem_map(BASE, (n.size + n.bss + 0x1fff) & ~0xfff)
        mu.mem_write(BASE, n.d[:n.size])
        for a, z in ((STUB, 0x100000), (HEAP, 0x4000000), (STACK - 0x400000, 0x400000), (FAKE, 0x1000000), (SENT, 0x1000)):
            mu.mem_map(a, z)
        mu.mem_write(STUB, b'\xc0\x03\x5f\xd6' * (0x100000 // 4))      # every stub is `ret`
        mu.mem_write(SENT, b'\xc0\x03\x5f\xd6' * 4)
        s.stubs, s.stubname, s.heap, s.tls = {}, {}, HEAP, {}
        for off, typ, sym, add in n.relocs:
            if typ == 1027:
                mu.mem_write(BASE + off, struct.pack('<Q', BASE + add))
            elif typ in (257, 1025, 1026):
                nm, shn, val = n.syms[sym]
                mu.mem_write(BASE + off, struct.pack('<Q', (BASE + val if shn else s.stub(nm)) + add))
        s.exports = {x[0]: BASE + x[2] for x in n.syms if x[1] and x[0]}
        mu.hook_add(UC_HOOK_CODE, s.on_stub, begin=STUB, end=STUB + 0x100000)
        mu.hook_add(UC_HOOK_MEM_UNMAPPED, s.on_unmapped)
        mu.reg_write(A.UC_ARM64_REG_CPACR_EL1, 0x300000)
        mu.reg_write(A.UC_ARM64_REG_TPIDRRO_EL0, FAKE + 0x800000)
        mu.reg_write(A.UC_ARM64_REG_TPIDR_EL0, FAKE + 0x800000)
        s.log, s.lua, s.fake_next, s.installs, s.callbacks, s.msgs = [], [], FAKE + 0x10000, [], [], []
        s.answers, s.lines = {}, []

    def stub(s, nm):
        if nm not in s.stubs:
            a = STUB + 4 * len(s.stubs)
            s.stubs[nm], s.stubname[a] = a, nm
        return s.stubs[nm]

    def on_unmapped(s, mu, access, addr, size, value, ud):
        try:
            mu.mem_map(addr & ~0xfff, 0x1000)
        except s.UcError:
            return False
        return True

    def alloc(s, n, align=16):
        s.heap = (s.heap + align - 1) & ~(align - 1)
        a = s.heap
        s.heap += max(n, 1)
        if s.heap > HEAP + 0x3f00000:
            s.heap = HEAP + 0x2000000          # scripts leak little; wrap instead of running out
        return a

    def x(s, i):
        return s.mu.reg_read(s.A.UC_ARM64_REG_X0 + i)

    def f(s, i):
        return struct.unpack('<f', struct.pack('<I', s.mu.reg_read(s.A.UC_ARM64_REG_S0 + i) & 0xffffffff))[0]

    def cstr(s, a, n=None):
        if n is not None:
            return bytes(s.mu.mem_read(a, n)).decode('latin1')
        b = bytes(s.mu.mem_read(a, 256))
        return b[:b.index(0)].decode('latin1')

    def rd_val(s, a):                       # L2CValue: type u32 @0, payload @8
        t, = struct.unpack('<I', s.mu.mem_read(a, 4))
        raw = bytes(s.mu.mem_read(a + 8, 8))
        if t == 0:
            return None
        if t == 1:
            return bool(raw[0])
        if t == 2:
            return struct.unpack('<q', raw)[0]
        if t == 3:
            return ('f', struct.unpack('<f', raw[:4])[0])
        if t == 7:
            return ('h', struct.unpack('<Q', raw)[0])
        return ('t%d' % t, struct.unpack('<Q', raw)[0])

    def wr_val(s, a, t, raw):
        s.mu.mem_write(a, struct.pack('<IIQ', t, 0, raw & (2 ** 64 - 1)))

    def on_stub(s, mu, addr, size, ud):
        A, X, ret = s.A, s.x, 0
        nm = s.stubname.get(addr, '?')
        if nm == 'malloc':
            ret = s.alloc(X(0))
        elif nm == 'calloc':
            ret = s.alloc(X(0) * X(1))
            mu.mem_write(ret, b'\0' * (X(0) * X(1)))
        elif nm == 'posix_memalign':
            mu.mem_write(X(0), struct.pack('<Q', s.alloc(X(2), max(X(1), 16))))
        elif nm == 'realloc':
            ret = s.alloc(X(1))
            if X(0):
                mu.mem_write(ret, bytes(mu.mem_read(X(0), X(1))))
        elif nm in ('memcpy', 'memmove'):
            if X(2):
                mu.mem_write(X(0), bytes(mu.mem_read(X(1), X(2))))
            ret = X(0)
        elif nm == 'memset':
            if X(2):
                mu.mem_write(X(0), bytes([X(1) & 0xff]) * X(2))
            ret = X(0)
        elif nm == 'memcmp':
            a, b = bytes(mu.mem_read(X(0), X(2))), bytes(mu.mem_read(X(1), X(2)))
            ret = (a > b) - (a < b)
        elif nm == 'strlen':
            ret = len(s.cstr(X(0)))
        elif nm == 'pthread_key_create':
            k = len(s.tls) + 1
            s.tls[k] = 0
            mu.mem_write(X(0), struct.pack('<I', k))
        elif nm == 'pthread_setspecific':
            s.tls[X(0) & 0xffffffff] = X(1)
        elif nm == 'pthread_getspecific':
            ret = s.tls.get(X(0) & 0xffffffff, 0)
        elif nm == 'getRegionAddress':
            ret = 0x100000000
        elif nm == 'skyline_tcp_send_raw':
            s.msgs.append(s.cstr(X(0), min(X(1), 300)))
        elif nm == 'abort':
            s.log.append(('!abort',))
            mu.emu_stop()
            return
        elif nm == '_ZN2nn2ro12LookupSymbolEPmPKc':           # smashline's API is looked up by name at run time
            mu.mem_write(X(0), struct.pack('<Q', s.stub('dyn:' + s.cstr(X(1)))))
        elif nm.startswith('dyn:smashline_install_acmd_script'):
            s.installs.append((nm[4:],) + tuple(X(i) for i in range(8)))
        elif nm.startswith('dyn:smashline_install_line_callback'):
            s.lines.append(X(4) if nm.endswith('_costume') else X(2))
        elif nm.startswith('arcrop_register_event_callback'):
            s.callbacks.append((X(0), X(1)))
        elif 'GetEntryType' in nm:                            # dependency / costume-marker checks: say "it is there"
            p = s.cstr(X(1))
            mu.mem_write(X(0), struct.pack('<I', 1 if '.' in p.rsplit('/', 1)[-1] else 0))
        elif nm.startswith('_ZN2nn2fs8OpenFile'):
            p = s.cstr(X(1))
            if p.startswith('rom:/skyline/plugins') or p.endswith('.marker'):
                mu.mem_write(X(0), struct.pack('<Q', 0x1234))
            else:
                ret = 0x202
        elif nm.endswith('L2CAgent15clear_lua_stackEv'):
            s.lua = []
        elif nm.endswith('L2CAgent14push_lua_stackERKNS_8L2CValueE'):
            s.lua.append(s.rd_val(X(1)))
        elif nm.endswith('L2CAgent13pop_lua_stackEi'):        # is_excute and other queries: answer `true`
            s.wr_val(mu.reg_read(A.UC_ARM64_REG_X8), 1, 1)
            ret = X(0)
        elif 'L2CValueC1E' in nm or 'L2CValueC2E' in nm:
            k, a = nm.split('L2CValueC')[1][2:], X(0)
            ret = a
            if k == 'i':
                v = X(1) & 0xffffffff
                s.wr_val(a, 2, v - 2 ** 32 if v >= 2 ** 31 else v)
            elif k in ('m', 'l', 'j', 'x', 'y'):
                s.wr_val(a, 2, X(1))
            elif k == 'f':
                mu.mem_write(a, struct.pack('<IIfI', 3, 0, s.f(0), 0))
            elif k == 'b':
                s.wr_val(a, 1, X(1) & 1)
            elif k == 'N3phx6Hash40E':
                s.wr_val(a, 7, X(1))
            elif k == 'RKS0_':
                mu.mem_write(a, bytes(mu.mem_read(X(1), 16)))
            elif k == 'v':
                s.wr_val(a, 0, 0)
            else:
                s.wr_val(a, 4, X(1))
        elif nm.endswith('L2CValue7as_boolEv'):
            ret = 1
        elif nm.endswith('L2CValue10as_integerEv'):
            ret = struct.unpack('<Q', mu.mem_read(X(0) + 8, 8))[0]
        elif nm.endswith('L2CValue9as_numberEv'):
            mu.reg_write(A.UC_ARM64_REG_S0, struct.unpack('<I', mu.mem_read(X(0) + 8, 4))[0])
            return
        elif nm.endswith('P9lua_Statef') or nm.endswith('EP9lua_State'):
            parts = re.findall(r'(\d+)([A-Za-z_]\w*)', nm[3:])
            name = nm
            m = re.match(r'_ZN3app(\d+)', nm)
            if m:
                p = m.end() + int(m.group(1))
                m2 = re.match(r'(\d+)', nm[p:])
                name = nm[p + m2.end(): p + m2.end() + int(m2.group(1))]
                ns = nm[m.end(): m.end() + int(m.group(1))]
                if ns != 'sv_animcmd':
                    name = ns + '::' + name
            if nm.endswith('P9lua_Statef'):
                s.log.append((name, s.f(0)))
            else:
                s.log.append((name, list(s.lua)))
                s.lua = []
        elif 'lua_bind' in nm:
            m = re.search(r'lua_bind(\d+)', nm)
            name = nm[m.end(): m.end() + int(m.group(1))].replace('_impl', '')
            s.log.append(('@' + name, [X(1), X(2), X(3)], [s.f(0), s.f(1)]))
            ans = s.answers.get(name)          # optional canned answers for game queries (probe mode)
            if isinstance(ans, float):
                mu.reg_write(A.UC_ARM64_REG_S0, struct.unpack('<I', struct.pack('<f', ans))[0])
                return
            if ans is not None:
                ret = ans
        if len(s.log) > 20000:
            mu.emu_stop()
        mu.reg_write(A.UC_ARM64_REG_X0, ret & (2 ** 64 - 1))

    def call(s, addr, args=(), limit=20_000_000):
        mu, A = s.mu, s.A
        for i, a in enumerate(args):
            mu.reg_write(A.UC_ARM64_REG_X0 + i, a)
        mu.reg_write(A.UC_ARM64_REG_SP, STACK - 0x10000)
        mu.reg_write(A.UC_ARM64_REG_X30, SENT)
        try:
            mu.emu_start(addr, SENT, count=limit)
        except s.UcError as e:
            s.log.append(('!err', str(e)))
        return mu.reg_read(A.UC_ARM64_REG_PC) == SENT

    def run_script(s, fn):
        a = s.fake_next                       # fake L2CAgentBase: every pointer field leads to zeroed memory
        s.fake_next += 0x10000
        if s.fake_next > FAKE + 0x7f0000:
            s.fake_next = FAKE + 0x10000
        s.mu.mem_write(a, b'\0' * 0x10000)
        for off in range(8, 0x80, 8):
            s.mu.mem_write(a + off, struct.pack('<Q', a + 0x1000 + off * 0x100))
        s.log, s.lua = [], []
        ok = s.call(fn, (a,))
        return ok, s.log

    def load_scripts(s):
        """[(agent hash, script hash, category, function)] as the plugin registers them."""
        if 'main' not in s.exports:
            raise ValueError('plugin has no main')
        s.call(s.exports['main'])
        for ev, cb in list(s.callbacks):
            s.call(cb, (ev,))
        out = []
        for i in s.installs:
            out.append((i[1], i[4], i[5], i[7]) if i[0].endswith('_costume') else (i[1], i[2], i[3], i[5]))
        return out

    def find_names(s, hashes, extra=()):
        """hash40 -> string, for strings found in the plugin image (or in `extra`)."""
        out = {hash40(x): x for x in extra if hash40(x) in hashes}
        d = bytes(s.n.d)
        bylen = {}
        for h in hashes:
            if h not in out:
                bylen.setdefault(h >> 32, set()).add(h & 0xffffffff)
        lo, hi = s.n.ro[0], s.n.data[0] + s.n.data[1]
        for L, want in bylen.items():
            if not 2 <= L <= 64:
                continue
            for p in range(lo, hi - L):
                if 0x30 <= d[p] <= 0x7a and zlib.crc32(d[p:p + L]) in want:
                    out[zlib.crc32(d[p:p + L]) | (L << 32)] = d[p:p + L].decode('latin1')
        return out


# ---------------------------------------------------------------- motion_list.bin
def motion_list(path):
    d = open(path, 'rb').read()
    cnt = struct.unpack_from('<Q', d, 16)[0]
    p, out = 24, []
    for _ in range(cnt):
        kind, game, flags, _blend, n, size = struct.unpack_from('<QQHBBI', d, p)
        p += 24
        anims = struct.unpack_from('<%dQ' % n, d, p)
        p = (p + 9 * n + 3) & ~3
        extra = d[p + 8 * (size // 8): p + 8 * (size // 8) + 4] if size % 8 == 4 else None
        p += size
        out.append({'kind': kind, 'game': game, 'anims': anims, 'cancel': extra[2] if extra else 0})
    return out


MOTIONS = ['attack_11', 'attack_12', 'attack_13', 'attack_100', 'attack_100_start', 'attack_100_end', 'attack_dash',
           'attack_s3_s', 'attack_s3_hi', 'attack_s3_lw', 'attack_s3_s2', 'attack_s3_s3', 'attack_hi3', 'attack_lw3',
           'attack_s4_s', 'attack_s4_hi', 'attack_s4_lw', 'attack_s4_s2', 'attack_s4_s3', 'attack_hi4', 'attack_lw4',
           'attack_air_n', 'attack_air_f', 'attack_air_b', 'attack_air_hi', 'attack_air_lw',
           'landing_air_n', 'landing_air_f', 'landing_air_b', 'landing_air_hi', 'landing_air_lw',
           'catch', 'catch_dash', 'catch_turn', 'catch_attack', 'throw_f', 'throw_b', 'throw_hi', 'throw_lw',
           'special_n', 'special_s', 'special_hi', 'special_lw', 'special_air_n', 'special_air_s', 'special_air_hi',
           'special_air_lw', 'cliff_attack', 'down_attack_u', 'down_attack_d', 'slip_attack']
LABELS = {'attack11': 'Jab 1', 'attack12': 'Jab 2', 'attack13': 'Jab 3', 'attack100': 'Rapid Jab',
          'attack100start': 'Rapid Jab Start', 'attack100end': 'Rapid Jab Finisher', 'attackdash': 'Dash Attack',
          'attacks3': 'Forward Tilt', 'attacks3s': 'Forward Tilt', 'attacks3hi': 'Forward Tilt (Up)',
          'attacks3lw': 'Forward Tilt (Down)', 'attackhi3': 'Up Tilt', 'attacklw3': 'Down Tilt',
          'attacks4': 'Forward Smash', 'attacks4s': 'Forward Smash', 'attacks4hi': 'Forward Smash (Up)',
          'attacks4lw': 'Forward Smash (Down)', 'attackhi4': 'Up Smash', 'attacklw4': 'Down Smash',
          'attackairn': 'Neutral Air', 'attackairf': 'Forward Air', 'attackairb': 'Back Air', 'attackairhi': 'Up Air',
          'attackairlw': 'Down Air', 'catch': 'Grab', 'catchdash': 'Dash Grab', 'catchturn': 'Pivot Grab',
          'catchattack': 'Pummel', 'throwf': 'Forward Throw', 'throwb': 'Back Throw', 'throwhi': 'Up Throw',
          'throwlw': 'Down Throw', 'specialn': 'Neutral Special', 'specials': 'Side Special', 'specialhi': 'Up Special',
          'speciallw': 'Down Special', 'specialairn': 'Neutral Special (Air)', 'specialairs': 'Side Special (Air)',
          'specialairhi': 'Up Special (Air)', 'specialairlw': 'Down Special (Air)', 'cliffattack': 'Ledge Attack',
          'downattacku': 'Get-up Attack (Face Up)', 'downattackd': 'Get-up Attack (Face Down)',
          'slipattack': 'Trip Attack'}
WORDS = [('specialair', 'Special (Air) '), ('special', 'Special '), ('attackair', 'Aerial '), ('landingair', 'Landing Aerial '),
         ('attack', 'Attack '), ('throw', 'Throw '), ('catch', 'Grab ')]
DIRS = {'n': 'Neutral', 's': 'Side', 'hi': 'Up', 'lw': 'Down', 'f': 'Forward', 'b': 'Back'}


def label_of(mid):
    if mid in LABELS:
        return LABELS[mid]
    for pre, word in WORDS:
        if mid.startswith(pre):
            rest = mid[len(pre):]
            for d in ('hi', 'lw', 'n', 's', 'f', 'b'):
                if rest.startswith(d) and pre in ('specialair', 'special'):
                    tail = rest[len(d):]
                    base = '%s Special%s' % (DIRS[d], ' (Air)' if pre == 'specialair' else '')
                    return base + (': ' + tail if tail else '')
            return (word + rest).strip()
    return mid


def category_of(mid):
    if re.match(r'attack1(1|2|3|00)', mid):
        return 'Jabs'
    if mid == 'attackdash':
        return 'Dash Attack'
    if re.match(r'attack(s|hi|lw)3', mid):
        return 'Tilt Attacks'
    if re.match(r'attack(s|hi|lw)4', mid):
        return 'Smash Attacks'
    if mid.startswith('attackair') or mid.startswith('landingair'):
        return 'Aerial Attacks'
    if mid.startswith('special'):
        return 'Special Attacks'
    if mid.startswith('catch'):
        return 'Grabs'
    if mid.startswith('throw'):
        return 'Throws'
    return 'Other'


# ---------------------------------------------------------------- script log -> timeline
def val(v):
    return v[1] if isinstance(v, tuple) else v


class Timeline:
    """Animation frame <-> game frame under the script's motion-rate changes. frame(f) runs on game frame f at rate 1."""

    def __init__(s):
        s.anim, s.real, s.rate, s.marks = 1.0, 1.0, 1.0, [(1.0, 1.0, 1.0)]

    def to(s, f):
        if f > s.anim:
            s.real += (f - s.anim) * s.rate
            s.anim = f

    def set_rate(s, r):
        if r > 0:
            s.rate = r
            s.marks.append((s.anim, s.real, r))

    def real_of(s, anim):
        a0, r0, rate = s.marks[0]
        for m in s.marks:
            if m[0] <= anim:
                a0, r0, rate = m
        return r0 + (anim - a0) * rate


def game_frame(x):
    return int(math.ceil(x - 1e-4))


def interpret(log, looping=False):
    """-> dict(hits=[...], grabs=[...], throws=[...], flags, cancel, notes, tl). Frames are animation frames (float)."""
    tl = Timeline()
    live, grabs_live, hits, grabs, throws, notes = {}, {}, [], [], [], set()
    landing, cancel, articles, release = [], None, 0, None
    first_attack, repeats = None, False

    def close(table, out, key, end):
        h = table.pop(key)
        h['end'] = end
        if h['end'] > h['start']:
            out.append(h)

    for ev in log:
        name = ev[0]
        if name in ('frame', 'execute'):
            tl.to(ev[1])
        elif name == 'wait':
            tl.to(tl.anim + ev[1])
        elif name == 'FT_MOTION_RATE':
            tl.set_rate(float(val(ev[1][0])))
        elif name == 'FT_MOTION_RATE_RANGE' or name == 'FT_DESIRED_RATE':
            notes.add(name)
        elif name == '@MotionModule__set_rate':
            if ev[2][0] > 0:
                tl.set_rate(1.0 / ev[2][0])
        elif name in ('ATTACK', 'ATTACK_IGNORE_THROW') and len(ev[1]) >= 16:
            a = [val(v) for v in ev[1]]
            hid = a[0]
            if looping:                         # a script that never returns: keep its first cycle only
                if first_attack is None:
                    first_attack = (a, tl.anim)
                elif a == first_attack[0] and tl.anim > first_attack[1]:
                    repeats = True
                    for k in list(live):
                        close(live, hits, k, tl.anim)
                    break
            if hid in live:
                close(live, hits, hid, tl.anim)
            p = [a[9], a[10], a[11]]
            q = p if a[12] is None else [a[12], a[13], a[14]]
            live[hid] = {'id': hid, 'part': a[1], 'bone': a[2], 'damage': a[3], 'angle': a[4], 'kbg': a[5], 'fkb': a[6],
                         'bkb': a[7], 'size': a[8], 'p': p, 'q': q, 'start': tl.anim}
        elif name == '@AttackModule__clear_all':
            for hid in list(live):
                close(live, hits, hid, tl.anim)
        elif name == '@AttackModule__clear':
            if (ev[1][0] & 0xffffffff) in live:
                close(live, hits, ev[1][0] & 0xffffffff, tl.anim)
        elif name == 'CATCH' and len(ev[1]) >= 7:
            a = [val(v) for v in ev[1]]
            if a[0] in grabs_live:
                close(grabs_live, grabs, a[0], tl.anim)
            p = [a[3], a[4], a[5]]
            q = p if len(a) < 9 or a[6] is None else [a[6], a[7], a[8]]
            grabs_live[a[0]] = {'id': a[0], 'bone': a[1], 'size': a[2], 'p': p, 'q': q, 'start': tl.anim}
        elif name == 'sv_module_access::grab':
            cmd = val(ev[1][0]) if ev[1] else None
            if cmd == GRAB_CLEAR_ALL:
                for g in list(grabs_live):
                    close(grabs_live, grabs, g, tl.anim)
            elif cmd == GRAB_CLEAR and len(ev[1]) > 1 and val(ev[1][1]) in grabs_live:
                close(grabs_live, grabs, val(ev[1][1]), tl.anim)
        elif name == '@GrabModule__clear_all' or name == '@GrabModule__clear':
            for g in list(grabs_live):
                close(grabs_live, grabs, g, tl.anim)
        elif name == 'ATTACK_ABS' and len(ev[1]) >= 8:
            a = [val(v) for v in ev[1]]
            throws.append({'kind': a[0], 'id': a[1], 'damage': a[2], 'angle': a[3], 'kbg': a[4], 'fkb': a[5], 'bkb': a[6],
                           'frame': tl.anim})
        elif name == 'ATK_HIT_ABS':
            release = tl.anim
        elif name in ('@WorkModule__on_flag', '@WorkModule__off_flag') and (ev[1][0] & 0xffffffff) == ENABLE_LANDING:
            landing.append((name.endswith('on_flag'), tl.anim))
        elif name == '@CancelModule__enable_cancel' and cancel is None:
            cancel = tl.anim
        elif name == '@ArticleModule__generate_article' or name == '@ArticleModule__generate_article_enable':
            articles += 1
        elif name in ('!err', '!abort'):
            notes.add('script did not run to its end')
    open_ids = set(live) | {('g', g) for g in grabs_live}
    for hid in list(live):
        h = live.pop(hid)
        h['end'] = None
        hits.append(h)
    for g in list(grabs_live):
        h = grabs_live.pop(g)
        h['end'] = None
        grabs.append(h)
    return {'hits': hits, 'grabs': grabs, 'throws': throws, 'landing': landing, 'cancel': cancel, 'articles': articles,
            'release': release, 'notes': notes, 'tl': tl, 'open': bool(open_ids), 'repeats': repeats}


# ---------------------------------------------------------------- balance rules
def load_balance(path, kind, slot):
    moves, endlag, params = {}, {}, {}
    if not path or kind is None:
        return moves, endlag, params
    for line in open(path, encoding='utf8'):
        w = line.split('#')[0].split()
        if len(w) < 5 or w[1] != kind or not int(w[2]) <= slot <= int(w[3]):
            continue
        if w[0] == 'move' and len(w) >= 9:
            moves.setdefault(hash40(w[4]), (w[4], float(w[5]), float(w[6]), int(float(w[7])), float(w[8])))
        elif w[0] == 'endlag':
            endlag.setdefault(w[4], float(w[5]))
        elif w[0] == 'param' and len(w) >= 7:
            params.setdefault(w[4], (float(w[5]), float(w[6])))
    return moves, endlag, params


def num(x):
    x = round(float(x), 2)
    return '%g' % x


def angle_text(a):
    return 'Sakurai' if int(a) == 361 else '%d°' % int(a)


def span(a, b):
    return '%d' % a if b is None or b <= a else '%d-%d' % (a, b)


# ---------------------------------------------------------------- extract
def bone_names(mod, fighter):
    names = set('top hip waist bust head neck trans rot throw have haver havel shoulderl shoulderr arml armr handl handr '
                'legl legr kneel kneer footl footr toel toer clavicler claviclel'.split())
    for f in glob.glob(os.path.join(glob.escape(mod), 'fighter', fighter, 'model', 'body', '*', 'model.nusktb')):
        for m in re.finditer(rb'[A-Za-z_][A-Za-z0-9_]{1,40}', open(f, 'rb').read()):
            names.add(m.group().decode().lower())
        break
    return names


def extract(args):
    mod = args.mod
    e = Emu(os.path.join(mod, 'plugin.nro'))
    ins = e.load_scripts()
    if not ins:
        sys.exit('no scripts registered by the plugin')
    names = e.find_names({i[0] for i in ins} | {i[1] for i in ins})
    game = [i for i in ins if i[2] == 0]          # category 0 = game scripts (names may be compile-time hashes)
    counts = {}
    for i in game:
        counts[i[0]] = counts.get(i[0], 0) + 1
    main_agent = max(counts, key=counts.get)
    scripts = {}
    for ag, sc, cat, fn in game:
        if ag == main_agent:
            scripts.setdefault(sc, fn)          # first registration wins (later ones are other costume sets)
    ml = []
    lists = sorted(glob.glob(os.path.join(glob.escape(mod), 'fighter', args.fighter, 'motion', 'body', '*', 'motion_list.bin')))
    lists.sort(key=lambda f: os.path.basename(os.path.dirname(f)) != 'c%02d' % (args.slot if args.slot is not None else -1))
    if lists:
        ml = motion_list(lists[0])
    known = {hash40(m): m for m in MOTIONS}
    by_script = {}
    for m in ml:
        by_script.setdefault(m['game'], []).append(m)
    bal_moves, bal_endlag, bal_params = load_balance(args.balance, args.kind, args.slot if args.slot is not None else -1)
    measured = {}
    if args.measured and args.table:
        table = json.load(open(args.measured)).get(args.table, [])
        air = {8: 'n', 9: 'f', 10: 'b', 11: 'hi', 12: 'lw'}
        measured = {'attackair' + air[m['input']]: m for m in table if m['input'] in air}
        std = {0: 'attack11', 1: 'attacks3', 2: 'attackhi3', 3: 'attacklw3', 4: 'attackdash', 5: 'attacks4',
               6: 'attackhi4', 7: 'attacklw4', 13: 'specialn', 14: 'specials', 15: 'specialhi', 16: 'speciallw'}
        for m in table:
            if m['input'] in std:
                k = std[m['input']]
                measured[k.replace('special', 'specialair') if m['aerial'] and m['input'] >= 13 else k] = m
    then_moves = None
    if args.orig_balance:
        then_moves = load_balance(args.orig_balance, args.kind, args.slot if args.slot is not None else -1)[0]
    orig_cancel = {}
    if args.orig_motion_list:
        orig_cancel = {m['kind']: m['cancel'] for m in motion_list(args.orig_motion_list)}
    manifest = {}
    if args.manifest:
        t = open(args.manifest, encoding='utf8').read()
        manifest = json.JSONDecoder().raw_decode(t, t.index('{'))[0].get(args.slug, {}).get('motions', {})
    anim_key = {hash40(os.path.basename(v['path']).lower()): k for k, v in manifest.items() if v.get('path')}
    bones = bone_names(mod, args.fighter)
    bone_hash = {}

    records, collisions, stats = [], {}, {'scripts': 0, 'with_hits': 0, 'unknown_bones': set(), 'dropped': [], 'checked': 0, 'before': [0, 0, 0],
                                         'after': [0, 0, 0], 'from_measured': [], 'unverified': 0}
    order = {('game_' + m.replace('_', '')): i for i, m in enumerate(MOTIONS)}
    order.update({'game_attacks3': order['game_attacks3s'], 'game_attacks4': order['game_attacks4s']})
    names = dict(names)
    for sc in scripts:                             # script names that are not in the image as text: name by motion
        if sc in names and names[sc].startswith('game_'):
            continue
        ms = by_script.get(sc, [])
        nm = next((known[m['kind']].replace('_', '') for m in ms if m['kind'] in known), None)
        if nm in ('attacks3s', 'attacks4s'):
            nm = nm[:-1]
        if nm is None:
            nm = next((anim_key[a] for m in ms for a in m['anims'] if a in anim_key), None)
        names[sc] = 'game_' + nm if nm else None
    scripts = {sc: fn for sc, fn in scripts.items() if names[sc]}
    # packs often tag every script name (game_attack11shadow, game_attack11_MMX): find the tag on a jab or aerial script
    tag = ''
    for probe in ('game_attack11', 'game_attackairn', 'game_attackdash', 'game_attackhi3'):
        tags = [names[h][len(probe):] for h in scripts if names[h].startswith(probe) and len(names[h]) > len(probe)]
        if any(names[h] == probe for h in scripts):
            break
        if tags:
            tag = min(tags, key=len)
            break

    def move_id(sname):
        mid = sname[5:]
        for t in (tag, args.fighter.replace('_', '')):
            if t and mid.lower().endswith(t.lower()) and len(mid) > len(t):
                mid = mid[:-len(t)]
                break
        return mid.strip('_').replace('_', '').lower()
    ids, taken = {}, set()
    for sc in scripts:
        mid = move_id(names[sc])
        while mid in taken:
            mid += 'x'
        taken.add(mid)
        ids[sc] = mid
    for sc in sorted(scripts, key=lambda h: (order.get('game_' + ids[h], 999), ids[h])):
        sname = names[sc]
        mid = ids[sc]
        ok, log = e.run_script(scripts[sc])
        stats['scripts'] += 1
        r = interpret(log, looping=not ok)
        if not ok and not r['repeats']:
            stats['dropped'].append('%s (script did not finish)' % mid)
            continue
        if not (r['hits'] or r['grabs'] or r['throws'] or (r['articles'] and mid.startswith('special'))):
            continue
        tl = r['tl']
        motions = by_script.get(sc, [])
        # primary motion: the one named like the script
        prim = None
        for m in motions:
            nm = known.get(m['kind'])
            if nm and nm.replace('_', '') in (mid, mid + 's'):
                prim = m
        prim = prim or (motions[0] if motions else None)
        rule = None
        for m in ([prim] if prim else []) + motions:
            if m['kind'] in bal_moves:
                rule = bal_moves[m['kind']]
                break
        dmul, kmul, badd, fadd = (rule[1], rule[2], rule[3], rule[4]) if rule else (1.0, 1.0, 0, 0.0)
        cancel_anim = (prim['cancel'] if prim and prim['cancel'] else None) or r['cancel']
        pname = known.get(prim['kind']) if prim else None
        lag = bal_endlag.get(pname, bal_endlag.get('*', 0)) if bal_endlag else 0
        if not (r['hits'] or r['grabs'] or r['throws']):
            lag = 0

        fadd_then = fadd
        if then_moves is not None:
            fadd_then = next((then_moves[m['kind']][4] for m in ([prim] if prim else []) + motions
                              if m['kind'] in then_moves), 0.0)

        def faf_of(cancel, with_lag=True, fadd=fadd):
            # the cancel frame is an animation frame: convert through the script's motion-rate changes, then the
            # balance rules (negative faf add = earlier cancel, endlag = later)
            if not cancel:
                return None
            v = game_frame(tl.real_of(float(cancel)))
            if fadd < 0:
                v += int(fadd)
            return v + (int(lag) if with_lag else 0)
        faf = faf_of(cancel_anim)
        # the same value as it stood when the measured table was taken (pack's motion list before later edits, no
        # endlag rows): only used to check the method against the measurement
        old = orig_cancel.get(prim['kind']) if prim else None
        faf_then = faf
        if orig_cancel or then_moves is not None:
            faf_then = faf_of(old if old else cancel_anim, with_lag=False, fadd=fadd_then)
        end_default = float(cancel_anim) if cancel_anim else None
        rows = {}
        for h in r['hits']:
            end = h['end'] if h['end'] is not None else end_default
            a = game_frame(tl.real_of(h['start']))
            b = game_frame(tl.real_of(end)) - 1 if end is not None else None
            active = span(a, b) + ('' if end is not None else '+')
            dmg = h['damage'] * dmul
            kbg = int(round(h['kbg'] * kmul))
            bkb = max(0, int(h['bkb']) + badd)
            kb = ('%s fixed' % num(h['fkb'])) if h['fkb'] else '%s / %s' % (num(bkb), num(kbg))
            bone = bone_hash.get(h['bone'])
            if bone is None:
                bone = next((b_ for b_ in bones if hash40(b_) == h['bone']), None)
                if bone is None:
                    bone = e.find_names({h['bone']}).get(h['bone'])
                bone_hash[h['bone']] = bone or ''
            if not bone:
                stats['unknown_bones'].add(h['bone'])
            key = (a, active, num(dmg), angle_text(h['angle']), kb)
            row = rows.setdefault(key, {'ids': [], 'bones': []})
            if str(h['id']) not in row['ids']:
                row['ids'].append(str(h['id']))
            if bone and bone not in row['bones']:
                row['bones'].append(bone)
        hits_out = [{'Active': k[1], 'Damage': k[2], 'Angle': k[3], 'BKB / KBG': k[4], 'On shield': '',
                     'ID': ', '.join(v['ids']), 'Hitbox': ', '.join(v['bones']) or '–'}
                    for k, v in sorted(rows.items(), key=lambda kv: (kv[0][0], kv[0][1]))]
        for g in r['grabs']:
            end = g['end'] if g['end'] is not None else end_default
            a = game_frame(tl.real_of(g['start']))
            b = game_frame(tl.real_of(end)) - 1 if end is not None else None
            row = {'Active': span(a, b) + ('' if end is not None else '+'), 'Damage': '–', 'Angle': '–',
                   'BKB / KBG': '– / –', 'On shield': '–', 'ID': str(g['id']), 'Hitbox': 'grab'}
            if row not in hits_out:
                hits_out.append(row)
        for t in r['throws']:
            if t['kind'] != 0:
                continue                       # kind 1 is the release-on-break hit, not the throw
            when = r['release']
            kbg = int(round(t['kbg'] * kmul))
            bkb = max(0, int(t['bkb']) + badd)
            hits_out.append({'Active': str(game_frame(tl.real_of(when))) if when is not None else '–', 'Damage': num(t['damage'] * dmul),
                             'Angle': angle_text(t['angle']),
                             'BKB / KBG': ('%s fixed' % num(t['fkb'])) if t['fkb'] else '%s / %s' % (num(bkb), num(kbg)),
                             'On shield': '–', 'ID': str(t['id']), 'Hitbox': 'throw'})
        if not hits_out and r['articles'] and mid.startswith('special'):
            hits_out.append({k: 'spawns a projectile or object' for k in ('Active', 'Damage', 'Angle', 'BKB / KBG', 'On shield')})
            hits_out[-1].update({'ID': '–', 'Hitbox': '–'})
        if not hits_out:
            continue
        stats['with_hits'] += 1
        starts = [game_frame(tl.real_of(h['start'])) for h in r['hits'] + r['grabs']]
        startup = str(min(starts)) if starts else ''
        landing, autocancel = '–', ''
        if mid.startswith('attackair'):
            landing = ''
            if mid in measured:
                land = measured[mid].get('land', 0)        # measured with the landing-lag rules already active
                landing = num(land) if land else ''
            on = [f for flag, f in r['landing'] if flag]
            off = [f for flag, f in r['landing'] if not flag]
            if on and off:
                a, b = game_frame(tl.real_of(on[0])), game_frame(tl.real_of(off[-1]))
                autocancel = ('1-%d, ' % (a - 1) if a > 1 else '') + '%d–' % b
        if args.faf == 'validated':
            # keep a FAF only where the in-game measurement agrees with it (within a frame); drop a move whose first
            # hitbox is not where the measurement saw it (the script is then only one part of the move)
            m = measured.get(mid)
            if m and m.get('windows') and startup and abs(int(startup) - m['windows'][0]['start']) > 1:
                stats['dropped'].append('%s (script %s, measured %d)' % (mid, startup, m['windows'][0]['start']))
                continue
            if m and m.get('faf', 255) < 255:
                stats['checked'] += 1
                if faf is not None:
                    d0, d1 = abs(faf - m['faf']), abs((faf_then if faf_then is not None else faf) - m['faf'])
                    stats['before'][min(d0, 2)] += 1
                    stats['after'][min(d1, 2)] += 1
                    if d1 > 1 and os.environ.get('NRO_ACMD_DEBUG'):
                        print('   miss', mid, 'cancel', cancel_anim, 'then', old, 'rule faf', fadd, 'lag', lag, 'rates',
                              tl.marks[1:], 'script', faf, 'as measured', faf_then, 'measured', m['faf'])
                    if d1 > 1:
                        # the script value does not reproduce the measurement: take the measurement, moved by the
                        # changes shown to have been made since (motion-list cancel edit, endlag row)
                        shift = faf - faf_then if faf_then is not None else 0
                        faf = m['faf'] + shift
                        stats['from_measured'].append(label_of(mid) + (' (%+d since)' % shift if shift else ''))
                else:
                    faf = m['faf']
                    stats['from_measured'].append(label_of(mid))
            elif m and faf is not None:
                stats['unverified'] += 1
        rec = {'id': mid, 'label': label_of(mid) + (' (repeats)' if r['repeats'] else ''), 'category': category_of(mid), 'source': 'finalmix', 'startup': startup,
               'faf': str(faf) if faf else '', 'landing': landing, 'autocancel': autocancel, 'hits': hits_out}
        records.append(rec)
        # overlays: animation frames, bone-relative, only for motions the rig has
        over = []
        for h in r['hits']:
            bone = bone_hash.get(h['bone'])
            end = h['end'] if h['end'] is not None else end_default
            if not bone or end is None:
                over = None
                break
            over.append({'bone': bone, 'p': [round(v, 4) for v in h['p']], 'q': [round(v, 4) for v in h['q']],
                         'radius': round(h['size'], 4), 'start': float(h['start']), 'end': float(end), 'grab': False})
        if over is not None:
            for g in r['grabs']:
                bone = next((b_ for b_ in bones if hash40(b_) == g['bone']), None)
                end = g['end'] if g['end'] is not None else end_default
                if bone and end is not None:
                    over.append({'bone': bone, 'p': [round(v, 4) for v in g['p']], 'q': [round(v, 4) for v in g['q']],
                                 'radius': round(g['size'], 4), 'start': float(g['start']), 'end': float(end), 'grab': True})
        if over:
            for m in motions:
                for a in m['anims']:
                    if a in anim_key:
                        collisions[anim_key[a]] = {'supported': True, 'reason': '', 'hits': over}
    return e, names, records, collisions, stats


def cmd_extract(args):
    e, names, records, collisions, stats = extract(args)
    notes = ('Read from the compiled moveset plugin by running each move script in a CPU emulator and recording the '
             'hitboxes it sets (frames, damage, angle, knockback, bone and offsets). Each script is run once along its '
             'default path, so charge levels, held-button variants, mode switches and anything set from status code '
             'are not shown; projectiles and other spawned objects are listed without their own hitboxes. ')
    if args.balance and args.kind:
        notes += ('Final Mix balance rules for this fighter (damage and knockback-growth multipliers, base-knockback '
                  'and end-lag changes per move) are already applied: these are the shipped values. ')
    else:
        notes += 'No Final Mix balance rules exist for this fighter: these are the script values as shipped. '
    blank = [r['label'] for r in records if not r['faf']]
    notes += ('FAF is the move\'s cancel frame from the fighter\'s motion list, converted from animation frames to game '
              'frames through the speed changes its script makes, with the balance rules\' earlier-cancel and end-lag '
              'changes applied. Throws and grabs use their own motion\'s cancel frame. ')
    if args.faf == 'validated' and stats['checked']:
        a = stats['after']
        notes += ('Checked against in-game measurements of %d moves: %d exact, %d within one frame, %d further off. '
                  % (sum(a), a[0], a[1], a[2]))
        if stats['from_measured']:
            notes += ('For these the measured FAF is shown instead (moved by any cancel-frame or end-lag change made '
                      'after the measurement): ' + ', '.join(stats['from_measured']) + '. ')
    elif args.faf == 'validated':
        notes += 'No in-game measurement exists for this fighter, so its FAF values are unchecked. '
    if blank:
        notes += 'FAF is blank for %d moves with no cancel frame (loops, holds and multi-part specials). ' % len(blank)
    notes += 'Startup can differ from the game by one frame on moves that change their animation speed. '
    if args.measured and args.table and args.table != '-':
        notes += 'Landing lag is not in the scripts: it is the value measured in game, with the landing-lag rules active. '
    if args.frames:
        os.makedirs(os.path.dirname(os.path.abspath(args.frames)), exist_ok=True)
        json.dump({'records': records, 'notes': notes.strip(), 'method': 'static'}, open(args.frames, 'w', encoding='utf8'),
                  ensure_ascii=False, indent=1)
    if args.collisions and collisions:
        os.makedirs(os.path.dirname(os.path.abspath(args.collisions)), exist_ok=True)
        json.dump(collisions, open(args.collisions, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
    print('   FAF vs measured (exact, within 1, further): shipped motion list %s; as measured %s; measured used for %d; '
          'blank %d' % (stats['before'], stats['after'], len(stats['from_measured']), len(blank)))
    print('%s: %d game scripts run, %d move records (%d with FAF, %d checked against measurements), %d overlays, '
          'unknown bones %d, dropped: %s' % (args.slug, stats['scripts'], len(records), sum(1 for r in records if r['faf']),
                                             stats['checked'], len(collisions), len(stats['unknown_bones']),
                                             ', '.join(stats['dropped']) or 'none'))
    return records, collisions


def cmd_dump(args):
    e = Emu(args.plugin)
    ins = e.load_scripts()
    names = e.find_names({i[0] for i in ins} | {i[1] for i in ins})
    for ag, sc, cat, fn in ins:
        nm = names.get(sc, hex(sc))
        if (args.scripts and nm in args.scripts) or (not args.scripts and nm.startswith('game_')):
            ok, log = e.run_script(fn)
            print('##', names.get(ag, hex(ag)), nm, 'ok' if ok else 'INCOMPLETE')
            for l in log:
                if not l[0].startswith('_Z'):
                    print('   ', l)


def cmd_validate(args):
    """Ground truth check: ATTACK arguments and frame() sequences from Rust source vs the compiled plugin."""
    def calls(body, name):
        res = []
        for m in re.finditer(r'\b' + name + r'\(', body):
            i, d, a, cur = m.end(), 1, [], ''
            while d:
                c = body[i]
                i += 1
                d += c in '([{'
                d -= c in ')]}'
                if d == 0:
                    break
                if c == ',' and d == 1:
                    a.append(cur.strip())
                    cur = ''
                else:
                    cur += c
            a.append(cur.strip())
            res.append(a)
        return res

    def lit(a):
        try:
            return float(a.replace('Some(', '').replace(')', ''))
        except ValueError:
            return None
    src = {}
    for f in glob.glob(os.path.join(glob.escape(args.src), '**', '*.rs'), recursive=True):
        t = open(f, encoding='utf8').read()
        fns = {}
        for m in re.finditer(r'unsafe extern "C" fn (\w+)\s*\(', t):
            ends = [x for x in (t.find('\nunsafe extern "C" fn', m.end()), t.find('\npub fn install', m.end())) if x > 0]
            fns[m.group(1)] = t[m.end(): min(ends) if ends else len(t)]
        for m in re.finditer(r'\.acmd\(\s*"(\w+)"\s*,\s*(\w+)', t):
            if m.group(2) in fns:
                src.setdefault(m.group(1), fns[m.group(2)])
    e = Emu(args.plugin)
    ins = e.load_scripts()
    names = e.find_names({i[1] for i in ins})
    tot = good = skipped = fr_ok = fr_bad = 0
    seen = set()
    for ag, sc, cat, fn in ins:
        nm = names.get(sc)
        if not nm or not nm.startswith('game_') or nm not in src or (ag, sc) in seen:
            continue
        seen.add((ag, sc))
        ok, log = e.run_script(fn)
        ea = [l[1] for l in log if l[0] == 'ATTACK']
        sa = calls(src[nm], 'macros::ATTACK')
        ef, sf = [l[1] for l in log if l[0] == 'frame'], [lit(a[1]) for a in calls(src[nm], 'frame') if len(a) > 1]
        if ef == sf:
            fr_ok += 1
        else:
            fr_bad += 1
        if len(ea) != len(sa):
            skipped += 1
            continue
        for x, y in zip(ea, sa):
            tot += 1
            y = y[1:]
            same = True
            for i in (0, 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16):
                v, w = val(x[i]), lit(y[i])
                if y[i] == 'None':
                    same &= v is None
                elif w is not None:
                    same &= v is not None and abs(float(v) - w) < 1e-4
            b = re.search(r'"(\w+)"', y[2])
            if b:
                same &= x[2] == ('h', hash40(b.group(1)))
            good += same
            if not same:
                print('DIFF', nm, x[:16], y[:16])
    print('frame sequences identical in %d of %d scripts; ATTACK calls identical: %d of %d '
          '(%d scripts not compared: loops/helpers make the source call count differ)' % (fr_ok, fr_ok + fr_bad, good, tot, skipped))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    d = sub.add_parser('dump')
    d.add_argument('plugin')
    d.add_argument('scripts', nargs='*')
    v = sub.add_parser('validate')
    v.add_argument('plugin')
    v.add_argument('src')
    x = sub.add_parser('extract')
    x.add_argument('mod')
    x.add_argument('--fighter', required=True)
    x.add_argument('--slug', required=True)
    x.add_argument('--kind')
    x.add_argument('--slot', type=int)
    x.add_argument('--balance')
    x.add_argument('--measured')
    x.add_argument('--table')
    x.add_argument('--manifest')
    x.add_argument('--frames')
    x.add_argument('--collisions')
    x.add_argument('--orig-motion-list', help='the motion_list.bin the fighter had when the measured table was taken '
                                              '(the pack as downloaded), to check the FAF method against it')
    x.add_argument('--orig-balance', help='the balance rules as they were when the measured table was taken')
    x.add_argument('--faf', choices=('script', 'validated'), default='script',
                   help='validated: with --measured, check each FAF against the measured table, use the measured value '
                        'where they differ by more than a frame, and drop moves whose first hitbox frame is more '
                        'than a frame from the measured one')
    args = ap.parse_args()
    {'dump': cmd_dump, 'validate': cmd_validate, 'extract': cmd_extract}[args.cmd](args)


if __name__ == '__main__':
    main()
