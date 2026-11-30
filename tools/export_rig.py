#!/usr/bin/env python3
"""Export Smash Ultimate mod fighters to the guide's rig-assets format.

Writes rig-assets/<slug>/model.js, <motion>.js and index.json, and adds the
fighter to rig-assets/manifest.js, in the format rig-assets/viewer.js reads
(window.HDR_RIG_BLOBS["<slug>/<name>"] = base64(gzip(JSON))).

Needs: pip install ssbh_data_py numpy

Usage:
  export_rig.py export --mods <mods dir> --rig <rig-assets dir> [slug ...]
      Export the fighters in FIGHTERS (all, or only the named slugs).
  export_rig.py remodel --mods <mods dir> --rig <rig-assets dir> [slug ...]
      Replace the model of the existing fighters in MODEL_SWAPS with the
      modpack's default skin (model.js, index.json and manifest counts only).
  export_rig.py validate --rig <rig-assets dir> --slug mario --raw <dir>
      Re-export a vanilla fighter from raw files (<dir> holds model.numshb,
      model.nusktb and any *.nuanmb) and diff against the existing asset.
  export_rig.py check --rig <rig-assets dir> [slug ...]
      Decode every written file and check shapes, indices and NaNs.

Format notes (confirmed against viewer.js and the existing mario asset):
  bones[].matrix  local bind matrix, 16 floats, translation in 12..14,
                  rounded to 6 places (three.js Matrix4.fromArray order)
  meshes[].p/i/j/w  float32 xyz in model space (meshes that hang off one
                  bone are moved by that bone's world matrix and weighted
                  1.0 to it), uint32 indices, uint16 x4 joints, float32 x4
  tracks[].values float32 x10 per frame: translation, rotation xyzw, scale
  tracks[].flags  [override_translation, override_rotation, override_scale]
  motion key      lowercased file name without its 3-char prefix

Mod fighters (export):
  hurtboxes       the mod's own fighter/<dir>/param/vl.prc "hit_data" list when
                  it has one, else the base fighter's list; entries whose
                  node_id bone is not in the mod skeleton are dropped one by one.
                  (Checked against the existing assets: the vanilla vl.prc
                  hit_data reproduces the stored lists of 13 of 14 base fighters
                  exactly; the 14th differs only in one bone the model lacks.)
  motion keys     motion_list.bin of the exported costume says which animation
                  file each motion kind plays. A kind in KINDS whose file is
                  named differently gets its own key (kind name without
                  underscores): an alias when that file is already exported
                  under its file-name key, else a clip. A same-named file the
                  list never uses is replaced that way; one that another kind
                  still uses is kept. Files with hashed names (fm_<x>_<hash>)
                  are exported under the kind that plays them; when the
                  hash is that of a base-fighter file name, the clip's source
                  names that file. Base-fighter
                  clips are only shared in when the list uses that file.
  visibility      wait1's first frame, then groups most clips start hidden,
                  then HIDE (alternate parts no clip tracks).

Skin swaps (remodel): the existing clips address bones by index, so the
original bone list keeps its order (a bone the skin's skeleton also has takes
the skin's bind matrix and parent) and bones only the skin has are appended.
A bone the skin drops or renames (hair chains turned into physics bones under
new names) stays in the list unskinned, so its old tracks move nothing, as in
the game, where a track only drives a bone of the same name.
A skin without model.nusktb uses the existing bones. Hurtboxes are kept
(minus any whose bone is gone), clips are not touched, and default visibility
follows the same recipe from the fighter's existing clips.
"""
import argparse, base64, glob, gzip, json, os, re, struct, sys, zlib
import numpy as np
import ssbh_data_py as ssbh

VERSION, ULTIMATE = "v0.50.7", "13.0.5"

# slug: (mod folder, fighter dir, base slug)
FIGHTERS = {
    "paper-mario": ("Paper Mario Moveset", "papermario", "olimar"),
    "conker": ("[Moveset] Conker", "conker", "mario"),
    "dread-samus": ("Dread Samus (Final Mix)", "dreadsamus", "samus"),
    "bandana-dee": ("Bandana Dee Moveset", "bandana", "sephiroth"),
    "masked-man": ("Masked Man Moveset", "masked_man", "lucas"),
    "blood-falcon": ("[Moveset] Blood Falcon", "blood", "captain-falcon"),
    "tails": ("Tails Moveset", "tails", "sonic"),
    "knuckles": ("Knuckles Moveset Lite", "knuckles", "sonic"),
    "shadow": ("{Moveset} Shadow", "shadow", "wolf"),
    "x": ("X Moveset", "rockmanx", "mega-man"),
    "phoenix-wright": ("Phoenix Wright (HDR)", "naruhodo", "captain-falcon"),
    "monster-hunter": ("Monster Hunter (Moveset)", "hunter", "ike"),
    "nu-13": ("Nu-13 (Snake c112-c119)", "nu", "snake"),
    "bomberman": ("Bomberman (Ult-S)", "bomberman", "pac-man"),
    "sans": ("Sans Moveset", "sans", "palutena"),
    "cuphead": ("Cuphead (HDR)", "cuphead", "banjo-kazooie"),
}

