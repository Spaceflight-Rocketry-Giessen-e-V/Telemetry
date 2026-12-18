"""The patch antenna's fab package -- Gerbers and drill, zipped -- in one command.

    python fab.py                     fab/GRBR/<date>/patch_antenna_gerbers_<date>.zip
    python fab.py --compare OLD.zip   ... and set the new archive against an older one
    python fab.py --selftest          the checks, tried on boards made to fail them

Needs only Python's standard library and KiCad's own command line, kicad-cli.
The openEMS environment of the simulation is not needed.

WHAT A RUN DOES, IN ORDER

  1. finds kicad-cli: --cli, then $KICAD_CLI, then PATH, then the standard
     install folders (the newest KiCad wins);
  2. runs kicad-cli's design rule check and reports every finding. The few
     this board has on purpose are listed in ACCEPTED with their reason;
     any other error, or an ACCEPTED entry that no longer matches a
     finding, stops the run (--anyway writes the package all the same and
     says so in the report);
  3. plots the layers this two-layer board really has (LAYERS), and the
     drill as Excellon with plated and non-plated holes in separate files;
  4. moves the drill maps out of the set. A drill map is a drawing for a
     person, and a gerber that is not a layer, sitting among the layers, is
     a file a fab's CAM operator can assign to one;
  5. checks the project's one deliberate mask choice: the WHOLE top copper
     is free of solder mask. The FDTD model is bare copper; mask over the
     patch would pull the resonance down by 5-10 MHz (src/kicad_export.py).
     It is read from the plotted gerbers, not from the board file, because
     the gerbers are what the fab gets;
  6. zips the set under a dated name, and sets it against the tracked plot
     in fab/gerbers/ and against any --compare archive, read the same way:
     layers, drill holes, outline, geometry.

HOW IT FITS WITH THE OTHER FAB FILES. fab/export_gerbers.ps1 re-plots the
tracked set fab/gerbers/ and zips it as fab/patch_antenna_gerbers.zip (the
set JLCPCB processed in August 2026); fab/hooks/pre-commit refuses a commit
that changes the board without that re-plot; docs/fab_order.md is the order
form. fab.py is the check before an order: it plots a fresh set of its own,
and when the tracked plot no longer matches it on a fab layer, in the
holes or in the outline, it says so and names export_gerbers.ps1 (the run
itself still passes, because the new package is right).

WHAT IT NEVER DOES. It writes only into a new folder under fab/GRBR/ (git
ignores GRBR/), never into one that exists, and it never writes to the
board file, to fab/gerbers/ or to the archives already in fab/: it hashes
them before and after the run and says so.

HOW THIS SET DIFFERS FROM THE ONE IN fab/gerbers/, on purpose:
  - no F.Fab gerber (nor the Courtyard and Margin ones that older sets
    carried). They are drawings for people, and a fab makes none of them;
  - the drill comes as two files, PTH and NPTH, where export_gerbers.ps1
    writes one mixed file. NPTH is empty: the four M3 holes are circles on
    Edge.Cuts, so the fab routes (or drills) them from the outline.
"""
import argparse
import datetime
import glob
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FAB = os.path.join(HERE, "fab")
BOARD = os.path.join(FAB, "patch_antenna.kicad_pcb")
OUT_BASE = os.path.join(FAB, "GRBR")
TRACKED = os.path.join(FAB, "gerbers")      # the plot kept in git (export_gerbers.ps1)
NAME = "patch_antenna"

# THE LAYERS THIS BOARD HAS, named as KiCad names them. Two copper layers,
# mask and silk on both sides, and the outline. No paste: there is no SMD
# pad, and the SMA is soldered by hand, so no stencil is ordered.
LAYERS = ("F.Cu", "B.Cu", "F.Mask", "B.Mask", "F.SilkS", "B.SilkS", "Edge.Cuts")

# Layers a board may declare that a fab does not make. The board is
# compared with LAYERS and this pattern, so a layer added later (an inner
# copper layer, paste with pads on it) stops the run instead of being left
# out of the package without a word.
DOC_LAYER = re.compile(r"^(?:[FB]\.(?:Fab|CrtYd|Courtyard|Adhes|Adhesive)"
                       r"|(?:Dwgs|Cmts|Eco\d)\.User|Margin|User\.\d+)$")

# What a fab makes, as the layer names this script reads back from gerbers.
MANUFACTURED = set(LAYERS) | {"F.Paste", "B.Paste"}

MAP_SUFFIX = "-drl_map.gbr"

# THE DESIGN RULE FINDINGS THIS BOARD HAS ON PURPOSE. Each is matched by
# its type and by the position of the board item it is about, so the same
# kind of finding anywhere else is still new.
#
# The copper ones are the edge-launch SMA and the ground plane: both are
# meant to reach the board edge. A fab pulls copper back from a routed edge
# anyway. JLCPCB's CAM data for this board (patch_antenna_gerbers_Y51.zip)
# shows it did: 0.2 mm on both layers, and a 3.65 mm clearing around each
# M3 hole, which it drilled at 3.25 mm.
ACCEPTED = (
    ("copper_edge_clearance", (79.695, 160.0),
     "SMA centre-tab land: an edge-launch land runs to the board edge"),
    ("copper_edge_clearance", (75.05, 160.0),
     "SMA ground land, left: runs to the edge for the connector's ground leg"),
    ("copper_edge_clearance", (83.55, 160.0),
     "SMA ground land, right: runs to the edge for the connector's ground leg"),
    ("copper_edge_clearance", (0.0, 0.0),
     ("bottom ground plane: the full 160 mm square, so it meets the edge and "
      "overhangs the 6 mm corner radii")),
    ("silk_edge_clearance", (8.0, 152.0),
     ("back-silk sunburst around the bottom-left M3 hole: the hole cuts its "
      "centre on purpose")),
)

GLOSS = {
    "copper_edge_clearance": "copper closer to the board edge than the rule",
    "silk_edge_clearance": "silkscreen cut by the board edge or a hole",
    "silk_over_copper": "silkscreen over exposed copper",
    "silk_overlap": "silkscreen over silkscreen",
    "clearance": "copper too close to other copper",
    "hole_clearance": "hole too close to copper or another hole",
    "unconnected_items": "a net with no copper between its items",
}


class Unsupported(Exception):
    """A gerber construct the mask check cannot read, so it cannot vouch for it."""


def rel(path, base=HERE):
    """`path` relative to the patch folder, for the report.

    ON ANOTHER DRIVE THERE IS NO RELATIVE PATH: os.path.relpath raises
    ValueError on Windows when --out or a --compare archive is on, say, C:
    while the repo is on D:, which used to end the run after the plot with
    no zip and no report. Such a path is given in full instead.
    """
    try:
        return os.path.relpath(path, base)
    except ValueError:
        return os.path.abspath(path)


class Log:
    """Prints a line and keeps it for the report file."""

    def __init__(self, quiet=False):
        self.lines = []
        self.quiet = quiet

    def __call__(self, text=""):
        if not self.quiet:
            print(text)
        self.lines.append(text)

    def save(self, path):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(self.lines) + "\n")


# ── kicad-cli ────────────────────────────────────────────────────────────


def _version_key(path):
    got = re.search(r"[\\/]KiCad[\\/]([\d.]+)[\\/]", path)
    if not got:
        return (0,)
    return tuple(int(p) for p in got.group(1).split(".") if p.isdigit())


def find_cli(explicit=None):
    """kicad-cli from --cli, $KICAD_CLI, PATH or the standard installs."""
    if explicit:
        if not os.path.isfile(explicit):
            raise SystemExit("--cli %s: no such file" % explicit)
        return explicit
    tried = []
    env = os.environ.get("KICAD_CLI")
    if env:
        tried.append(env)
    on_path = shutil.which("kicad-cli")
    if on_path:
        tried.append(on_path)
    installs = []
    for var in ("ProgramFiles", "ProgramW6432", "LOCALAPPDATA"):
        root = os.environ.get(var)
        if not root:
            continue
        for pattern in (("KiCad", "*", "bin", "kicad-cli.exe"),
                        ("Programs", "KiCad", "*", "bin", "kicad-cli.exe")):
            installs += glob.glob(os.path.join(root, *pattern))
    tried += sorted(set(installs), key=_version_key, reverse=True)
    tried += ["/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli",
              "/usr/bin/kicad-cli", "/usr/local/bin/kicad-cli"]
    for path in tried:
        if os.path.isfile(path):
            return path
    raise SystemExit("kicad-cli not found: install KiCad 8 or newer, put "
                     "kicad-cli on PATH, or pass --cli PATH")


class CliError(SystemExit):
    """kicad-cli ended with an error. A SystemExit, so that a failure before
    the run has a report still ends the script with the message; main() catches
    it once the run has one, and saves the report and checks SAFETY."""


def run_cli(cli, args):
    """Runs kicad-cli without a window and returns what it printed."""
    flags = 0x08000000 if os.name == "nt" else 0      # CREATE_NO_WINDOW
    done = subprocess.run([cli] + args, capture_output=True, check=False,
                          creationflags=flags)
    said = (done.stdout + done.stderr).decode("utf-8", "replace")
    if done.returncode:
        sys.stderr.write(said)
        raise CliError("kicad-cli failed: " + " ".join(args[:3]))
    return said