# motion kind names (public param labels) the motion list is read with
KINDS = """
air_catch_hit_loop wait_b wait_f
air_catch air_catch_hang air_catch_hit air_catch_l air_catch_landing air_catch_pose appeal_end appeal_hi_l
appeal_hi_r appeal_lw_l appeal_lw_r appeal_s_l appeal_s_r appeal_s_start appeal_wait attack1 attack1_end
attack1_start attack1_turn attack_100 attack_100_end attack_100_start attack_11 attack_12 attack_13 attack_air_b
attack_air_f attack_air_f_wall attack_air_f_wall_failure attack_air_hi attack_air_lw attack_air_lw_fall
attack_air_n attack_air_n_end attack_air_n_start attack_dash attack_hi3 attack_hi4 attack_hi4_hold attack_lw3
attack_lw4 attack_lw4_hold attack_s3 attack_s3_end attack_s3_fast attack_s3_hi attack_s3_lw attack_s3_middle
attack_s3_s attack_s3_s2 attack_s3_slow attack_s3_start attack_s4_hi attack_s4_hold attack_s4_lw attack_s4_s
catch catch_attack catch_attack_l catch_cut catch_dash catch_dash_l catch_l catch_pull catch_turn catch_turn_l
catch_wait catch_wait_l catched_air_end_ganon catched_air_fall_ganon catched_air_ganon catched_ganon escape
escape_air escape_air_slide escape_b escape_f guard guard_damage guard_off guard_on jump_aerial_b jump_aerial_b1
jump_aerial_f jump_aerial_f1 jump_b jump_f jump_squat just_shield_off special special_air special_air_hi
special_air_hi2_end special_air_hi_1 special_air_hi_2 special_air_hi_cut special_air_hi_end special_air_hi_hang
special_air_hi_hold special_air_hi_landing special_air_hi_landing1 special_air_hi_loop special_air_hi_reflect
special_air_hi_start special_air_hi_wait1 special_air_lw special_air_lw_attack_l special_air_lw_attack_r
special_air_lw_blast special_air_lw_end special_air_lw_end_air special_air_lw_end_l special_air_lw_enemy
special_air_lw_fail special_air_lw_failure special_air_lw_ground special_air_lw_heavy special_air_lw_hit
special_air_lw_hit_l special_air_lw_hold special_air_lw_l special_air_lw_light special_air_lw_loop
special_air_lw_loop_l special_air_lw_r special_air_lw_reflect special_air_lw_shoot special_air_lw_start
special_air_lw_start_l special_air_lw_wall special_air_n special_air_n1 special_air_n2 special_air_n_2
special_air_n_bomb special_air_n_c special_air_n_cancel special_air_n_charge special_air_n_dash
special_air_n_empty special_air_n_end special_air_n_end_max special_air_n_end_mdl special_air_n_f
special_air_n_f_max special_air_n_failure special_air_n_fire special_air_n_h special_air_n_hi special_air_n_hold
special_air_n_jump_aerial special_air_n_jump_c special_air_n_jump_cancel special_air_n_loop special_air_n_lw
special_air_n_s special_air_n_shoot special_air_n_shoot_end special_air_n_shoot_fire
special_air_n_shoot_jump_fire special_air_n_shoot_start special_air_n_shoot_turn special_air_n_start
special_air_n_throw_fail special_air_n_throw_hi special_air_n_throw_lw special_air_n_throw_m special_air_n_turn
special_air_s special_air_s_2 special_air_s_attack special_air_s_away special_air_s_cut special_air_s_dash
special_air_s_end special_air_s_end_start special_air_s_fail special_air_s_hit special_air_s_hold
special_air_s_loop special_air_s_miss special_air_s_operation special_air_s_return special_air_s_search
special_air_s_start special_air_s_turn special_air_s_wall special_hi special_hi1 special_hi1_end special_hi2
special_hi2_end special_hi2_landing special_hi_1 special_hi_2 special_hi_3 special_hi_4 special_hi_bound
special_hi_catch special_hi_down_bound_d special_hi_down_bound_u special_hi_end special_hi_fall special_hi_hold
special_hi_hold_air special_hi_jump special_hi_landing special_hi_landing_fall special_hi_loop special_hi_squat
special_hi_start special_hi_throw special_lw special_lw_attack_l special_lw_attack_r special_lw_blast
special_lw_counter special_lw_end special_lw_end_air special_lw_end_l special_lw_enemy special_lw_fail
special_lw_failure special_lw_ground special_lw_heavy special_lw_hit special_lw_hit_l special_lw_hold
special_lw_jump special_lw_l special_lw_light special_lw_loop special_lw_loop_l special_lw_r special_lw_reflect
special_lw_shoot special_lw_squat_blast special_lw_squat_ground special_lw_squat_start special_lw_start
special_lw_start_l special_lw_wall special_lw_wall_end special_n special_n1 special_n2 special_n_2
special_n_bomb special_n_c special_n_cancel special_n_charge special_n_close special_n_dash special_n_empty
special_n_end special_n_end_max special_n_end_mdl special_n_f special_n_f_max special_n_failure special_n_fire
special_n_h special_n_hi special_n_hit special_n_hold special_n_homing special_n_homing_start special_n_landing
special_n_legs_jump_squat special_n_legs_landing special_n_legs_walk_b special_n_legs_walk_f special_n_loop
special_n_lw special_n_rebound special_n_s special_n_shoot special_n_shoot_end special_n_shoot_fall
special_n_shoot_fire special_n_shoot_jump special_n_shoot_jump_aerial_f1 special_n_shoot_max
special_n_shoot_start special_n_shoot_turn special_n_shoot_upper_fire special_n_shoot_upper_wait
special_n_shoot_wait special_n_spin special_n_start special_n_throw_fail special_n_throw_hi special_n_throw_lw
special_n_throw_m special_n_turn special_s special_s_2 special_s_air_hold special_s_air_start special_s_attack
special_s_away special_s_change special_s_cut special_s_dash special_s_dash_hi special_s_dash_hop
special_s_dash_lw special_s_end special_s_end_start special_s_fail special_s_fall special_s_hit special_s_hold
special_s_hold_jump special_s_jump special_s_landing special_s_loop special_s_miss special_s_move
special_s_operation special_s_rebound special_s_return special_s_run special_s_search special_s_spin
special_s_start special_s_turn special_s_wall throw_b throw_b_l throw_f throw_f_b throw_f_f throw_f_hi
throw_f_lw throw_hi throw_hi_l throw_lw thrown_b thrown_b_big thrown_b_dx thrown_b_girl thrown_f thrown_f_big
thrown_f_donkey_b thrown_f_donkey_b_dx thrown_f_donkey_b_girl thrown_f_donkey_f thrown_f_donkey_hi
thrown_f_donkey_lw thrown_f_donkey_lw_dx thrown_f_donkey_lw_girl thrown_f_dx thrown_f_girl thrown_hi
thrown_hi_big thrown_hi_dx thrown_hi_girl thrown_lw thrown_lw_big thrown_lw_dx thrown_lw_girl visor wait_2
wait_3
""".split()

# hurtbox struct fields and hash values, as the existing assets name them
HURT_FIELDS = ["part", "size", "status", "height", "node_id", "offset2_z", "offset1_z", "offset2_y", "offset1_y",
               "offset1_x", "offset2_x", "check_type"]
HURT_VALUES = ["collision_part_body", "collision_part_body_legs", "collision_part_etc", "collision_part_head",
               "collision_part_legs", "collision_shape_type_capsule", "hit_height_center", "hit_height_high",
               "hit_height_low", "hit_status_normal", "hit_status_off"]

# mesh groups no clip tracks that are alternates of the default look (hidden in the model's default visibility).
# x: wait1 shows rockman_base_armor / arm_normal / hand_normal; the light and ultimate armours, the four element
# recolours, busters, Zero's sabre, chains, drills, the orb and the weapon gauge are swapped in by the plugin.
HIDE = {
    "x": r"^(rockman_.*(light|ultimate|electric|fire|ice|wind).*|rockman_buster_.*|zero_sword_.*|chain_.*|drill_.*"
         r"|triad_orb|x_hud_.*)$",
}