def cli_version(cli):
    said = run_cli(cli, ["version"]).strip()
    got = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", said)
    if not got or int(got.group(1)) < 8:
        raise SystemExit("kicad-cli %r is older than KiCad 8" % said)
    return got.group(0)


# ── the board ────────────────────────────────────────────────────────────


def layer_plan(text):
    """Which declared layers are plotted and which are left out, and why.

    Returns (left_out, problems). A problem stops the run.
    """
    block = re.search(r"\(layers((?:\s*\(\d+\s+\"[^\"]+\"[^()]*\))+)\s*\)", text)
    if not block:
        return [], ["no (layers ...) block found in the board file"]
    declared = re.findall(r"\(\d+\s+\"([^\"]+)\"", block.group(1))
    left_out, problems = [], []
    for name in declared:
        if name in LAYERS:
            continue
        if DOC_LAYER.match(name):
            left_out.append(name)
        elif name in ("F.Paste", "B.Paste"):
            if text.count('"%s"' % name) > 1:
                problems.append("%s has items on it: add it to LAYERS" % name)
            else:
                left_out.append(name)
        else:
            problems.append("the board has layer %s, which fab.py neither "
                            "plots nor leaves out on purpose" % name)
    for name in LAYERS:
        if name not in declared:
            problems.append("fab.py plots %s, which the board does not have"
                            % name)
    return left_out, problems


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def protected():
    """The files this script must leave as they are: the board and the archives."""
    paths = ([BOARD] + glob.glob(os.path.join(FAB, "*.zip"))
             + glob.glob(os.path.join(HERE, "*.zip"))
             + glob.glob(os.path.join(FAB, "gerbers", "*")))
    return {p: sha256(p) for p in sorted(set(paths)) if os.path.isfile(p)}


def still_protected(before, log):
    changed = [p for p, h in before.items()
               if not os.path.isfile(p) or sha256(p) != h]
    if changed:
        for p in changed:
            log("  CHANGED OR GONE: %s" % rel(p))
        return False
    log("  untouched: the board file and %d existing archive files "
        "(hashed before and after)" % (len(before) - 1))
    return True


def new_run_dir(base, day):
    """A folder that did not exist before: <day>, else <day>_2, <day>_3 ..."""
    os.makedirs(base, exist_ok=True)
    for n in range(1, 100):
        tag = day if n == 1 else "%s_%d" % (day, n)
        path = os.path.join(base, tag)
        try:
            os.mkdir(path)
        except FileExistsError:
            continue
        return path, tag
    raise SystemExit("99 runs today already in %s" % base)


# ── design rule check ────────────────────────────────────────────────────


def accepted_match(kind, items):
    """The index of the ACCEPTED entry that covers this finding, or None."""
    for k, (a_kind, (ax, ay), _) in enumerate(ACCEPTED):
        if a_kind != kind:
            continue
        for item in items:
            pos = item.get("pos") or {}
            if (abs(pos.get("x", 1e9) - ax) < 0.002
                    and abs(pos.get("y", 1e9) - ay) < 0.002):
                return k
    return None


def drc(report, log):
    """Reads kicad-cli's DRC report. True when nothing new is an error and
    every ACCEPTED entry still matches a finding.

    AN ACCEPTANCE THAT MATCHES NOTHING IS STALE, and it fails the run like
    a new error: left in place it is permission for the next finding that
    happens to land on the same spot.
    """
    with open(report, encoding="utf-8") as f:
        body = json.load(f)
    found = body.get("violations", [])
    unconnected = body.get("unconnected_items", [])
    errors = sum(1 for v in found if v.get("severity") == "error")
    log("  %d findings (%d errors, %d warnings), %d unconnected items"
        % (len(found), errors, len(found) - errors, len(unconnected)))
    bad, used = len(unconnected), set()
    for v in found:
        kind = v.get("type", "unnamed")
        items = v.get("items", [])
        where = ", ".join("(%.3f, %.3f)" % (i.get("pos", {}).get("x", 0),
                                            i.get("pos", {}).get("y", 0))
                          for i in items)
        k = accepted_match(kind, items)
        severity = v.get("severity", "?")
        log("    %-7s %-22s at %s" % (severity, kind, where))
        log("            %s" % GLOSS.get(kind, kind.replace("_", " ")))
        if k is not None:
            used.add(k)
            log("            on purpose: %s" % ACCEPTED[k][2])
        else:
            log("            NEW: not in fab.ACCEPTED")
            if severity == "error":
                bad += 1
    for k, (kind, (ax, ay), _) in enumerate(ACCEPTED):
        if k not in used:
            log("    STALE   fab.ACCEPTED has %s at (%.3f, %.3f), which the "
                "check no longer finds: remove the entry" % (kind, ax, ay))
            bad += 1
    return bad == 0


# ── gerber reading ───────────────────────────────────────────────────────


def _tokens(text):
    """(extended, body) for each %...% block and each *-ended word."""
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in " \r\n\t":
            i += 1
            continue
        if c == "%":
            j = text.find("%", i + 1)
            if j < 0:
                return
            yield True, text[i + 1:j]
            i = j + 1
        else:
            j = text.find("*", i)
            if j < 0:
                return
            yield False, text[i:j].strip()
            i = j + 1


_OP = re.compile(r"^(?:G0?([123]))?(?:X([+-]?\d+))?(?:Y([+-]?\d+))?"
                 r"(?:I([+-]?\d+))?(?:J([+-]?\d+))?(?:D0?([123]))?$")


def parse_gerber(text):
    """The objects of a gerber file, in mm.

    regions  [(points, dark)]      filled contours (arcs sampled)
    flashes  [(dcode, x, y, dark)]
    strokes  [(dcode, segment, dark)], segment ("line", a, b) or
             ("arc", a, b, centre, clockwise)
    """
    g = dict(function=None, file_polarity=None, apertures={}, regions=[],
             flashes=[], strokes=[], transforms=False)
    dec, unit, seen_fs = 6, 1.0, False
    x = y = 0.0
    dcode, mode, last_d, dark = None, 1, 1, True
    region, contour = False, []

    def num(s, last):
        return last if s is None else int(s) / 10.0 ** dec * unit

    def close():
        if len(contour) >= 3:
            g["regions"].append((list(contour), dark))

    for ext, body in _tokens(text):
        if ext:
            for stmt in body.split("*"):
                stmt = stmt.strip()
                got = re.match(r"^FS([LT]?)([AI]?)X(\d)(\d)Y(\d)(\d)$", stmt)
                if got:
                    # Only leading-zero absolute coordinates are read. A
                    # trailing-zero (FST) file writes its numbers with the
                    # zeros at the end dropped, so reading them as leading-zero
                    # gives wrong coordinates, not an error.
                    if got.group(1) != "L" or got.group(2) != "A":
                        raise Unsupported(
                            "coordinate format %s: only leading-zero absolute "
                            "(FSLA) is read" % stmt)
                    if got.group(4) != got.group(6):
                        raise Unsupported("coordinate format %s: X and Y "
                                          "decimals differ" % stmt)
                    dec, seen_fs = int(got.group(4)), True
                elif stmt.startswith("FS"):
                    raise Unsupported("coordinate format %s not understood" % stmt)
                elif stmt == "MOMM":
                    unit = 1.0
                elif stmt == "MOIN":
                    unit = 25.4
                elif stmt in ("LPD", "LPC"):
                    dark = stmt == "LPD"
                elif stmt.startswith(("LR", "LM", "LS")):
                    if stmt not in ("LR0", "LR0.0", "LMN", "LS1", "LS1.0"):
                        g["transforms"] = True
                elif stmt.startswith("TF.FileFunction,"):
                    g["function"] = stmt.split(",", 1)[1]
                elif stmt.startswith("TF.FilePolarity,"):
                    g["file_polarity"] = stmt.split(",", 1)[1]
                else:
                    got = re.match(r"^ADD(\d+)([A-Za-z_.$][\w.$]*),?(.*)$", stmt)
                    if got:
                        params = []
                        for p in got.group(3).split("X") if got.group(3) else []:
                            try:
                                params.append(float(p) * unit)
                            except ValueError:
                                params.append(p)
                        g["apertures"][int(got.group(1))] = (got.group(2), params)
            continue
        word = body
        if not word or word.startswith("G04"):
            continue
        if word in ("M02", "M00"):
            break
        got = re.match(r"^(?:G5[45])?D(\d+)$", word)
        if got and int(got.group(1)) >= 10:
            dcode = int(got.group(1))
            continue
        if word == "G36":
            region, contour = True, []
            continue
        if word == "G37":
            close()
            region, contour = False, []
            continue
        if word in ("G74", "G91"):
            raise Unsupported("%s (single-quadrant arcs or relative "
                              "coordinates)" % word)
        if word in ("G75", "G90", "G70", "G71"):
            if word == "G70":
                unit = 25.4
            elif word == "G71":
                unit = 1.0
            continue
        got = _OP.match(word)
        if not got or not any(got.groups()):
            continue
        if got.group(1):
            mode = int(got.group(1))
        if not any(got.groups()[1:]):
            continue
        nx, ny = num(got.group(2), x), num(got.group(3), y)
        d = int(got.group(6)) if got.group(6) else last_d
        last_d = d
        if d == 2:
            if region:
                close()
                contour = [(nx, ny)]
        elif d == 1:
            if mode == 1:
                seg = ("line", (x, y), (nx, ny))
            else:
                i = num(got.group(4), 0.0) if got.group(4) else 0.0
                j = num(got.group(5), 0.0) if got.group(5) else 0.0
                seg = ("arc", (x, y), (nx, ny), (x + i, y + j), mode == 2)
            if region:
                if not contour:
                    contour = [(x, y)]
                contour += ([seg[2]] if seg[0] == "line"
                            else _arc_points(seg)[1:])
            else:
                g["strokes"].append((dcode, seg, dark))
        elif d == 3:
            g["flashes"].append((dcode, nx, ny, dark))
        x, y = nx, ny
    if not seen_fs:
        raise Unsupported("no coordinate format (FS) statement")
    return g