# standard keys for motions the fighter starts with another kind (target given as the kind that plays first)
EXTRA_ALIASES = {
    "nu-13": {"specialn": "specialnstart", "specialairn": "specialairnstart"},
}

# existing fighters whose default look in the modpack is a skin: slug -> (mod folder, fighter dir, costume)
MODEL_SWAPS = {
    "fox": ("[Fighter][Fox][AllSlots] Melee Fox", "fox", "c00"),
    "falco": ("[Fighter][Falco][AllSlots] Melee Falco", "falco", "c00"),
    "young-link": ("True MM Young Link", "younglink", "c00"),
    "sonic": ("Modern Sonic (c00-c01)", "sonic", "c00"),
    "peach": ("Melee Peach Deluxe", "peach", "c00"),
}

FAMILY = re.compile(
    r"^(wait[123]|attack.*|special.*|throw.*|catch.*|escape.*|guard.*|justshieldoff|appeal.*"
    r"|jumpf|jumpb|jumpsquat|jumpaerial.*|aircatch.*|cliffattack|shieldbreakfly)$")


# ---------- blob io ----------
def read_blob(path):
    text = open(path).read()
    return json.loads(gzip.decompress(base64.b64decode(re.search(r'="([^"]+)";', text).group(1))))


def write_blob(rig, slug, name, obj):
    raw = json.dumps(obj, separators=(",", ":")).encode()
    b64 = base64.b64encode(gzip.compress(raw, 9, mtime=0)).decode()
    key = slug + "/" + name
    path = os.path.join(rig, slug, name + ".js")
    with open(path, "w") as f:
        f.write('window.HDR_RIG_BLOBS=window.HDR_RIG_BLOBS||{};window.HDR_RIG_BLOBS["%s"]="%s";' % (key, b64))
    return os.path.getsize(path)


def b64(arr):
    return base64.b64encode(arr.tobytes()).decode()


def read_manifest(rig):
    text = open(os.path.join(rig, "manifest.js")).read().strip()
    prefix = "window.HDR_RIG_MANIFEST="
    assert text.startswith(prefix) and text.endswith(";")
    return json.loads(text[len(prefix):-1])


def write_manifest(rig, man):
    path = os.path.join(rig, "manifest.js")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write("window.HDR_RIG_MANIFEST=" + json.dumps(man, separators=(",", ":"), ensure_ascii=False) + ";")
    os.replace(tmp, path)


# ---------- model ----------
def build_bones(skel):
    return [{"name": b.name, "parent": b.parent_index,
             "matrix": [round(float(v), 6) + 0.0 for v in np.array(b.transform, dtype=np.float64).reshape(16)]}
            for b in skel.bones]


def world_matrices(skel):
    out = {}

    def world(i):  # parents are not always listed before their children
        if i not in out:
            b = skel.bones[i]
            m = np.array(b.transform, dtype=np.float64)
            out[i] = m if b.parent_index is None else m @ world(b.parent_index)
        return out[i]
    return [world(i) for i in range(len(skel.bones))]


def build_meshes(mesh, skel):
    index = {b.name: i for i, b in enumerate(skel.bones)}
    world = world_matrices(skel)
    out, notes = [], []
    for o in mesh.objects:
        pos = np.array(o.positions[0].data, dtype=np.float32)[:, :3]
        n = len(pos)
        joints = np.zeros((n, 4), np.uint16)
        weights = np.zeros((n, 4), np.float32)
        if o.bone_influences:
            used = np.zeros(n, np.int64)
            extra = {}
            for inf in o.bone_influences:
                if inf.bone_name not in index:
                    notes.append("%s: influence bone %s not in skeleton" % (o.name, inf.bone_name))
                    continue
                bi = index[inf.bone_name]
                for vw in inf.vertex_weights:
                    v, w = vw.vertex_index, vw.vertex_weight
                    k = used[v]
                    if k < 4:
                        joints[v, k], weights[v, k] = bi, w
                        used[v] = k + 1
                    else:  # more than 4: keep the 4 largest
                        extra.setdefault(v, []).append((bi, w))
            for v, more in extra.items():
                allw = sorted([(float(weights[v, k]), int(joints[v, k])) for k in range(4)] +
                              [(float(w), b) for b, w in more], reverse=True)[:4]
                for k, (w, b) in enumerate(allw):
                    joints[v, k], weights[v, k] = b, w
            total = weights.sum(1, keepdims=True)  # the existing assets hold weights normalised to 1
            weights = np.divide(weights, total, out=weights.copy(), where=total > 0).astype(np.float32)
        else:
            bi = index.get(o.parent_bone_name)
            if bi is None:
                if o.parent_bone_name:
                    notes.append("%s: parent bone %s not in skeleton" % (o.name, o.parent_bone_name))
                bi = 0
            else:
                m = world[bi].astype(np.float32)
                pos = (np.einsum("ni,ij->nj", pos, m[:3, :3]) + m[3, :3]).astype(np.float32)
            joints[:, 0] = bi
            weights[:, 0] = 1.0
        out.append({"name": o.name, "subindex": o.subindex, "p": b64(np.ascontiguousarray(pos, "<f4")),
                    "i": b64(np.array(o.vertex_indices, dtype="<u4")),
                    "j": b64(joints.astype("<u2")), "w": b64(weights.astype("<f4"))})
    return out, notes


# ---------- motion ----------
def build_motion(anim, bone_index, rest=None):
    """rest: per-bone rest translation, used to repair non-finite track values."""
    tracks, vis, skipped = [], {}, []
    for g in anim.groups:
        kind = str(g.group_type).split(".")[-1]
        if kind.startswith("Transform"):
            for node in g.nodes:
                if node.name not in bone_index:
                    skipped.append(node.name)
                    continue
                t = node.tracks[0]
                vals = np.array([list(v.translation) + list(v.rotation) + list(v.scale) for v in t.values], dtype="<f4")
                bad = ~np.isfinite(vals)
                if bad.any():  # some mod clips hold NaN on helper bones; fall back to the rest pose
                    fill = np.array(list(rest[bone_index[node.name]] if rest else (0, 0, 0)) + [0, 0, 0, 1, 1, 1, 1], "<f4")
                    vals = np.where(bad, fill[None, :], vals).astype("<f4")
                    skipped.append("NaN:" + node.name)
                f = t.transform_flags
                tracks.append({"bone": bone_index[node.name], "count": len(t.values), "values": b64(vals),
                               "compensate": bool(t.compensate_scale),
                               "flags": [bool(f.override_translation), bool(f.override_rotation), bool(f.override_scale)]})
        elif kind.startswith("Visibility"):
            for node in g.nodes:
                vis[node.name] = [bool(v) for v in node.tracks[0].values]
    return {"frames": float(anim.final_frame_index) + 1.0, "tracks": tracks, "visibility": vis}, skipped