def _sweep(a0, a1, cw):
    tau = 2 * math.pi
    s = -((a0 - a1) % tau) if cw else (a1 - a0) % tau
    if abs(s) < 1e-9:
        s = -tau if cw else tau
    return s


ARC_STEP = math.radians(3)        # an arc is sampled every 3 degrees


def _arc_points(seg, step=ARC_STEP):
    _, (sx, sy), (ex, ey), (cx, cy), cw = seg
    r = math.hypot(sx - cx, sy - cy)
    a0 = math.atan2(sy - cy, sx - cx)
    s = _sweep(a0, math.atan2(ey - cy, ex - cx), cw)
    n = max(2, math.ceil(abs(s) / step))
    pts = [(cx + r * math.cos(a0 + s * k / n), cy + r * math.sin(a0 + s * k / n))
           for k in range(n + 1)]
    pts[-1] = (ex, ey)
    return pts


def _extent_points(seg):
    """The points that bound a segment: its ends, and an arc's extremes."""
    if seg[0] == "line":
        return [seg[1], seg[2]]
    _, (sx, sy), (ex, ey), (cx, cy), cw = seg
    r = math.hypot(sx - cx, sy - cy)
    a0 = math.atan2(sy - cy, sx - cx)
    s = _sweep(a0, math.atan2(ey - cy, ex - cx), cw)
    pts = [(sx, sy), (ex, ey)]
    tau = 2 * math.pi
    for k in range(4):
        a = k * math.pi / 2
        part = ((a0 - a) % tau) if s < 0 else ((a - a0) % tau)
        if part <= abs(s) + 1e-12:
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def outline(g):
    """Board size and cut-outs from the Edge.Cuts strokes, in mm."""
    segs = [seg for _, seg, _ in g["strokes"]]
    if not segs:
        return None

    def key(p):
        return (round(p[0], 3), round(p[1], 3))

    parent = {}

    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for s in segs:
        parent[find(key(s[1]))] = find(key(s[2]))
    groups = {}
    for s in segs:
        groups.setdefault(find(key(s[1])), []).append(s)
    loops = []
    for members in groups.values():
        pts, ends = [], {}
        for s in members:
            pts += _extent_points(s)
            for p in (key(s[1]), key(s[2])):
                ends[p] = ends.get(p, 0) + 1
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        loops.append(dict(w=max(xs) - min(xs), h=max(ys) - min(ys),
                          closed=all(v % 2 == 0 for v in ends.values())))
    loops.sort(key=lambda lp: lp["w"] * lp["h"], reverse=True)
    return dict(board=loops[0], cutouts=loops[1:])


def _canon_poly(pts):
    p = [(round(x, 4), round(y, 4)) for x, y in pts]
    if len(p) > 1 and p[0] == p[-1]:
        p = p[:-1]
    best = ()
    for seq in (p, p[::-1]):
        if not seq:
            continue
        k = seq.index(min(seq))
        rot = tuple(seq[k:] + seq[:k])
        if not best or rot < best:
            best = rot
    return best


def _canon_seg(seg):
    def r(p):
        return (round(p[0], 4), round(p[1], 4))
    if seg[0] == "line":
        return ("L",) + tuple(sorted((r(seg[1]), r(seg[2]))))
    a, b = (seg[2], seg[1]) if seg[4] else (seg[1], seg[2])
    return ("A", r(a), r(b), r(seg[3]))


def _ap_sig(g, code):
    shape, params = g["apertures"].get(code, ("?", []))
    return (shape, tuple(round(p, 4) if isinstance(p, float) else p
                         for p in params))


def fingerprint(g):
    """The geometry of one layer, independent of header, dates and D-codes."""
    items = [("R", dark, _canon_poly(pts)) for pts, dark in g["regions"]]
    items += [("F", dark, _ap_sig(g, c), round(x, 4), round(y, 4))
              for c, x, y, dark in g["flashes"]]
    items += [("S", dark, _ap_sig(g, c), _canon_seg(seg))
              for c, seg, dark in g["strokes"]]
    items.sort(key=repr)
    return hashlib.sha1(repr(items).encode("utf-8")).hexdigest()[:12]


# ── the mask check ───────────────────────────────────────────────────────
#
# WHY IT SAMPLES AND HOW IT CANNOT MISS A GAP. Copper is free of mask when
# every point of it lies in an opening. Without a geometry library the
# check tests points: every vertex, the outline every 0.2 mm, the inside on
# a 0.5 mm grid. A grid alone would miss a sliver of mask narrower than the
# grid, so it also walks the rim of every opening that crosses the copper
# and tests a point 5 um to each side of it: a rim inside the copper is
# either shared with the next opening (both sides open) or the edge of
# mask lying on copper (one side not). And when the gerber holds anything
# it cannot read exactly -- clear polarity, a rotated or macro aperture --
# it says so and fails, rather than pass a board it has not read.


def _bbox(pts, pad=0.0):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)


def _poly(pts):
    pts = list(pts)
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    return ("poly", _bbox(pts), pts)


def _circle(cx, cy, r):
    return ("circle", (cx - r, cy - r, cx + r, cy + r), cx, cy, r)


def _capsule(a, b, r):
    return ("capsule", _bbox([a, b], r), a[0], a[1], b[0], b[1], r)


def _shapes(g, what):
    if g["transforms"]:
        raise Unsupported("%s: rotated, mirrored or scaled apertures" % what)
    out = []
    for pts, dark in g["regions"]:
        if not dark:
            raise Unsupported("%s: clear-polarity region" % what)
        out.append(_poly(pts))
    for code, x, y, dark in g["flashes"]:
        shape, params = g["apertures"].get(code, ("?", []))
        if not dark:
            raise Unsupported("%s: clear-polarity flash" % what)
        if shape == "C" and len(params) == 1:
            if params[0] > 0:
                out.append(_circle(x, y, params[0] / 2))
        elif shape in ("R", "O") and len(params) == 2:
            w, h = params
            if shape == "R" or w == h:
                if shape == "O":
                    out.append(_circle(x, y, w / 2))
                else:
                    out.append(_poly([(x - w / 2, y - h / 2), (x + w / 2, y - h / 2),
                                      (x + w / 2, y + h / 2), (x - w / 2, y + h / 2)]))
            elif w > h:
                out.append(_capsule((x - (w - h) / 2, y), (x + (w - h) / 2, y), h / 2))
            else:
                out.append(_capsule((x, y - (h - w) / 2), (x, y + (h - w) / 2), w / 2))
        else:
            raise Unsupported("%s: flash with aperture %s%s" % (what, shape, params))
    for code, seg, dark in g["strokes"]:
        shape, params = g["apertures"].get(code, ("?", []))
        if not dark:
            raise Unsupported("%s: clear-polarity stroke" % what)
        if shape != "C" or len(params) != 1:
            raise Unsupported("%s: stroke with aperture %s%s" % (what, shape, params))
        r = params[0] / 2
        if r <= 0:
            continue
        pts = [seg[1], seg[2]] if seg[0] == "line" else _arc_points(seg)
        out += [_capsule(a, b, r) for a, b in zip(pts, pts[1:])]
    return out


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _ray(pts, x, y):
    inside, j = False, len(pts) - 1
    for i in range(len(pts)):
        (xi, yi), (xj, yj) = pts[i], pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _edge_dist(pts, x, y):
    return min(_seg_dist(x, y, a[0], a[1], b[0], b[1])
               for a, b in zip(pts, pts[1:] + pts[:1]))


def _contains(s, x, y, tol):
    """Point in shape. tol > 0 counts points that near the rim as in;
    tol < 0 asks for a point at least -tol inside."""
    x0, y0, x1, y1 = s[1]
    if x < x0 - tol or x > x1 + tol or y < y0 - tol or y > y1 + tol:
        return False
    if s[0] == "poly":
        if _ray(s[2], x, y):
            return tol >= 0 or _edge_dist(s[2], x, y) > -tol
        return tol > 0 and _edge_dist(s[2], x, y) <= tol
    if s[0] == "circle":
        return math.hypot(x - s[2], y - s[3]) <= s[4] + tol
    return _seg_dist(x, y, s[2], s[3], s[4], s[5]) <= s[6] + tol