def motion_key(filename, fighter=None):
    stem = os.path.basename(filename).lower()
    stem = stem[:-len(".nuanmb")] if stem.endswith(".nuanmb") else stem
    if re.match(r"^[a-z]\d\d", stem):
        return stem[3:]
    if fighter and stem.startswith(fighter + "_"):  # e.g. nu_attack11.nuanmb
        return stem[len(fighter) + 1:]
    m = re.match(r"^[a-z0-9]+_(.+)$", stem)  # e.g. mmx_specialn_fire.nuanmb
    if m and FAMILY.match(m.group(1)):
        return m.group(1)
    return stem


# ---------- mod helpers ----------
def hash40(s):
    return (len(s) << 32) | (zlib.crc32(s.encode()) & 0xFFFFFFFF)


def read_prc(path):
    """Minimal .prc reader: structs as {hash: value}, lists as lists, hash values as ("h", hash)."""
    d = open(path, "rb").read()
    assert d[:8] == b"paracobn"
    hsz, rsz = struct.unpack_from("<II", d, 8)
    hashes = struct.unpack_from("<%dQ" % (hsz // 8), d, 16)
    rbase = 16 + hsz
    fmt = {1: "<?", 2: "<b", 3: "<B", 4: "<h", 5: "<H", 6: "<i", 7: "<I", 8: "<f"}

    def param(off):
        t = d[off]
        if t in fmt:
            return struct.unpack_from(fmt[t], d, off + 1)[0]
        if t == 9:
            return ("h", hashes[struct.unpack_from("<I", d, off + 1)[0]])
        if t == 10:
            o = rbase + struct.unpack_from("<I", d, off + 1)[0]
            return d[o:d.index(b"\0", o)].decode()
        if t == 11:
            n = struct.unpack_from("<I", d, off + 1)[0]
            return [param(off + struct.unpack_from("<I", d, off + 5 + 4 * i)[0]) for i in range(n)]
        if t == 12:
            n, ro = struct.unpack_from("<II", d, off + 1)
            out = {}
            for i in range(n):
                hi, po = struct.unpack_from("<II", d, rbase + ro + 8 * i)
                out[hashes[hi]] = param(off + po)
            return out
        raise ValueError("prc type %d" % t)
    return param(rbase + rsz)


def read_hurtboxes(vl_path, bone_names):
    """hit_data of a vl.prc in the assets' form, or None when the file has no such list.
    node_id is the lowercased bone name, or None when the skeleton has no such bone."""
    hit = read_prc(vl_path).get(hash40("hit_data"))
    if not isinstance(hit, list):
        return None
    fields = {hash40(f): f for f in HURT_FIELDS}
    values = {hash40(v): v for v in HURT_VALUES}
    bones = {hash40(n.lower()): n.lower() for n in bone_names}
    out = []
    for st in hit:
        box = {}
        for k, v in st.items():  # struct order (sorted by hash) is the order the assets use
            f = fields[k]
            if isinstance(v, tuple):
                v = bones.get(v[1]) if f == "node_id" else values.get(v[1], "0x%010x" % v[1])
            box[f] = v
        out.append(box)
    return out


def read_motion_list(path):
    """motion_list.bin -> {motion kind hash: [animation file name hashes]}."""
    d = open(path, "rb").read()
    magic, _, count = struct.unpack_from("<QQQ", d, 0)
    assert magic == 0x06F5FEA1E8, "not a motion_list.bin"
    o, out = 24, {}
    for _ in range(count):
        kind, _, _, _, n, size = struct.unpack_from("<QQHBBI", d, o)
        o += 24
        out[kind] = list(struct.unpack_from("<%dQ" % n, d, o))
        o = ((o + 8 * n + n + 3) & ~3) + size
    assert o == len(d)
    return out


def load_shares(mod_dir):
    """target path -> source path (or hash40 int) from config.json share tables."""
    shares = {}
    cfg = os.path.join(mod_dir, "config.json")
    if not os.path.exists(cfg):
        return shares
    data = json.load(open(cfg))
    for table in ("share-to-added", "share-to-vanilla"):
        for src, targets in (data.get(table) or {}).items():
            if isinstance(targets, str):
                targets = [targets]
            for t in targets:
                if isinstance(t, str):
                    shares[t] = int(src, 16) if src.startswith("0x") else src
    return shares


def costume_dirs(path):
    return sorted([d for d in os.listdir(path) if re.match(r"^c\d+$", d)], key=lambda d: int(d[1:])) if os.path.isdir(path) else []


def export_fighter(slug, mods, rig, man):
    mod_name, fdir, base_slug = FIGHTERS[slug]
    mod_dir = os.path.join(mods, mod_name)
    froot = os.path.join(mod_dir, "fighter", fdir)
    report = {"slug": slug, "notes": []}
    source = "Final Mix · " + mod_name

    body = os.path.join(froot, "model", "body")
    costumes = [c for c in costume_dirs(body) if os.path.exists(os.path.join(body, c, "model.numshb"))]
    if not costumes:
        report["notes"].append("no model.numshb found")
        return report
    costume = costumes[0]
    skel_path = os.path.join(body, costume, "model.nusktb")
    if not os.path.exists(skel_path):
        alt = [c for c in costume_dirs(body) if os.path.exists(os.path.join(body, c, "model.nusktb"))]
        if not alt:
            report["notes"].append("no model.nusktb found")
            return report
        skel_path = os.path.join(body, alt[0], "model.nusktb")
        report["notes"].append("skeleton taken from %s (none in %s)" % (alt[0], costume))
    skel = ssbh.skel_data.read_skel(skel_path)
    mesh = ssbh.mesh_data.read_mesh(os.path.join(body, costume, "model.numshb"))
    bones = build_bones(skel)
    meshes, notes = build_meshes(mesh, skel)
    report["notes"] += sorted(set(notes))[:6]
    bone_index = {b["name"]: i for i, b in enumerate(bones)}
    lower_bones = {b["name"].lower() for b in bones}
    rest = [b["matrix"][12:15] for b in bones]

    base = man[base_slug]
    base_model = read_blob(os.path.join(rig, base_slug, "model.js"))
    base_names = [b["name"] for b in base_model["bones"]]
    vl = os.path.join(froot, "param", "vl.prc")
    hurt = read_hurtboxes(vl, [b["name"] for b in bones]) if os.path.exists(vl) else None
    hurt_source = "own vl.prc"
    if hurt is None:  # no vl.prc, or only a patch file that leaves hit_data alone
        hurt, hurt_source = base_model["hurtboxes"], "base (%s)" % base_slug
    n_all = len(hurt)
    hurt = [h for h in hurt if h["node_id"] and h["node_id"].lower() in lower_bones]
    report["hurtbox_source"] = hurt_source
    if len(hurt) != n_all:
        report["notes"].append("%d of %d hurtboxes dropped (bone not in skeleton)" % (n_all - len(hurt), n_all))

    # --- motions supplied by the mod ---
    mdir = os.path.join(froot, "motion", "body")
    mcost = costume if os.path.isdir(os.path.join(mdir, costume)) else None
    shares = load_shares(mod_dir)
    files = {}  # key -> (abs path, shown path)
    if mcost:
        for p in sorted(glob.glob(os.path.join(glob.escape(os.path.join(mdir, mcost)), "*.nuanmb"))):
            files[motion_key(p, fdir)] = (p, "fighter/%s/motion/body/%s/%s" % (fdir, mcost, os.path.basename(p)))
        # files of this costume that config.json shares from another file of the mod
        prefix = "fighter/%s/motion/body/%s/" % (fdir, mcost)
        for target, src in shares.items():
            if target.startswith(prefix) and target.endswith(".nuanmb") and isinstance(src, str):
                key = motion_key(target, fdir)
                p = os.path.join(mod_dir, src)
                if key not in files and os.path.exists(p):
                    files[key] = (p, src)
    else:
        report["notes"].append("no motion/body/%s folder" % costume)
    # motion kinds the list plays from a differently named file
    list_aliases, used, rekeyed, kept = {}, None, [], []
    ml_path = os.path.join(mdir, mcost, "motion_list.bin") if mcost else ""
    if os.path.exists(ml_path):
        mlist = read_motion_list(ml_path)
        used = {a for anims in mlist.values() for a in anims}
        folder = {}  # file name hash -> (path, shown path, file-name key), every animation of the costume folder
        for p in sorted(glob.glob(os.path.join(glob.escape(os.path.join(mdir, mcost)), "*.nuanmb"))):
            folder[hash40(os.path.basename(p).lower())] = (p, prefix + os.path.basename(p), motion_key(p, fdir))
        base_by_hash = {}
        for bkey, info in base["motions"].items():
            h = hash40(os.path.basename(info["path"]).lower())
            if h not in base_by_hash or motion_key(info["path"]) == bkey:
                base_by_hash[h] = bkey
        kinds = {hash40(n): n for n in KINDS}
        plays = [(kinds[kh].replace("_", ""), anims[0]) for kh, anims in mlist.items() if kh in kinds and anims]
        own = lambda k: hash40(os.path.basename(files[k][0]).lower()) if k in files else None
        for key, anim in plays:  # two files with one file-name key (c03attacks4s / c04attacks4s): the played one wins
            if anim in folder and folder[anim][2] == key and FAMILY.match(key) and own(key) != anim:
                files[key] = folder[anim][:2]
                rekeyed.append("%s<-%s" % (key, os.path.basename(folder[anim][0])))
        for key, anim in plays:
            if key in list_aliases or own(key) == anim:
                continue
            if anim in folder:
                path, shown, stem = folder[anim]
                if stem == key or not (FAMILY.match(key) or re.search(r"_[0-9a-f]{8,}$", stem)):
                    continue
                if key in files and own(key) in used:
                    kept.append(key)  # its same-named file is still played by another kind
                    continue
                if FAMILY.match(stem) and own(stem) == anim:
                    files.pop(key, None)  # alias onto the clip exported under its file-name key
                    list_aliases[key] = stem
                else:
                    files[key] = (path, shown)
                rekeyed.append("%s<-%s" % (key, stem))
            elif anim in base_by_hash and base_by_hash[anim] != key and FAMILY.match(key):
                if key in files and own(key) in used:
                    kept.append(key)
                    continue
                files.pop(key, None)  # plays a base-fighter file with another name: alias if that clip is shared in
                list_aliases[key] = base_by_hash[anim]
                rekeyed.append("%s<-base:%s" % (key, base_by_hash[anim]))
    report["rekeyed"], report["kept_file_keys"] = sorted(rekeyed), sorted(kept)
    # base keys that point at a differently named file (jumpsquat -> landingheavy and so on)
    for key, info in base["motions"].items():
        stem = motion_key(info["path"])
        if stem != key and key not in files and stem in files and key not in base.get("aliases", {}) \
                and key not in list_aliases:
            files[key] = files[stem]

    rekeyed_keys = {r.split("<-")[0] for r in rekeyed}
    base_files = {hash40(os.path.basename(i["path"]).lower()): k for k, i in base["motions"].items()}
    os.makedirs(os.path.join(rig, slug), exist_ok=True)
    for old in glob.glob(os.path.join(glob.escape(os.path.join(rig, slug)), "*")):
        os.remove(old)

    motions, total, n_mod, n_shared, failed, skipped_bones = {}, 0, 0, 0, [], set()
    nan_fixed, first_seen = {}, {}
    default_vis = {}
    for key in sorted(files):
        if not FAMILY.match(key) and key not in rekeyed_keys:
            continue
        path, shown = files[key]
        try:
            anim = ssbh.anim_data.read_anim(path)
            clip, skipped = build_motion(anim, bone_index, rest)
        except Exception as e:  # unreadable file
            failed.append("%s (%s)" % (os.path.basename(path), str(e)[:60]))
            continue
        for name in skipped:
            if name.startswith("NaN:"):
                nan_fixed.setdefault(name[4:], []).append(key)
            else:
                skipped_bones.add(name)
        if not clip["tracks"]:
            failed.append("%s (no transform tracks)" % os.path.basename(path))
            continue
        src = source
        m = re.search(r"_([0-9a-f]{10})\.nuanmb$", shown)
        if m and int(m.group(1), 16) in base_files:  # a base-fighter animation the mod carries under a hashed name
            src = "%s (%s %s)" % (source, base["motions"][base_files[int(m.group(1), 16)]]["source"],
                                  os.path.basename(base["motions"][base_files[int(m.group(1), 16)]]["path"]))
        clip["path"], clip["source"] = shown, src
        total += write_blob(rig, slug, key, clip)
        motions[key] = {"frames": clip["frames"], "source": src, "path": shown}
        n_mod += 1
        if key == "wait1":  # the existing assets use wait1's first frame as the model default
            default_vis = {k: v[0] for k, v in clip["visibility"].items()}
        for name, vals in clip["visibility"].items():
            first_seen.setdefault(name, [0, 0])[1 if vals[0] else 0] += 1

    # --- clips the mod leaves to the base fighter ---
    base_internal = base["internal"]
    have_share_info = any(isinstance(t, str) and t.startswith("fighter/%s/motion/body/" % fdir) for t in shares)
    same_names = set(base_names) == set(bone_index)
    unconfirmed = 0
    for key, info in base["motions"].items():
        if key in motions or not FAMILY.match(key) or key in files or key in list_aliases:
            continue
        fname = os.path.basename(info["path"])
        if used is not None and hash40(fname.lower()) not in used:
            continue  # the mod's motion list never plays this file
        confirmed = False
        if mcost:
            target = "fighter/%s/motion/body/%s/%s" % (fdir, mcost, fname)
            src = shares.get(target)
            if isinstance(src, str):
                confirmed = src.startswith("fighter/%s/motion/body/" % base_internal) and os.path.basename(src) == fname
            elif isinstance(src, int):
                confirmed = any(src == hash40("fighter/%s/motion/body/c%02d/%s" % (base_internal, c, fname)) for c in range(8))
        if have_share_info and not confirmed:
            continue
        clip = read_blob(os.path.join(rig, base_slug, key + ".js"))
        names = [base_names[t["bone"]] for t in clip["tracks"]]
        if not all(n in bone_index for n in names):
            continue
        if not confirmed:
            unconfirmed += 1
        for t, n in zip(clip["tracks"], names):
            t["bone"] = bone_index[n]
        label = "%s (shared from %s)" % (info["source"], base_slug)
        clip["source"] = label
        total += write_blob(rig, slug, key, clip)
        motions[key] = {"frames": clip["frames"], "source": label, "path": info["path"]}
        n_shared += 1

    # props and alternate faces that wait1 does not track but most clips start hidden
    groups = {m["name"].split("_VIS")[0] for m in meshes}
    extra_hidden = [n for n, (off, on) in first_seen.items() if n in groups and n not in default_vis and off > on]
    for n in extra_hidden:
        default_vis[n] = False
    if extra_hidden:
        report["notes"].append("%d mesh groups hidden by default from other clips (not tracked by wait1)" % len(extra_hidden))
    if slug in HIDE:
        forced = sorted(n for n in groups if re.match(HIDE[slug], n) and default_vis.get(n) is not False)
        for n in forced:
            default_vis[n] = False
        report["notes"].append("%d alternate mesh groups hidden by default (HIDE)" % len(forced))
    if "wait1" not in motions:
        report["notes"].append("no wait1 clip: default visibility left empty")
    model = {"version": VERSION, "ultimate": ULTIMATE, "internal": fdir, "bones": bones, "meshes": meshes,
             "hurtboxes": hurt, "visibility": default_vis, "source": source}
    model_size = write_blob(rig, slug, "model", model)
    total += model_size

    aliases = {}
    extra = [(a, list_aliases.get(t, t)) for a, t in EXTRA_ALIASES.get(slug, {}).items()]
    for a, target in list(base.get("aliases", {}).items()) + [("attacks4", "attacks4s"), ("attacks3", "attacks3s")] + \
            sorted(list_aliases.items()) + extra:
        target = aliases.get(target, target)
        if target in motions and a not in motions and a not in aliases:
            aliases[a] = target
    report["aliases"] = aliases
    entry = {"internal": fdir, "bones": len(bones), "meshes": len(meshes), "hurtboxes": len(hurt),
             "motions": motions, "aliases": aliases}
    with open(os.path.join(rig, slug, "index.json"), "w") as f:
        json.dump(entry, f, separators=(",", ":"), ensure_ascii=False)
    total += os.path.getsize(os.path.join(rig, slug, "index.json"))
    man[slug] = entry

    if failed:
        report["notes"].append("unreadable/empty: " + "; ".join(failed[:8]) + (" ..." if len(failed) > 8 else ""))
    if skipped_bones:
        report["notes"].append("%d animated node names not in skeleton (tracks skipped): %s" %
                               (len(skipped_bones), ",".join(sorted(skipped_bones)[:8])))
    for name, keys in nan_fixed.items():
        report["notes"].append("NaN values on bone %s replaced with rest pose in %d clips (%s)" %
                               (name, len(keys), ",".join(keys[:10])))
    named = {os.path.basename(files[k][0]) for k in motions if k in files}
    unnamed = sorted(k for k, v in files.items() if re.search(r"_[0-9a-f]{8,}$", k) and os.path.basename(v[0]) not in named)
    if unnamed:
        report["notes"].append("%d clips with hashed file names not exported (no named motion kind plays them): %s"
                               % (len(unnamed), ",".join(unnamed)))
    if unconfirmed:
        report["notes"].append("%d shared clips not confirmed by config.json (name fallback)" % unconfirmed)
    report.update(bones=len(bones), meshes=len(meshes), hurtboxes=len(hurt), costume=costume, mod_clips=n_mod,
                  shared_clips=n_shared, total_bytes=total, model_bytes=model_size, same_bone_names=same_names,
                  verts=sum(len(o.positions[0].data) for o in mesh.objects))
    return report


# ---------- skin swap of an existing fighter ----------
class _Bone:
    def __init__(self, name, parent_index, transform):
        self.name, self.parent_index, self.transform = name, parent_index, transform


class _Skel:
    def __init__(self, bones):
        self.bones = bones


def remodel_fighter(slug, mods, rig, man):
    mod_name, fdir, costume = MODEL_SWAPS[slug]
    body = os.path.join(mods, mod_name, "fighter", fdir, "model", "body", costume)
    old = read_blob(os.path.join(rig, slug, "model.js"))
    old_names = [b["name"] for b in old["bones"]]
    report = {"slug": slug, "notes": [], "bones_before": len(old["bones"]), "meshes_before": len(old["meshes"]),
              "hurtboxes_before": len(old["hurtboxes"])}
    skel_path = os.path.join(body, "model.nusktb")
    bones = [dict(b) for b in old["bones"]]
    if os.path.exists(skel_path):
        mod = build_bones(ssbh.skel_data.read_skel(skel_path))
        mod_names = [b["name"] for b in mod]
        gone = [n for n in old_names if n not in mod_names]
        added = [n for n in mod_names if n not in old_names]
        index = {n: i for i, n in enumerate(old_names + added)}
        by_name = {b["name"]: b for b in mod}
        moved = 0
        bones = []
        for n in old_names + added:
            if n in by_name:
                b = by_name[n]
                parent = None if b["parent"] is None else index[mod_names[b["parent"]]]
                if n in old_names:
                    o = old["bones"][index[n]]
                    moved += int(o["parent"] != parent or max(abs(x - y) for x, y in zip(o["matrix"], b["matrix"])) > 1e-5)
                bones.append({"name": n, "parent": parent, "matrix": b["matrix"]})
            else:
                bones.append(dict(old["bones"][index[n]]))
        report.update(skeleton="mod model.nusktb", same_order=mod_names == old_names, bones_added=added, bones_gone=gone,
                      bones_rebound=moved)
    else:
        report.update(skeleton="existing (the skin has no model.nusktb)", same_order=True, bones_added=[], bones_gone=[],
                      bones_rebound=0)
    assert [b["name"] for b in bones[:len(old_names)]] == old_names  # clip track indices keep their bones
    skel = _Skel([_Bone(b["name"], b["parent"], np.array(b["matrix"], dtype=np.float64).reshape(4, 4)) for b in bones])
    mesh = ssbh.mesh_data.read_mesh(os.path.join(body, "model.numshb"))
    meshes, notes = build_meshes(mesh, skel)
    report["notes"] += sorted(set(notes))[:6]
    lower = {b["name"].lower() for b in bones} - {n.lower() for n in report["bones_gone"]}
    hurt = [h for h in old["hurtboxes"] if h["node_id"].lower() in lower]
    # default visibility: wait1's first frame, then groups most clips start hidden
    entry = man[slug]
    default_vis, first_seen, tracked = {}, {}, set()
    for key in entry["motions"]:
        clip = read_blob(os.path.join(rig, slug, key + ".js"))
        if key == "wait1":
            default_vis = {k: v[0] for k, v in clip["visibility"].items()}
        for name, vals in clip["visibility"].items():
            first_seen.setdefault(name, [0, 0])[1 if vals[0] else 0] += 1
    groups = []
    for m in meshes:
        g = m["name"].split("_VIS")[0]
        if g not in groups:
            groups.append(g)
    for n, (off, on) in first_seen.items():
        if n in groups and n not in default_vis and off > on:
            default_vis[n] = False
    report["groups"] = len(groups)
    report["groups_shown"] = [g for g in groups if default_vis.get(g, True)]
    report["groups_untracked"] = [g for g in groups if g not in first_seen]
    report["old_groups_missing"] = sorted({m["name"].split("_VIS")[0] for m in old["meshes"]} - set(groups))
    model = dict(old)
    model.update(bones=bones, meshes=meshes, hurtboxes=hurt, visibility=default_vis, source="Final Mix · " + mod_name)
    size = write_blob(rig, slug, "model", model)
    entry.update(bones=len(bones), meshes=len(meshes), hurtboxes=len(hurt))
    with open(os.path.join(rig, slug, "index.json"), "w") as f:
        json.dump(entry, f, separators=(",", ":"), ensure_ascii=False)
    report.update(bones=len(bones), meshes=len(meshes), hurtboxes=len(hurt), model_bytes=size,
                  verts=sum(len(o.positions[0].data) for o in mesh.objects),
                  mod_animations=len(glob.glob(os.path.join(glob.escape(os.path.join(mods, mod_name)), "**", "*.nuanmb"),
                                               recursive=True)))
    return report


# ---------- checks ----------
def check_slug(rig, slug):
    errs = []
    d = os.path.join(rig, slug)
    idx = json.load(open(os.path.join(d, "index.json")))
    model = read_blob(os.path.join(d, "model.js"))
    nb = len(model["bones"])
    if (idx["bones"], idx["meshes"], idx["hurtboxes"]) != (nb, len(model["meshes"]), len(model["hurtboxes"])):
        errs.append("index counts differ from model")
    for i, b in enumerate(model["bones"]):
        if len(b["matrix"]) != 16 or not np.isfinite(b["matrix"]).all():
            errs.append("bone matrix " + b["name"])
        seen, p = 0, b["parent"]
        while p is not None and seen <= nb:
            if not (0 <= p < nb):
                break
            seen, p = seen + 1, model["bones"][p]["parent"]
        if p is not None:
            errs.append("bone parent chain " + b["name"])
    for m in model["meshes"]:
        p = np.frombuffer(base64.b64decode(m["p"]), "<f4")
        i = np.frombuffer(base64.b64decode(m["i"]), "<u4")
        j = np.frombuffer(base64.b64decode(m["j"]), "<u2")
        w = np.frombuffer(base64.b64decode(m["w"]), "<f4")
        n = len(p) // 3
        if len(p) % 3 or len(j) != 4 * n or len(w) != 4 * n or len(i) % 3:
            errs.append("mesh shape " + m["name"])
            continue
        if len(i) and i.max() >= n:
            errs.append("mesh index range " + m["name"])
        if n and j.max() >= nb:
            errs.append("mesh joint range " + m["name"])
        if not np.isfinite(p).all() or not np.isfinite(w).all():
            errs.append("mesh NaN " + m["name"])
        if n and np.abs(w.reshape(-1, 4).sum(1) - 1).max() > 0.02:
            errs.append("mesh weights do not sum to 1: %s (%.3f)" % (m["name"], np.abs(w.reshape(-1, 4).sum(1) - 1).max()))
    names = {b["name"].lower() for b in model["bones"]}
    for h in model["hurtboxes"]:
        if h["node_id"].lower() not in names:
            errs.append("hurtbox bone " + h["node_id"])
    on_disk = {os.path.basename(p)[:-3] for p in glob.glob(os.path.join(glob.escape(d), "*.js"))} - {"model"}
    if on_disk != set(idx["motions"]):
        errs.append("motion files differ from index: %s" % sorted(on_disk ^ set(idx["motions"]))[:5])
    for key, info in idx["motions"].items():
        clip = read_blob(os.path.join(d, key + ".js"))
        if clip["frames"] != info["frames"] or clip["frames"] < 1:
            errs.append("frames " + key)
        for t in clip["tracks"]:
            v = np.frombuffer(base64.b64decode(t["values"]), "<f4")
            if len(v) != 10 * t["count"] or t["count"] < 1 or not (0 <= t["bone"] < nb) or len(t["flags"]) != 3:
                errs.append("track shape %s bone %s" % (key, t["bone"]))
            elif not np.isfinite(v).all():
                errs.append("track NaN %s bone %s" % (key, t["bone"]))
            elif t["count"] != 1 and abs(t["count"] - clip["frames"]) > 1:  # the viewer clamps to count-1
                errs.append("track count %s: %d of %d" % (key, t["count"], clip["frames"]))
        for name, vals in clip["visibility"].items():
            if not vals or not all(isinstance(x, bool) for x in vals):
                errs.append("visibility %s %s" % (key, name))
    for a, t in idx["aliases"].items():
        if t not in idx["motions"]:
            errs.append("alias " + a)
    return errs


def validate(rig, slug, raw):
    ref = read_blob(os.path.join(rig, slug, "model.js"))
    skel = ssbh.skel_data.read_skel(os.path.join(raw, "model.nusktb"))
    bones = build_bones(skel)
    ok = True
    same = [(b["name"], b["parent"]) for b in bones] == [(b["name"], b["parent"]) for b in ref["bones"]]
    diff = max(np.abs(np.array(a["matrix"]) - np.array(b["matrix"])).max() for a, b in zip(bones, ref["bones"]))
    print("bones: %d vs %d, names/parents equal=%s, max matrix diff=%g" % (len(bones), len(ref["bones"]), same, diff))
    ok &= same and diff < 1e-6
    meshes, notes = build_meshes(ssbh.mesh_data.read_mesh(os.path.join(raw, "model.numshb")), skel)
    print("meshes: %d vs %d %s" % (len(meshes), len(ref["meshes"]), notes))
    ok &= len(meshes) == len(ref["meshes"])
    stats = {"p": 0.0, "w": 0.0}
    exact = {"i": 0, "j": 0, "p": 0, "w": 0}
    jset = 0
    for a, b in zip(meshes, ref["meshes"]):
        assert (a["name"], a["subindex"]) == (b["name"], b["subindex"])
        for k, dt in (("p", "<f4"), ("i", "<u4"), ("j", "<u2"), ("w", "<f4")):
            x, y = np.frombuffer(base64.b64decode(a[k]), dt), np.frombuffer(base64.b64decode(b[k]), dt)
            if x.shape != y.shape:
                print("  shape differs", a["name"], k, x.shape, y.shape)
                ok = False
                continue
            exact[k] += int(np.array_equal(x, y))
            if k in stats:
                stats[k] = max(stats[k], float(np.abs(x - y).max()) if len(x) else 0.0)
        # joint/weight pairs as sets (order-free)
        ja, wa = np.frombuffer(base64.b64decode(a["j"]), "<u2").reshape(-1, 4), np.frombuffer(base64.b64decode(a["w"]), "<f4").reshape(-1, 4)
        jb, wb = np.frombuffer(base64.b64decode(b["j"]), "<u2").reshape(-1, 4), np.frombuffer(base64.b64decode(b["w"]), "<f4").reshape(-1, 4)
        if ja.shape == jb.shape:
            sa = np.zeros((len(ja), len(bones)), np.float32)
            sb = np.zeros_like(sa)
            np.add.at(sa, (np.arange(len(ja))[:, None], ja), wa)
            np.add.at(sb, (np.arange(len(jb))[:, None], jb), wb)
            jset += int(np.abs(sa - sb).max() < 1e-5) if len(ja) else 1
    n = len(meshes)
    print("  byte-exact meshes: p %d/%d, i %d/%d, j %d/%d, w %d/%d; max |dp|=%g, max |dw|=%g; same per-bone weights %d/%d"
          % (exact["p"], n, exact["i"], n, exact["j"], n, exact["w"], n, stats["p"], stats["w"], jset, n))
    ok &= exact["i"] == n and stats["p"] < 1e-4 and jset == n
    bone_index = {b["name"]: i for i, b in enumerate(bones)}
    for p in sorted(glob.glob(os.path.join(glob.escape(raw), "*.nuanmb"))):
        key = motion_key(p)
        rp = os.path.join(rig, slug, key + ".js")
        if key == "model" or not os.path.exists(rp):
            continue
        refc = read_blob(rp)
        if motion_key(refc["path"]) != key or not refc["source"].startswith("Ultimate"):
            print("motion %-14s skipped (existing clip is from %s)" % (key, refc["source"]))
            continue
        clip, _ = build_motion(ssbh.anim_data.read_anim(p), bone_index)
        meta = clip["frames"] == refc["frames"] and clip["visibility"] == refc["visibility"] and \
            [(t["bone"], t["count"], t["compensate"], t["flags"]) for t in clip["tracks"]] == \
            [(t["bone"], t["count"], t["compensate"], t["flags"]) for t in refc["tracks"]]
        d = 0.0
        if meta:
            for a, b in zip(clip["tracks"], refc["tracks"]):
                d = max(d, float(np.abs(np.frombuffer(base64.b64decode(a["values"]), "<f4") -
                                        np.frombuffer(base64.b64decode(b["values"]), "<f4")).max()))
        print("motion %-14s frames/visibility/track headers equal=%s, max value diff=%g" % (key, meta, d))
        ok &= meta and d < 1e-5
    print("VALIDATION", "PASS" if ok else "FAIL")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["export", "remodel", "validate", "check"])
    ap.add_argument("slugs", nargs="*")
    ap.add_argument("--mods")
    ap.add_argument("--rig", required=True)
    ap.add_argument("--slug")
    ap.add_argument("--raw")
    ap.add_argument("--report", help="write the export report (JSON) here")
    a = ap.parse_intermixed_args()
    if a.cmd == "validate":
        sys.exit(0 if validate(a.rig, a.slug, a.raw) else 1)
    slugs = a.slugs or list(MODEL_SWAPS if a.cmd == "remodel" else FIGHTERS)
    if a.cmd == "check":
        bad = 0
        man = read_manifest(a.rig)
        for s in slugs:
            errs = check_slug(a.rig, s)
            if man.get(s) != json.load(open(os.path.join(a.rig, s, "index.json"))):
                errs.append("manifest entry differs from index.json")
            print(s, "OK" if not errs else errs[:10])
            bad += bool(errs)
        sys.exit(1 if bad else 0)
    man = read_manifest(a.rig)
    reports = []
    for s in slugs:
        r = (remodel_fighter if a.cmd == "remodel" else export_fighter)(s, a.mods, a.rig, man)
        reports.append(r)
        print(json.dumps(r, ensure_ascii=False))
        sys.stdout.flush()
    write_manifest(a.rig, man)
    if a.report:
        json.dump(reports, open(a.report, "w"), indent=1)


if __name__ == "__main__":
    main()