def _rim(s, step):
    """Points on a shape's rim, each with its unit normal (either side)."""
    out = []
    if s[0] == "circle":
        cx, cy, r = s[2], s[3], s[4]
        n = max(16, math.ceil(2 * math.pi * r / step))
        for i in range(n):
            a = 2 * math.pi * (i + 0.5) / n
            out.append((cx + r * math.cos(a), cy + r * math.sin(a),
                        math.cos(a), math.sin(a)))
        return out
    if s[0] == "poly":
        pts = s[2]
        sides = list(zip(pts, pts[1:] + pts[:1]))
    else:
        ax, ay, bx, by, r = s[2:]
        length = math.hypot(bx - ax, by - ay)
        if length == 0:
            return _rim(_circle(ax, ay, r), step)
        ux, uy = (bx - ax) / length, (by - ay) / length
        nx, ny = -uy, ux
        sides = [((ax + nx * r, ay + ny * r), (bx + nx * r, by + ny * r)),
                 ((bx - nx * r, by - ny * r), (ax - nx * r, ay - ny * r))]
        for cx, cy, sign in ((ax, ay, -1), (bx, by, 1)):
            for x, y, mx, my in _rim(_circle(cx, cy, r), step):
                if (mx * ux + my * uy) * sign >= 0:
                    out.append((x, y, mx, my))
    for (ax, ay), (bx, by) in sides:
        length = math.hypot(bx - ax, by - ay)
        if length == 0:
            continue
        n = max(1, math.ceil(length / step))
        nx, ny = (by - ay) / length, -(bx - ax) / length
        for i in range(n):
            t = (i + 0.5) / n
            out.append((ax + t * (bx - ax), ay + t * (by - ay), nx, ny))
    return out


def _samples(s, grid, step):
    pts = [(x, y) for x, y, _, _ in _rim(s, step)]
    if s[0] == "poly":
        pts += s[2]
    elif s[0] == "circle":
        pts.append((s[2], s[3]))
    x0, y0, x1, y1 = s[1]
    nx = max(1, math.ceil((x1 - x0) / grid))
    ny = max(1, math.ceil((y1 - y0) / grid))
    for i in range(nx):
        for j in range(ny):
            x = x0 + (i + 0.5) * (x1 - x0) / nx
            y = y0 + (j + 0.5) * (y1 - y0) / ny
            if _contains(s, x, y, 0.0):
                pts.append((x, y))
    return pts


def _overlap(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def top_copper_unmasked(cu, mask, grid=0.5, step=0.2, tol=0.001, delta=0.005):
    """Is every point of the top copper inside a top mask opening?

    Returns a dict: ok, copper, openings, twins, samples, bad (points in
    KiCad coordinates), why (when it could not read the files).

    THE POLARITY IS PART OF WHAT IS READ. A mask file is read as a negative:
    what is drawn dark is an opening. KiCad says so with
    TF.FilePolarity,Negative; the same drawing in a positive file means mask
    where the opening is read, so the check would pass the one board it must
    fail. A file that does not state its polarity is refused the same way.
    """
    for what, g, want in (("F.Cu", cu, "Positive"), ("F.Mask", mask, "Negative")):
        if g.get("file_polarity") != want:
            return dict(ok=False, bad=[], samples=0,
                        why="%s: TF.FilePolarity is %s, not %s"
                            % (what, g.get("file_polarity") or "missing", want))
    try:
        copper = _shapes(cu, "F.Cu")
        openings = _shapes(mask, "F.Mask")
    except Unsupported as e:
        return dict(ok=False, why=str(e), bad=[], samples=0)
    mask_regions = {_canon_poly(pts) for pts, _ in mask["regions"]}
    twins = sum(1 for pts, _ in cu["regions"] if _canon_poly(pts) in mask_regions)
    samples, bad = 0, []
    for c in copper:
        near = [o for o in openings if _overlap(c[1], o[1])]
        for x, y in _samples(c, grid, step):
            samples += 1
            if not any(_contains(o, x, y, tol) for o in near):
                bad.append((x, y))
        for o in near:
            for x, y, nx, ny in _rim(o, step):
                for sign in (1, -1):
                    qx, qy = x + sign * delta * nx, y + sign * delta * ny
                    if not _contains(c, qx, qy, -delta / 2):
                        continue
                    samples += 1
                    if not any(_contains(p, qx, qy, tol) for p in near):
                        bad.append((qx, qy))
    return dict(ok=not bad and bool(copper), copper=copper, openings=openings,
                twins=twins, regions=len(cu["regions"]), flashes=len(cu["flashes"]),
                samples=samples, bad=[(x, -y) for x, y in bad], why="")


# ── drill reading ────────────────────────────────────────────────────────


def parse_drill(text):
    """Holes of a KiCad Excellon file: [(diameter mm, plated True/False/None)]."""
    tools, holes = {}, []
    file_plating, pending, unit, current = None, None, 1.0, None
    plating = {"Plated": True, "NonPlated": False}
    for raw in text.splitlines():
        ln = raw.strip()
        if not ln:
            continue
        if ln.startswith(";"):
            got = re.search(r"TF\.FileFunction,(\w+)", ln)
            if got:
                file_plating = plating.get(got.group(1))
            got = re.search(r"TA\.AperFunction,(\w+)", ln)
            if got:
                pending = plating.get(got.group(1))
            continue
        if ln.startswith("METRIC"):
            unit = 1.0
        elif ln.startswith("INCH"):
            unit = 25.4
        got = re.match(r"^T(\d+)C([\d.]+)", ln)
        if got:
            tools[int(got.group(1))] = (float(got.group(2)) * unit,
                                        file_plating if pending is None else pending)
            pending = None
            continue
        got = re.match(r"^T(\d+)$", ln)
        if got:
            current = int(got.group(1))
            continue
        if ln[0] in "XY" and current:
            holes.append(tools.get(current, (None, None)))
    return dict(holes=holes, plating=file_plating)


def hole_text(holes):
    if not holes:
        return "none"
    count = {}
    for d, _ in holes:
        count[d] = count.get(d, 0) + 1
    return ", ".join("%d x %.2f mm" % (n, d) for d, n in sorted(count.items()))


# ── reading a whole set ──────────────────────────────────────────────────

_EXT = {".gtl": "F.Cu", ".gbl": "B.Cu", ".gts": "F.Mask", ".gbs": "B.Mask",
        ".gto": "F.SilkS", ".gbo": "B.SilkS", ".gm1": "Edge.Cuts",
        ".gko": "Edge.Cuts", ".gtp": "F.Paste", ".gbp": "B.Paste"}
_FUNC = (("copper,l1,top", "F.Cu"), ("soldermask,top", "F.Mask"),
         ("soldermask,bot", "B.Mask"), ("legend,top", "F.SilkS"),
         ("legend,bot", "B.SilkS"), ("paste,top", "F.Paste"),
         ("paste,bot", "B.Paste"), ("profile", "Edge.Cuts"),
         ("assemblydrawing,top", "F.Fab"), ("assemblydrawing,bot", "B.Fab"),
         ("drillmap", "drill map"))


# A fab's own CAM archive (JLCPCB's patch_antenna_gerbers_Y51.zip, ok/ folder)
# names its files by layer alone, with no extension and no FileFunction:
# tl/bl copper, ts/bs mask, to/bo silk, ko outline (the routed board edge,
# which the fab draws as its own layer) and drl, the drill as a gerber of
# flashes. Their geometry is the fab's rework of the order (macros, inches),
# so a comparison with such a set shows differences in geometry; what they
# give is the layers, the holes and the outline.
_CAM = {"tl": "F.Cu", "bl": "B.Cu", "ts": "F.Mask", "bs": "B.Mask",
        "to": "F.SilkS", "bo": "B.SilkS", "ko": "Edge.Cuts", "drl": "drill"}


def layer_name(base, function):
    f = (function or "").lower()
    if base.endswith(MAP_SUFFIX):
        return "drill map"
    if not f and "." not in base and base.lower() in _CAM:
        return _CAM[base.lower()]
    if re.match(r"copper,l\d+,bot", f):
        return "B.Cu"
    if re.match(r"copper,l\d+,inr", f):
        return "inner copper " + function
    for prefix, name in _FUNC:
        if f.startswith(prefix):
            return name
    ext = os.path.splitext(base)[1].lower()
    if not f and ext in _EXT:
        return _EXT[ext]
    got = re.search(r"-([A-Za-z0-9_]+)\.\w+$", base)
    return got.group(1).replace("_", ".", 1) if got else base


def read_set(path):
    """{file name: text} of a zip or a folder, and when it was made."""
    files, made = {}, None
    if os.path.isdir(path):
        for name in sorted(os.listdir(path)):
            full = os.path.join(path, name)
            if os.path.isfile(full):
                with open(full, encoding="utf-8", errors="replace") as f:
                    files[name] = f.read()
                stamp = datetime.datetime.fromtimestamp(os.path.getmtime(full))
                made = max(made, stamp) if made else stamp
        return files, made
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            files[info.filename] = z.read(info).decode("utf-8", "replace")
            stamp = datetime.datetime(*info.date_time)
            made = max(made, stamp) if made else stamp
    return files, made


def summarize(path):
    files, made = read_set(path)
    s = dict(path=path, made=made, files=sorted(files), layers={}, drills=[],
             maps=[], job=[], other=[], unread=[])
    for name in sorted(files):
        text, base = files[name], name.replace("\\", "/").split("/")[-1]
        if text.lstrip().startswith("M48"):
            d = parse_drill(text)
            d["file"] = base
            s["drills"].append(d)
        elif base.endswith(".gbrjob"):
            s["job"].append(base)
        elif "%FS" in text[:4000]:
            try:
                g = parse_gerber(text)
            except Unsupported as e:
                s["unread"].append("%s (%s)" % (base, e))
                continue
            layer = layer_name(base, g["function"])
            if layer == "drill map":
                s["maps"].append(base)
                continue
            if layer == "drill":
                # a drill given as a gerber: one flash per hole, plating unstated
                holes = []
                for code, _, _, dark in g["flashes"]:
                    shape, params = g["apertures"].get(code, ("?", []))
                    if dark and shape == "C" and params and params[0] > 0:
                        holes.append((params[0], None))
                if len(holes) != len(g["flashes"]) or g["strokes"] or g["regions"]:
                    s["unread"].append("%s (a drill gerber with anything but "
                                       "round flashes)" % base)
                    continue
                s["drills"].append(dict(holes=holes, plating=None, file=base))
                continue
            g["file"] = base
            s["layers"][layer] = g
        else:
            s["other"].append(base)
    edge = s["layers"].get("Edge.Cuts")
    s["outline"] = outline(edge) if edge else None
    s["holes"] = [h for d in s["drills"] for h in d["holes"]]
    return s


def outline_text(o):
    if not o:
        return "no outline"
    b = o["board"]
    text = "%.2f x %.2f mm%s" % (b["w"], b["h"], "" if b["closed"] else " (NOT CLOSED)")
    if o["cutouts"]:
        sizes = {}
        for c in o["cutouts"]:
            k = "%.2f x %.2f mm" % (c["w"], c["h"])
            sizes[k] = sizes.get(k, 0) + 1
        text += ", %d cut-outs (%s)" % (len(o["cutouts"]), ", ".join(
            "%d x %s" % (n, k) for k, n in sorted(sizes.items())))
    return text


def plated_text(holes):
    groups = ((True, "plated"), (False, "non-plated"), (None, "plating unstated"))
    parts = []
    for flag, word in groups:
        these = [h for h in holes if h[1] is flag]
        if these or flag is not None:
            parts.append("%s %d (%s)" % (word, len(these), hole_text(these)))
    return "; ".join(parts)


def layer_stats(g):
    return "%d regions, %d flashes, %d strokes" % (
        len(g["regions"]), len(g["flashes"]), len(g["strokes"]))


def describe(s, log):
    fab = [n for n in LAYERS if n in s["layers"]]
    rest = sorted(n for n in s["layers"] if n not in MANUFACTURED)
    log("    files         %d: %s" % (len(s["files"]), ", ".join(
        f.replace("\\", "/").split("/")[-1] for f in s["files"])))
    log("    fab layers    %s" % ", ".join(fab))
    if rest:
        log("    other layers  %s (a fab makes none of these)" % ", ".join(rest))
    for d in s["drills"]:
        log("    drill         %s: %s" % (d["file"], plated_text(d["holes"])))
    log("    outline       %s" % outline_text(s["outline"]))
    if s["maps"]:
        log("    drill maps    %s" % ", ".join(s["maps"]))
    for what in s["unread"]:
        log("    NOT READ      %s: its layer is missing from what follows" % what)


def _hole_key(holes):
    return sorted((-1.0 if d is None else round(d, 3), str(p)) for d, p in holes)


def compare(new, ref, log):
    """Logs `ref` against this run's set and returns what differs in what a
    fab makes: fab layers, holes, outline, geometry ([] when nothing).
    Drawings left out and how the drill is split into files do not count."""
    log("")
    log("  AGAINST %s (made %s)" % (rel(ref["path"]),
                                   ref["made"].strftime("%Y-%m-%d %H:%M") if ref["made"] else "?"))
    describe(ref, log)
    differs = []
    if ref["unread"]:
        differs.append("unreadable files")
    a, b = set(new["layers"]), set(ref["layers"])
    fab_a, fab_b = a & MANUFACTURED, b & MANUFACTURED
    log("    -- differences, this run against it --")
    if fab_a == fab_b:
        log("    fab layers    same %d" % len(fab_a))
    else:
        log("    fab layers    only here: %s; only there: %s" % (
            ", ".join(sorted(fab_a - fab_b)) or "-", ", ".join(sorted(fab_b - fab_a)) or "-"))
        differs.append("fab layers")
    dropped = sorted((b - MANUFACTURED) - (a - MANUFACTURED))
    if dropped:
        log("    not carried   %s (drawings, not made)" % ", ".join(dropped))
    same_holes = _hole_key(new["holes"]) == _hole_key(ref["holes"])
    log("    holes         %shere %d (%s) / there %d (%s)" % (
        "same: " if same_holes else "DIFFERENT: ",
        len(new["holes"]), plated_text(new["holes"]), len(ref["holes"]), plated_text(ref["holes"])))
    if not same_holes:
        differs.append("holes")
    log("    drill files   here %s / there %s" % (
        ", ".join(d["file"] for d in new["drills"]) or "-",
        ", ".join(d["file"] for d in ref["drills"]) or "-"))
    oa, ob = outline_text(new["outline"]), outline_text(ref["outline"])
    log("    outline       %s" % ("same: " + oa if oa == ob else "here %s / there %s" % (oa, ob)))
    if oa != ob:
        differs.append("outline")
    for name in LAYERS:
        if name in new["layers"] and name in ref["layers"]:
            ga, gb = new["layers"][name], ref["layers"][name]
            if fingerprint(ga) == fingerprint(gb):
                log("    %-13s same geometry" % name)
            else:
                log("    %-13s DIFFERENT geometry: here %s / there %s" % (
                    name, layer_stats(ga), layer_stats(gb)))
                differs.append(name)
    return differs


def references(given, tracked=TRACKED):
    """The sets to compare with: the tracked plot first (when it is there),
    then each --compare path, each once, as absolute paths."""
    out = []
    for path in ([tracked] if os.path.isdir(tracked) else []) + list(given):
        full = os.path.normcase(os.path.abspath(path))
        if full not in (os.path.normcase(p) for p in out):
            out.append(os.path.abspath(path))
    return out


# ── the run ──────────────────────────────────────────────────────────────


def export(cli, where, log):
    """Plots the layers and the drill into `where`, and sets the drill maps aside."""
    gerber = os.path.join(where, "gerber")
    maps = os.path.join(where, "drill-map")
    os.mkdir(gerber)
    os.mkdir(maps)
    # --disable-aperture-macros draws any rounded or custom pad as a plain
    # region, which the mask check can read. This board has no such pad,
    # so the files are the same either way.
    run_cli(cli, ["pcb", "export", "gerbers", "--output", gerber,
                  "--layers", ",".join(LAYERS), "--disable-aperture-macros",
                  BOARD])
    run_cli(cli, ["pcb", "export", "drill", "--output", gerber,
                  "--format", "excellon", "--excellon-units", "mm",
                  "--excellon-separate-th", "--generate-map",
                  "--map-format", "gerberx2", BOARD])
    aside = []
    for name in sorted(os.listdir(gerber)):
        if name.endswith(MAP_SUFFIX):
            shutil.move(os.path.join(gerber, name), os.path.join(maps, name))
            aside.append(name)
    log("  %d files plotted, %d drill maps kept beside the set in %s"
        % (len(os.listdir(gerber)), len(aside), rel(maps)))
    return gerber


def package_problems(s):
    """What makes a plotted set not the one this board needs."""
    problems = []
    for name in LAYERS:
        if name not in s["layers"]:
            problems.append("layer %s was not plotted" % name)
    for name in s["layers"]:
        if name not in LAYERS:
            problems.append("unexpected layer %s in the set" % name)
    if s["maps"]:
        problems.append("drill maps in the set: " + ", ".join(s["maps"]))
    kinds = sorted(str(d["plating"]) for d in s["drills"])
    if kinds != ["False", "True"]:
        problems.append("expected one PTH and one NPTH drill file, got %s"
                        % ", ".join(d["file"] for d in s["drills"]))
    if not s["outline"] or not s["outline"]["board"]["closed"]:
        problems.append("the board outline is missing or not closed")
    for what in s.get("unread", []):
        problems.append("a plotted file could not be read: " + what)
    return problems


def make_zip(src, path):
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as z:   # "x": never overwrite
        for name in sorted(os.listdir(src)):
            z.write(os.path.join(src, name), name)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description="Gerbers + drill of the patch antenna, zipped.")
    ap.add_argument("--cli", help="path to kicad-cli (default: found by itself)")
    ap.add_argument("--out", default=OUT_BASE, help="where the dated run folder goes")
    ap.add_argument("--compare", action="append", default=[], metavar="ZIP_OR_FOLDER",
                    help="an earlier archive to set the new one against (repeatable)")
    ap.add_argument("--anyway", action="store_true",
                    help="write the package despite new DRC errors (reported)")
    ap.add_argument("--selftest", action="store_true", help="test the checks and exit")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not os.path.isfile(BOARD):
        sys.stderr.write("no board file at %s\n" % BOARD)
        return 1
    for ref in a.compare:
        if not os.path.exists(ref):
            sys.stderr.write("--compare %s: no such file\n" % ref)
            return 1
    cli = find_cli(a.cli)
    version = cli_version(cli)
    before = protected()
    day = datetime.date.today().isoformat()
    where, tag = new_run_dir(os.path.abspath(a.out), day)
    log = Log()
    report = os.path.join(where, "fab-report.txt")
    log("=" * 78)
    log("PATCH ANTENNA FAB PACKAGE  %s" % tag)
    log("=" * 78)
    log("  board      %s" % rel(BOARD))
    log("  kicad-cli  %s (KiCad %s)" % (cli, version))
    log("  run folder %s" % where)
    return guarded(lambda: build(a, cli, log, before, where, tag, report),
                   log, report, before)


def build(a, cli, log, before, where, tag, report):
    """The run proper. Returns the exit code."""
    with open(BOARD, encoding="utf-8") as f:
        text = f.read()
    left_out, problems = layer_plan(text)
    log("")
    log("LAYERS")
    log("  plotted   %s" % ", ".join(LAYERS))
    if left_out:
        log("  left out  %s (drawings for people, or empty)" % ", ".join(left_out))
    if problems:
        for p in problems:
            log("  PROBLEM   " + p)
        return refuse(log, report, before, "the board's layers changed")

    log("")
    log("DESIGN RULE CHECK (kicad-cli pcb drc)")
    drc_json = os.path.join(where, "drc.json")
    run_cli(cli, ["pcb", "drc", "--format", "json", "--severity-all",
                  "--units", "mm", "--output", drc_json, BOARD])
    if not drc(drc_json, log):
        if not a.anyway:
            return refuse(log, report, before, "new DRC errors or stale "
                          "acceptances (see above; --anyway writes the package "
                          "all the same)")
        log("  OVERRIDDEN with --anyway: the DRC findings above, package "
            "written regardless")

    log("")
    log("PLOT")
    gerber = export(cli, where, log)
    plotted = summarize(gerber)
    problems = package_problems(plotted)

    log("")
    log("TOP COPPER FREE OF SOLDER MASK (read from the plotted gerbers)")
    cu, mask = plotted["layers"].get("F.Cu"), plotted["layers"].get("F.Mask")
    if cu and mask:
        m = top_copper_unmasked(cu, mask)
        if m["why"]:
            log("  CANNOT CHECK: " + m["why"])
            problems.append("the mask check could not read the gerbers")
        else:
            log("  F.Cu: %d regions, %d via pads; F.Mask: %d openings"
                % (m["regions"], m["flashes"], len(m["openings"])))
            log("  %d of %d copper regions have an identical opening"
                % (m["twins"], m["regions"]))
            log("  %d points tested, %d under mask" % (m["samples"], len(m["bad"])))
            if m["ok"]:
                log("  OK: the whole top copper is free of solder mask")
            else:
                for x, y in m["bad"][:5]:
                    log("  under mask at (%.3f, %.3f)" % (x, y))
                problems.append("top copper is under solder mask")
    bmask = plotted["layers"].get("B.Mask")
    if bmask:
        log("  B.Mask: %d openings (the SMA ground lands); the rest of the "
            "bottom is masked" % (len(bmask["regions"]) + len(bmask["flashes"])))

    # WHAT THE JOB FILE TELLS A FAB ABOUT THE MATERIAL. KiCad writes the
    # board's stackup into it. src/kicad_export.py declares one (Nan Ya
    # NP-140F, eps_r 4.15, 2 layers, 1.6 mm, lead-free HASL), so it says so;
    # a board written without a stackup gets KiCad's default FR4 and no
    # finish. JLCPCB takes the order form, not the job file, but a shop that
    # reads it, or a person copying from it, gets the wrong laminate: on
    # KB-6164-class FR4 (eps_r ~4.6) the patch lands ~25 MHz low
    # (docs/fab_order.md, "Laminate").
    job = os.path.join(gerber, NAME + "-job.gbrjob")
    if os.path.isfile(job):
        with open(job, encoding="utf-8") as f:
            spec = json.load(f)
        layers = spec.get("MaterialStackup", [])
        dielectric = sorted({m.get("Material", "?") for m in layers
                             if m.get("Type") == "Dielectric"})
        finish = spec.get("GeneralSpecs", {}).get("Finish")
        log("")
        log("STACKUP (as the job file states it)")
        log("  dielectric %s, finish %s, %.2f mm"
            % (", ".join(dielectric) or "-", finish,
               spec.get("GeneralSpecs", {}).get("BoardThickness", 0)))
        if not any("NP-140F" in m for m in dielectric) or finish in (None, "None"):
            log("  NOTE: the job file does not name NP-140F (eps_r 4.15) and a "
                "surface finish for the bare top copper: the board's stackup "
                "does not declare them (write the board with "
                "src/kicad_export.py, then fab/export_gerbers.ps1), and the "
                "order itself must say them either way")

    if problems:
        log("")
        for p in problems:
            log("  PROBLEM   " + p)
        return refuse(log, report, before, "the plotted set failed its checks")

    archive = os.path.join(where, "%s_gerbers_%s.zip" % (NAME, tag))
    make_zip(gerber, archive)
    new = summarize(archive)
    log("")
    log("ARCHIVE %s" % rel(archive))
    describe(new, log)
    for ref in references(a.compare):
        differs = compare(new, summarize(ref), log)
        if os.path.normcase(ref) == os.path.normcase(os.path.abspath(TRACKED)):
            log("    TRACKED PLOT  " + tracked_verdict(differs))

    log("")
    log("SAFETY")
    safe = still_protected(before, log)
    log.save(report)
    print("  report    %s" % rel(report))
    return 0 if safe else 1


def tracked_verdict(differs):
    """What a comparison with fab/gerbers/ means for the plot kept in git."""
    if not differs:
        return ("fab/gerbers/ is current: the same fab layers, holes and "
                "outline as this run")
    return ("fab/gerbers/ is STALE (%s differ): re-plot it with "
            "fab/export_gerbers.ps1 and commit it with the board"
            % ", ".join(differs))


def refuse(log, report, before, why):
    log("")
    log("NOT WRITING A FAB PACKAGE: " + why)
    still_protected(before, log)
    log.save(report)
    return 1


def guarded(work, log, report, before):
    """Runs `work` (the run, returning its exit code). When kicad-cli fails
    in the middle of it, the run still ends the way a refusal does: the
    report is saved with what happened so far, and the SAFETY check hashes
    the protected files again, instead of the script dying with neither."""
    try:
        return work()
    except CliError as e:
        log("")
        log("  PROBLEM   %s" % e)
        return refuse(log, report, before, "kicad-cli failed (see above)")


# ── self-test ────────────────────────────────────────────────────────────


def _gerber(function, body, polarity="auto", fs="FSLAX46Y46"):
    """A small gerber as KiCad writes it. Its polarity is the one KiCad gives
    the function (positive copper, negative mask, none for the rest) unless
    `polarity` says otherwise (None: no polarity line)."""
    if polarity == "auto":
        low = function.lower()
        polarity = ("Negative" if low.startswith("soldermask")
                    else "Positive" if low.startswith("copper") else None)
    pol = "%%TF.FilePolarity,%s*%%\n" % polarity if polarity else ""
    return ("%%TF.FileFunction,%s*%%\n%s%%%s*%%\n%%MOMM*%%\n"
            "%%ADD10C,0.000000*%%\n%%ADD11C,0.800000*%%\n%%ADD12C,0.100000*%%\n"
            "%%LPD*%%\nG01*\n%sM02*\n" % (function, pol, fs, body))


def _region(*pts):
    xy = ["X%dY%d" % (round(x * 1e6), round(y * 1e6)) for x, y in pts]
    return ("D10*\nG36*\n%sD02*\n" % xy[0]
            + "".join("%sD01*\n" % p for p in xy[1:] + xy[:1]) + "G37*\n")


def _rect(x0, y0, x1, y1):
    return _region((x0, y0), (x1, y0), (x1, y1), (x0, y1))


def selftest():
    """The checks, tried on small boards made to pass and to fail them."""
    copper = parse_gerber(_gerber("Copper,L1,Top", _rect(0, 0, 10, 10)
                                  + "D11*\nX5000000Y5000000D03*\n"))
    cases = (
        ("mask equal to copper passes", _rect(0, 0, 10, 10), True),
        ("no mask opening fails", "", False),
        ("opening 0.1 mm short on one side fails", _rect(0, 0, 9.9, 10), False),
        ("opening in two halves with a 0.05 mm strip of mask fails",
         _rect(0, 0, 5, 10) + _rect(5.05, 0, 10, 10), False),
        ("opening in two halves that meet passes",
         _rect(0, 0, 5, 10) + _rect(5, 0, 10, 10), True),
        ("bigger opening passes", _rect(-1, -1, 11, 11), True),
        ("clear polarity cannot be read, so it fails",
         _rect(0, 0, 10, 10) + "%LPC*%\nD11*\nX1000000Y1000000D03*\n", False),
    )
    failed = 0
    for what, body, want in cases:
        got = top_copper_unmasked(copper, parse_gerber(_gerber("Soldermask,Top", body)))
        fine = got["ok"] == want
        failed += not fine
        print("  %-4s %s" % ("ok" if fine else "FAIL", what))

    def check(what, fine):
        print("  %-4s %s" % ("ok" if fine else "FAIL", what))
        return 0 if fine else 1

    drill = parse_drill("M48\n; #@! TF.FileFunction,MixedPlating,1,2\nMETRIC\n"
                        "; #@! TA.AperFunction,Plated,PTH,ViaDrill\nT1C0.400\n"
                        "; #@! TA.AperFunction,NonPlated,NPTH,ComponentDrill\n"
                        "T2C3.200\n%\nG90\nT1\nX1Y-1\nX2Y-1\nT2\nX8Y-8\nM30\n")
    failed += check("mixed drill file: 2 plated 0.40, 1 non-plated 3.20",
                    sorted(drill["holes"]) == [(0.4, True), (0.4, True), (3.2, False)])
    edge = parse_gerber(_gerber(
        "Profile,NP",
        "D12*\nX6000000Y0D02*\nX154000000Y0D01*\nX160000000Y-6000000D02*\n"
        "X160000000Y-154000000D01*\nX154000000Y-160000000D02*\nX6000000Y-160000000D01*\n"
        "X0Y-154000000D02*\nX0Y-6000000D01*\nG75*\n"
        "X0Y-6000000D02*\nG02*\nX6000000Y0I6000000J0D01*\nG01*\n"
        "X154000000Y0D02*\nG02*\nX160000000Y-6000000I0J-6000000D01*\nG01*\n"
        "X160000000Y-154000000D02*\nG02*\nX154000000Y-160000000I-6000000J0D01*\nG01*\n"
        "X6000000Y-160000000D02*\nG02*\nX0Y-154000000I0J6000000D01*\nG01*\n"
        "X9600000Y-8000000D02*\nG02*\nX6400000Y-8000000I-1600000J0D01*\n"
        "X9600000Y-8000000I1600000J0D01*\nG01*\n"))
    o = outline(edge)
    failed += check("outline: 160 x 160 mm, closed, one 3.2 mm cut-out",
                    abs(o["board"]["w"] - 160) < 1e-6 and abs(o["board"]["h"] - 160) < 1e-6
                    and o["board"]["closed"] and len(o["cutouts"]) == 1
                    and abs(o["cutouts"][0]["w"] - 3.2) < 1e-6)
    failed += check("same geometry, other D-codes: same fingerprint",
                    fingerprint(copper) == fingerprint(parse_gerber(_gerber(
                        "Copper,L1,Top", _rect(0, 0, 10, 10).replace("D10*", "D20*")
                        + "%ADD21C,0.800000*%\nD21*\nX5000000Y5000000D03*\n"))))
    base = tempfile.mkdtemp()
    try:
        first, _ = new_run_dir(base, "2000-01-01")
        second, tag = new_run_dir(base, "2000-01-01")
        failed += check("a second run the same day gets its own folder",
                        first != second and tag == "2000-01-01_2")
    finally:
        shutil.rmtree(base)
    failed += check("accepted DRC finding matches its anchor only",
                    accepted_match("copper_edge_clearance",
                                   [{"pos": {"x": 154.0, "y": 160.0}},
                                    {"pos": {"x": 79.695, "y": 160.0}}]) == 0
                    and accepted_match("copper_edge_clearance",
                                       [{"pos": {"x": 50.0, "y": 160.0}}]) is None
                    and accepted_match("clearance",
                                       [{"pos": {"x": 79.695, "y": 160.0}}]) is None)
    every = [{"type": kind, "severity": "error", "items": [{"pos": {"x": x, "y": y}}]}
             for kind, (x, y), _ in ACCEPTED]
    base = tempfile.mkdtemp()
    try:
        report = os.path.join(base, "drc.json")
        verdicts = []
        for found in (every, every[1:], every + [dict(every[0], type="clearance")]):
            with open(report, "w", encoding="utf-8") as f:
                json.dump({"violations": found, "unconnected_items": []}, f)
            verdicts.append(drc(report, lambda text: None))
        failed += check("DRC: all accepted passes; a stale acceptance or a new "
                        "error fails", verdicts == [True, False, False])
    finally:
        shutil.rmtree(base)

    # PATHS ON ANOTHER DRIVE. --out C:\... or --compare with a download in
    # a download in another drive's user folder, run from the repo on D:, made os.path.relpath
    # raise ValueError: no zip, or no report and no SAFETY check.
    drive = os.path.splitdrive(HERE)[0]
    other = (("R:" if drive.upper() == "Q:" else "Q:") + "\\elsewhere\\set.zip"
             if drive else "/elsewhere/set.zip")
    try:
        far = rel(other)
    except ValueError as e:
        far = "ValueError: %s" % e
    failed += check("a path on another drive is reported in full",
                    (not drive or far == os.path.abspath(other))
                    and rel(BOARD) == os.path.join("fab", NAME + ".kicad_pcb"))
    base = tempfile.mkdtemp()
    try:
        sets = {}
        for tag, cu in (("new", _rect(0, 0, 10, 10)), ("same", _rect(0, 0, 10, 10)),
                        ("other", _rect(0, 0, 9, 10))):
            os.mkdir(os.path.join(base, tag))
            with open(os.path.join(base, tag, NAME + "-F_Cu.gtl"), "w",
                      encoding="utf-8") as f:
                f.write(_gerber("Copper,L1,Top", cu))
            sets[tag] = summarize(os.path.join(base, tag))
        sets["same"]["path"] = other
        lines, got = [], []
        try:
            got.append(compare(sets["new"], sets["same"], lines.append))
            got.append(compare(sets["new"], sets["other"], lines.append))
        except ValueError as e:
            lines.append("ValueError: %s" % e)
        failed += check("compare: a set on another drive is read and named in full",
                        got[:1] == [[]]
                        and any(os.path.abspath(other) in ln for ln in lines))
        failed += check("compare: other top copper differs, so the tracked plot is stale",
                        got[1:] == [["F.Cu"]] and "STALE" in tracked_verdict(got[1])
                        and "current" in tracked_verdict(got[0]))
        new_dir, other_dir = os.path.join(base, "new"), os.path.join(base, "other")
        failed += check("the tracked plot is compared first, and each set once",
                        references([new_dir, other_dir], tracked=new_dir)
                        == [new_dir, other_dir]
                        and references([other_dir], tracked=os.path.join(base, "gone"))
                        == [other_dir])
    finally:
        shutil.rmtree(base)
    failed += _selftest_more()
    print("selftest: %s" % ("all passed" if not failed else "%d FAILED" % failed))
    return 1 if failed else 0


def _check(what, fine):
    print("  %-4s %s" % ("ok" if fine else "FAIL", what))
    return 0 if fine else 1


def _board(names, extra=""):
    """The part of a board file that layer_plan reads."""
    layers = "".join(' (%d "%s" user)\n' % (i, n) for i, n in enumerate(names))
    return "(kicad_pcb\n (layers\n%s )\n%s)\n" % (layers, extra)


def _set_files(skip=(), extra=None, open_edge=False):
    """The files of a plotted set that passes package_problems, by name."""
    side = "D12*\nX0Y0D02*\nX10000000Y0D01*\nX10000000Y-10000000D01*\n"
    edge = side + "X0Y-10000000D01*\n" + ("" if open_edge else "X0Y0D01*\n")
    files = {
        "patch_antenna-F_Cu.gtl": _gerber("Copper,L1,Top", _rect(0, 0, 5, 5)),
        "patch_antenna-B_Cu.gbl": _gerber("Copper,L2,Bot", _rect(0, 0, 5, 5)),
        "patch_antenna-F_Mask.gts": _gerber("Soldermask,Top", _rect(0, 0, 5, 5)),
        "patch_antenna-B_Mask.gbs": _gerber("Soldermask,Bot", ""),
        "patch_antenna-F_Silkscreen.gto": _gerber("Legend,Top", ""),
        "patch_antenna-B_Silkscreen.gbo": _gerber("Legend,Bot", ""),
        "patch_antenna-Edge_Cuts.gm1": _gerber("Profile,NP", edge),
        "patch_antenna-PTH.drl": ("M48\n; #@! TF.FileFunction,Plated,1,2,PTH\n"
                                  "METRIC\nT1C0.400\n%\nG90\nT1\nX1Y-1\nM30\n"),
        "patch_antenna-NPTH.drl": ("M48\n; #@! TF.FileFunction,NonPlated,1,2,NPTH"
                                   "\nMETRIC\n%\nM30\n"),
    }
    for name in skip:
        del files[name]
    files.update(extra or {})
    return files


def _write_set(folder, files):
    os.makedirs(folder)
    for name, text in files.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)
    return folder


def _cam(layer, body):
    """A file as a fab's CAM export writes it: inches, no FileFunction."""
    return ("G04 -- output software:invented cam *\nG04 -- layer:%s*\n*\n"
            "%%FSLAX26Y26*%%\n%%MOIN*%%\n%%ADD10C,0.021654*%%\n"
            "%%ADD11C,0.127953*%%\nG75*\nG90*\n%%LPD*%%\n%sM02*\n" % (layer, body))


def _selftest_more():
    """Layer plan, plotted-set problems, layer names, a fab's CAM set, the
    gerber constructs that are refused, polarity, and a kicad-cli failure."""
    failed = 0
    check = _check

    # layer_plan: which declared layers are plotted, left out, or a problem
    base = list(LAYERS)
    docs = ["F.Fab", "B.Fab", "F.CrtYd", "Margin", "F.Paste", "B.Paste"]
    left_out, problems = layer_plan(_board(base + docs))
    failed += check("layer_plan: the board's own layers plus drawings and "
                    "empty paste are fine, and the drawings are left out",
                    not problems and sorted(left_out) == sorted(docs))
    _, problems = layer_plan(_board(base + ["In1.Cu"]))
    failed += check("layer_plan: a new copper layer stops the run",
                    any("In1.Cu" in p for p in problems))
    _, problems = layer_plan(_board(base + ["F.Paste"], ' (layer "F.Paste")\n'))
    failed += check("layer_plan: paste with items on it stops the run",
                    any("F.Paste has items" in p for p in problems))
    _, problems = layer_plan(_board([n for n in base if n != "B.SilkS"]))
    failed += check("layer_plan: a layer fab.py plots that the board lacks "
                    "stops the run", any("B.SilkS" in p for p in problems))
    _, problems = layer_plan("(kicad_pcb)")
    failed += check("layer_plan: no layers block stops the run",
                    any("no (layers" in p for p in problems))

    # layer_name
    names = (("x-F_Cu.gtl", "Copper,L1,Top", "F.Cu"),
             ("x-B_Cu.gbl", "Copper,L2,Bot", "B.Cu"),
             ("x-In1_Cu.g2", "Copper,L2,Inr", "inner copper Copper,L2,Inr"),
             ("x-F_Mask.gts", "Soldermask,Top", "F.Mask"),
             ("x-Edge_Cuts.gm1", "Profile,NP", "Edge.Cuts"),
             ("x-F_Fab.gbr", "AssemblyDrawing,Top", "F.Fab"),
             ("x-PTH-drl_map.gbr", "Other,Drill map", "drill map"),
             ("x.gbs", None, "B.Mask"),
             ("tl", None, "F.Cu"), ("bl", None, "B.Cu"), ("ko", None, "Edge.Cuts"),
             ("drl", None, "drill"), ("TS", None, "F.Mask"),
             ("tl", "Copper,L1,Top", "F.Cu"), ("x-Dwgs_User.gbr", None, "Dwgs.User"))
    got = [layer_name(b, f) for b, f, _ in names]
    failed += check("layer_name: KiCad function names, plain extensions, a "
                    "fab's extension-less names, drill maps",
                    got == [w for _, _, w in names])

    # a plotted set: package_problems, and summarize reading the files
    base_dir = tempfile.mkdtemp()
    try:
        cases = (
            ("a complete plotted set has no problem", {}, None),
            ("a missing layer", dict(skip=("patch_antenna-B_Silkscreen.gbo",)),
             "layer B.SilkS was not plotted"),
            ("a paste layer in the set",
             dict(extra={"patch_antenna-F_Paste.gtp": _gerber("Paste,Top", "")}),
             "unexpected layer F.Paste"),
            ("a drill map in the set",
             dict(extra={"patch_antenna-PTH-drl_map.gbr":
                         _gerber("Other,Drill map", "")}), "drill maps in the set"),
            ("only one drill file", dict(skip=("patch_antenna-NPTH.drl",)),
             "expected one PTH and one NPTH"),
            ("an open outline", dict(open_edge=True), "not closed"),
            ("a trailing-zero (FST) copper file",
             dict(extra={"patch_antenna-F_Cu.gtl": _gerber(
                 "Copper,L1,Top", _rect(0, 0, 5, 5), fs="FSTAX46Y46")}),
             "could not be read"),
        )
        for n, (what, opts, want) in enumerate(cases):
            s = summarize(_write_set(os.path.join(base_dir, "set%d" % n),
                                     _set_files(**opts)))
            found = package_problems(s)
            failed += check("package_problems: " + what,
                            (not found) if want is None
                            else any(want in p for p in found))
        unread = summarize(os.path.join(base_dir, "set6"))["unread"]
        failed += check("summarize: a trailing-zero file is named as not read, "
                        "not read as leading-zero",
                        len(unread) == 1 and "FST" in unread[0])

        # a fab's CAM set: names with no extension, inches, a drill as a gerber
        ring = ("D10*\nG01*\nX0Y0D02*\nX500000Y0D01*\nX500000Y500000D01*\n"
                "X0Y500000D01*\nX0Y0D01*\n")
        stroke = "D10*\nG01*\nX0Y0D02*\nX100000Y0D01*\n"
        cam = {n: _cam(n, stroke) for n in ("tl", "bl", "ts", "bs", "to", "bo")}
        cam["ko"] = _cam("ko", ring)
        cam["drl"] = _cam("drl", "D10*\nX100000Y100000D03*\nD11*\n"
                          "X200000Y200000D03*\nX300000Y300000D03*\n")
        s = summarize(_write_set(os.path.join(base_dir, "cam"), cam))
        failed += check("a fab's CAM set: seven fab layers recognised",
                        set(s["layers"]) == set(LAYERS) and not s["unread"])
        failed += check("a fab's CAM set: the drill gerber gives its holes in mm "
                        "(inches read), the outline its size",
                        sorted(round(d, 2) for d, _ in s["holes"]) == [0.55, 3.25, 3.25]
                        and s["outline"] and s["outline"]["board"]["closed"]
                        and abs(s["outline"]["board"]["w"] - 12.7) < 1e-6)
        lines = []
        differs = compare(summarize(os.path.join(base_dir, "set0")), s, lines.append)
        failed += check("a CAM set set against a plotted one: layers match, so "
                        "no 'drawings, not made' and no fab layers differ",
                        "fab layers" not in differs
                        and not any("not carried" in ln for ln in lines))
    finally:
        shutil.rmtree(base_dir)

    # constructs the mask check refuses, and the polarity it needs
    cu = parse_gerber(_gerber("Copper,L1,Top", _rect(0, 0, 10, 10)))
    open_all = _rect(0, 0, 10, 10)
    refused = (
        ("a rotated aperture (LR)", "%LR90*%\n" + open_all, "rotated"),
        ("a macro aperture flash",
         open_all + "%ADD13A1TS*%\nD13*\nX5000000Y5000000D03*\n", "flash with aperture"),
        ("a non-round stroke aperture",
         open_all + "%ADD14R,0.5X0.5*%\nD14*\nX0Y0D02*\nX1000000Y0D01*\n",
         "stroke with aperture"),
    )
    for what, body, want in refused:
        got = top_copper_unmasked(cu, parse_gerber(_gerber("Soldermask,Top", body)))
        failed += check("mask check refuses " + what,
                        not got["ok"] and want in got["why"])
    for what, pol, want in (("a positive mask file", "Positive", "Negative"),
                            ("a mask file without polarity", None, "missing")):
        got = top_copper_unmasked(cu, parse_gerber(
            _gerber("Soldermask,Top", open_all, polarity=pol)))
        failed += check("mask check refuses " + what,
                        not got["ok"] and want in got["why"])
    got = top_copper_unmasked(parse_gerber(_gerber(
        "Copper,L1,Top", _rect(0, 0, 10, 10), polarity="Negative")),
        parse_gerber(_gerber("Soldermask,Top", open_all)))
    failed += check("mask check refuses a negative copper file",
                    not got["ok"] and "F.Cu" in got["why"])
    for what, fs in (("trailing-zero (FST)", "FSTAX46Y46"),
                     ("incremental (FSLI)", "FSLIX46Y46"),
                     ("X and Y of different precision", "FSLAX46Y45")):
        try:
            parse_gerber(_gerber("Copper,L1,Top", open_all, fs=fs))
            raised = False
        except Unsupported:
            raised = True
        failed += check("parse_gerber refuses %s coordinates" % what, raised)
    try:
        parse_gerber("%MOMM*%\nD10*\nX0Y0D02*\nM02*\n")
        raised = False
    except Unsupported:
        raised = True
    failed += check("parse_gerber refuses a file with no coordinate format", raised)

    # kicad-cli failing in the middle of a run still saves the report and
    # runs the SAFETY check
    base_dir = tempfile.mkdtemp()
    try:
        keep = os.path.join(base_dir, "keep.zip")

        def put(text):
            with open(keep, "w", encoding="utf-8") as f:
                f.write(text)

        def dies():
            run_cli(sys.executable, ["-c", "raise SystemExit(3)"])
            return 0

        def dies_after_touching():
            put("changed")
            return dies()

        put("first")
        before = {keep: sha256(keep)}
        report = os.path.join(base_dir, "report1.txt")
        code = guarded(dies, Log(quiet=True), report, before)
        saved = open(report, encoding="utf-8").read() if os.path.isfile(report) else ""
        failed += check("a kicad-cli failure mid-run: exit 1, report saved, "
                        "SAFETY check run and clean",
                        code == 1 and "kicad-cli failed" in saved
                        and "untouched" in saved)
        report = os.path.join(base_dir, "report2.txt")
        code = guarded(dies_after_touching, Log(quiet=True), report, before)
        saved = open(report, encoding="utf-8").read() if os.path.isfile(report) else ""
        failed += check("... and the SAFETY check names a protected file the "
                        "run changed", code == 1 and "CHANGED OR GONE" in saved)
        failed += check("a run that succeeds passes its exit code through",
                        guarded(lambda: 0, Log(quiet=True), report, before) == 0)
    finally:
        shutil.rmtree(base_dir)
    return failed


if __name__ == "__main__":
    raise SystemExit(main())
