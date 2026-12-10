#!/usr/bin/env python3
"""Convert a Windows cursor theme (.cur / .ani files) into an xcursor theme.

    wincursor.py <source-dir> <dest-theme-dir> <theme-name>

Reads every .cur and .ani file under <source-dir>, works out which Windows role
each one plays (from an install.inf when there is one, otherwise from the file
names), and writes <dest-theme-dir>/cursors/ plus index.theme. Shapes the theme
doesn't provide are inherited from Adwaita.

Standard library only. The input is untrusted: sizes, counts and dimensions are
bounded, and a file that doesn't parse is skipped rather than trusted.
"""
import os
import re
import struct
import sys
import zlib

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_FILES = 200
MAX_FRAMES = 256
MAX_DIM = 256
TARGET_SIZES = (24, 32, 48, 64)   # the sizes the plugin offers; Windows "32" is nominal 32

# Windows cursor roles, in the order Windows stores a scheme in the registry.
ROLES = ["Arrow", "Help", "AppStarting", "Wait", "Crosshair", "IBeam", "NWPen", "No",
         "SizeNS", "SizeWE", "SizeNWSE", "SizeNESW", "SizeAll", "UpArrow", "Hand", "Pin", "Person"]

# xcursor names for each role. The first one is the real file, the rest link to it.
XCURSOR_NAMES = {
    "Arrow": ["default", "left_ptr", "arrow", "top_left_arrow", "left_arrow", "context-menu",
              "copy", "alias", "dnd-copy", "dnd-link", "dnd-ask", "dnd-none", "cell"],
    "Help": ["help", "question_arrow", "whats_this", "left_ptr_help",
             "5c6cd98b3f3ebcb1f9c7f1c204630408", "d9ce0ab605698f320427677b8e3d0000"],
    "AppStarting": ["progress", "left_ptr_watch", "half-busy",
                    "08e8e1c95fe2fc01f976f1e063a24ccd", "3ecb610c1bf2410f44200f48c40d3599"],
    "Wait": ["wait", "watch"],
    "Crosshair": ["crosshair", "cross", "tcross", "cross_reverse", "diamond_cross"],
    "IBeam": ["text", "xterm", "ibeam", "vertical-text"],
    "NWPen": ["pencil", "draft"],
    "No": ["not-allowed", "no-drop", "circle", "forbidden", "crossed_circle", "dnd-no-drop",
           "03b6e0fcb3499374a867c041f52298f0"],
    "SizeNS": ["ns-resize", "n-resize", "s-resize", "row-resize", "size_ver", "sb_v_double_arrow",
               "v_double_arrow", "double_arrow", "top_side", "bottom_side",
               "00008160000006810000408080010102"],
    "SizeWE": ["ew-resize", "e-resize", "w-resize", "col-resize", "size_hor", "sb_h_double_arrow",
               "h_double_arrow", "left_side", "right_side", "028006030e0e7ebffc7f7070c0600140"],
    "SizeNWSE": ["nwse-resize", "nw-resize", "se-resize", "size_fdiag", "bd_double_arrow",
                 "top_left_corner", "bottom_right_corner", "c7088f0f3e6c8088236ef8e1e3e70000"],
    "SizeNESW": ["nesw-resize", "ne-resize", "sw-resize", "size_bdiag", "fd_double_arrow",
                 "top_right_corner", "bottom_left_corner", "fcf1c3c7cd4491d801f1e1c78f100000"],
    "SizeAll": ["move", "all-scroll", "fleur", "size_all", "dnd-move",
                "4498f0e0c1937ffe01fd06f973665830", "9081237383d90e509aa00f00170e968f"],
    "UpArrow": ["up-arrow", "center_ptr", "up_arrow", "sb_up_arrow"],
    "Hand": ["pointer", "hand", "hand1", "hand2", "pointing_hand",
             "e29285e634086352946a0e7090d73106", "9d800788f1b08800ae810202380a0822"],
    "Pin": [],
    "Person": [],
}

# A role the theme leaves out borrows another of its own cursors, so a pack that is
# just an arrow (common) still shows that arrow on links. Everything else falls
# through to Adwaita.
BORROW = {"Hand": "Arrow", "UpArrow": "Arrow", "Help": "Arrow", "NWPen": "Arrow",
          "AppStarting": "Wait"}

# Words in file names (and install.inf keys), most specific first.
KEYWORDS = [
    ("AppStarting", r"appstarting|\bwork|progress|background|half.?busy|starting"),
    ("Wait", r"wait|busy|loading|hourglass|watch"),
    ("Help", r"help|question"),
    ("SizeNWSE", r"nwse|dgn1|diag(onal)?.?1|fdiag"),
    ("SizeNESW", r"nesw|dgn2|diag(onal)?.?2|bdiag"),
    ("SizeNS", r"sizens|\bns\b|vert|v.?resize|ver.?resize"),
    ("SizeWE", r"sizewe|\bwe\b|\bew\b|horz|horiz|h.?resize|hor.?resize"),
    ("SizeAll", r"sizeall|move|all.?scroll|fleur"),
    ("Crosshair", r"cross|precision|prec"),
    ("IBeam", r"ibeam|beam|text|select.?text"),
    ("NWPen", r"nwpen|\bpen\b|handwrit|hand.?writ"),
    ("No", r"unavail|\bno\b|not.?allowed|forbid|denied"),
    ("UpArrow", r"uparrow|up.?arrow|alternate|alt.?select"),
    ("Hand", r"hand|\blink|finger"),
    ("Pin", r"\bpin\b|location"),
    ("Person", r"person"),
    ("Arrow", r"arrow|normal|default|cursor|\bselect"),
]


class BadCursor(Exception):
    pass


# ---------------------------------------------------------------- image decoding

def decode_png(data):
    """Decode a non-interlaced PNG into (w, h, [(r, g, b, a), ...]) rows flattened."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise BadCursor("not a png")
    pos, idat, palette, trns = 8, [], None, None
    w = h = depth = ctype = None
    while pos + 8 <= len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if kind == b"IHDR":
            w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body[:13])
            if interlace:
                raise BadCursor("interlaced png")
        elif kind == b"PLTE":
            palette = [tuple(body[i:i + 3]) for i in range(0, len(body) - 2, 3)]
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"IEND":
            break
    if not w or not h or w > MAX_DIM or h > MAX_DIM:
        raise BadCursor("bad png size")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if channels is None or depth not in (1, 2, 4, 8, 16) or (depth == 16 and ctype == 3):
        raise BadCursor("unsupported png")
    bits = channels * depth
    stride = (w * bits + 7) // 8
    bpp = max(1, bits // 8)
    raw = zlib.decompressobj().decompress(b"".join(idat), (stride + 1) * h + 1)
    if len(raw) < (stride + 1) * h:
        raise BadCursor("short png")
    rows, prev = [], bytearray(stride)
    for y in range(h):
        f = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + b) & 255
            elif f == 3:
                line[i] = (line[i] + ((a + b) >> 1)) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line

    def samples(line):
        if depth == 8:
            return list(line)
        if depth == 16:
            return list(line[0::2])
        per = 8 // depth
        mask = (1 << depth) - 1
        out = []
        for byte in line:
            for k in range(per):
                out.append((byte >> (8 - depth * (k + 1))) & mask)
        return out

    scale = 255 // ((1 << depth) - 1) if depth < 8 else 1
    pixels = []
    for line in rows:
        s = samples(line)
        for x in range(w):
            if ctype == 6:
                pixels.append(tuple(s[x * 4:x * 4 + 4]))
            elif ctype == 2:
                r, g, b = s[x * 3:x * 3 + 3]
                pixels.append((r, g, b, 255))
            elif ctype == 4:
                v, a = s[x * 2:x * 2 + 2]
                pixels.append((v, v, v, a))
            elif ctype == 0:
                v = s[x] * scale
                pixels.append((v, v, v, 255))
            else:
                i = s[x]
                r, g, b = palette[i] if palette and i < len(palette) else (0, 0, 0)
                a = trns[i] if trns and i < len(trns) else 255
                pixels.append((r, g, b, a))
    return w, h, pixels


def decode_dib(data, w, h):
    """Decode a BMP-in-ICO image (XOR bitmap followed by the AND mask)."""
    if len(data) < 40:
        raise BadCursor("short dib")
    hsize, bw, bh2, _, bpp, comp = struct.unpack("<IiiHHI", data[:20])
    if comp not in (0, 3) or bpp not in (1, 4, 8, 24, 32):
        raise BadCursor("unsupported dib")
    bw = bw or w
    bh = abs(bh2) // 2 or h
    if not (0 < bw <= MAX_DIM and 0 < bh <= MAX_DIM):
        raise BadCursor("bad dib size")
    pos = hsize
    palette = []
    if bpp <= 8:
        ncolors = struct.unpack("<I", data[32:36])[0] or (1 << bpp)
        ncolors = min(ncolors, 1 << bpp)
        for i in range(ncolors):
            b, g, r = data[pos + i * 4:pos + i * 4 + 3]
            palette.append((r, g, b))
        pos += ncolors * 4
    elif comp == 3:
        pos += 12 if hsize == 40 else 0
    stride = ((bw * bpp + 31) // 32) * 4
    mask_stride = ((bw + 31) // 32) * 4
    mask_pos = pos + stride * bh
    if mask_pos > len(data):
        raise BadCursor("short dib")
    has_mask = mask_pos + mask_stride * bh <= len(data)
    pixels = [None] * (bw * bh)
    any_alpha = False
    for y in range(bh):
        row = data[pos + y * stride:pos + (y + 1) * stride]
        out_y = bh - 1 - y   # bottom-up
        for x in range(bw):
            if bpp == 32:
                b, g, r, a = row[x * 4:x * 4 + 4]
                any_alpha = any_alpha or a != 0
            elif bpp == 24:
                b, g, r = row[x * 3:x * 3 + 3]
                a = 255
            else:
                per = 8 // bpp
                byte = row[x // per]
                i = (byte >> (8 - bpp * (x % per + 1))) & ((1 << bpp) - 1)
                r, g, b = palette[i] if i < len(palette) else (0, 0, 0)
                a = 255
            pixels[out_y * bw + x] = [r, g, b, a]
    if has_mask and not (bpp == 32 and any_alpha):
        for y in range(bh):
            row = data[mask_pos + y * mask_stride:mask_pos + (y + 1) * mask_stride]
            out_y = bh - 1 - y
            for x in range(bw):
                if (row[x // 8] >> (7 - x % 8)) & 1:
                    pixels[out_y * bw + x][3] = 0
    return bw, bh, [tuple(p) for p in pixels]


def read_ico(data):
    """Every image in a .cur/.ico: [(w, h, xhot, yhot, pixels)]."""
    if len(data) < 6:
        raise BadCursor("short ico")
    _, kind, count = struct.unpack("<HHH", data[:6])
    if kind not in (1, 2) or not 0 < count <= 32:
        raise BadCursor("not a cursor")
    images = []
    for i in range(count):
        e = data[6 + i * 16:22 + i * 16]
        if len(e) < 16:
            break
        w, h, _, _, xh, yh, size, off = struct.unpack("<BBBBHHII", e)
        w, h = w or 256, h or 256
        if kind == 1:
            xh = yh = 0
        body = data[off:off + size]
        try:
            if body[:8] == b"\x89PNG\r\n\x1a\n":
                iw, ih, px = decode_png(body)
            else:
                iw, ih, px = decode_dib(body, w, h)
        except (BadCursor, struct.error, IndexError, ValueError, zlib.error):
            continue
        images.append((iw, ih, min(xh, iw - 1), min(yh, ih - 1), px))
    if not images:
        raise BadCursor("no readable image")
    return images


def read_ani(data):
    """Frames of an animated cursor: [(images, delay_ms)]."""
    if data[:4] != b"RIFF" or data[8:12] != b"ACON":
        raise BadCursor("not an ani")
    header, icons, rates, seq = None, [], None, None

    def chunks(start, end):
        pos = start
        while pos + 8 <= end:
            cid, n = struct.unpack("<4sI", data[pos:pos + 8])
            yield cid, pos + 8, min(n, end - pos - 8)
            pos += 8 + n + (n & 1)

    for cid, off, n in chunks(12, len(data)):
        if cid == b"anih" and n >= 36:
            header = struct.unpack("<9I", data[off:off + 36])
        elif cid == b"rate":
            rates = struct.unpack("<%dI" % (n // 4), data[off:off + n // 4 * 4])
        elif cid == b"seq ":
            seq = struct.unpack("<%dI" % (n // 4), data[off:off + n // 4 * 4])
        elif cid == b"LIST" and data[off:off + 4] == b"fram":
            for sub, soff, sn in chunks(off + 4, off + n):
                if sub == b"icon" and len(icons) < MAX_FRAMES:
                    icons.append(data[soff:soff + sn])
    if not header or not icons:
        raise BadCursor("empty ani")
    jif = header[7] or 6
    frames = [read_ico(b) for b in icons]
    order = [i for i in (seq or range(len(frames))) if i < len(frames)][:MAX_FRAMES]
    out = []
    for step, i in enumerate(order):
        j = rates[step] if rates and step < len(rates) else jif
        out.append((frames[i], max(10, round(j * 1000 / 60))))
    return out


def read_cursor(path):
    """[(images, delay_ms)] for a .cur (one frame) or .ani."""
    if os.path.getsize(path) > MAX_FILE_BYTES:
        raise BadCursor("file too large")
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] == b"RIFF":
        return read_ani(data)
    return [(read_ico(data), 0)]


# ---------------------------------------------------------------- scaling & writing

def resample(img, size):
    """Scale an image so its larger side is `size`, area-averaging in premultiplied alpha."""
    w, h, xh, yh, px = img
    k = size / max(w, h)
    nw, nh = max(1, round(w * k)), max(1, round(h * k))
    if (nw, nh) == (w, h):
        return img
    out = []
    for y in range(nh):
        y0, y1 = y * h / nh, (y + 1) * h / nh
        for x in range(nw):
            x0, x1 = x * w / nw, (x + 1) * w / nw
            r = g = b = a = tot = 0.0
            sy = int(y0)
            while sy < y1 and sy < h:
                fy = min(y1, sy + 1) - max(y0, sy)
                sx = int(x0)
                while sx < x1 and sx < w:
                    f = fy * (min(x1, sx + 1) - max(x0, sx))
                    pr, pg, pb, pa = px[sy * w + sx]
                    r += pr * pa * f; g += pg * pa * f; b += pb * pa * f; a += pa * f
                    tot += f
                    sx += 1
                sy += 1
            if a > 0:
                out.append((round(r / a), round(g / a), round(b / a), round(a / tot)))
            else:
                out.append((0, 0, 0, 0))
    return (nw, nh, min(nw - 1, int(xh * nw / w)), min(nh - 1, int(yh * nh / h)), out)


def pick(images, size):
    """The source image to scale to `size`: the smallest at least that big, else the biggest."""
    big = [i for i in images if max(i[0], i[1]) >= size]
    if big:
        return min(big, key=lambda i: max(i[0], i[1]))
    return max(images, key=lambda i: max(i[0], i[1]))


def xcursor_bytes(frames):
    """An Xcursor file holding every target size of every frame."""
    chunks = []
    for size in TARGET_SIZES:
        for images, delay in frames:
            w, h, xh, yh, px = resample(pick(images, size), size)
            pixels = bytearray()
            for r, g, b, a in px:
                # premultiplied ARGB, little-endian
                pixels += struct.pack("<BBBB", b * a // 255, g * a // 255, r * a // 255, a)
            chunks.append((size, struct.pack("<9I", 36, 0xFFFD0002, size, 1, w, h, xh, yh, delay) + bytes(pixels)))
    head = struct.pack("<4sIII", b"Xcur", 16, 0x10000, len(chunks))
    pos = 16 + 12 * len(chunks)
    toc, body = bytearray(), bytearray()
    for size, chunk in chunks:
        toc += struct.pack("<III", 0xFFFD0002, size, pos + len(body))
        body += chunk
    return head + bytes(toc) + bytes(body)


# ---------------------------------------------------------------- working out roles

def parse_inf(path, files_by_name):
    """Roles from an install.inf: {role: path}."""
    try:
        with open(path, "rb") as f:
            text = f.read(256 * 1024).decode("utf-8", "replace")
    except OSError:
        return {}, None
    strings, section = {}, ""
    lines = text.splitlines()
    for line in lines:
        line = line.strip()
        if line.startswith("[") and "]" in line:
            section = line[1:line.index("]")].strip().lower()
        elif section == "strings" and "=" in line and not line.startswith(";"):
            k, v = line.split("=", 1)
            strings[k.strip().lower()] = v.strip().strip('"')

    def expand(s):
        return re.sub(r"%([^%]+)%", lambda m: strings.get(m.group(1).lower(), ""), s)

    def lookup(value):
        base = re.split(r"[\\/]", expand(value).strip().strip('"'))[-1].lower()
        return files_by_name.get(base)

    roles = {}
    for line in lines:
        # HKCU,"Control Panel\Cursors\Schemes","Name",,"a.cur,b.cur,..."  (fixed role order)
        m = re.search(r'Cursors\\Schemes"\s*,\s*"[^"]*"\s*,[^,]*,\s*"([^"]*)"', line, re.I)
        if m:
            for role, value in zip(ROLES, expand(m.group(1)).split(",")):
                p = lookup(value)
                if p:
                    roles.setdefault(role, p)
        # HKCU,"Control Panel\Cursors",Arrow,0x00020000,"%10%\...\a.cur"
        m = re.search(r'Control Panel\\Cursors"\s*,\s*"?(\w+)"?\s*,[^,]*,\s*"([^"]*)"', line, re.I)
        if m:
            role = next((r for r in ROLES if r.lower() == m.group(1).lower()), None)
            p = lookup(m.group(2))
            if role and p:
                roles.setdefault(role, p)
    name = strings.get("scheme_name") or strings.get("schemename")
    return roles, name


def guess_role(stem):
    s = re.sub(r"[_\-.]+", " ", stem.lower())
    for role, pattern in KEYWORDS:
        if re.search(pattern, s):
            return role
    return None


def roles_from_names(files):
    roles = {}
    stems = {p: os.path.splitext(os.path.basename(p))[0] for p in files}
    # Drop what every file name shares ("Pack Name--cursor--Site" -> "cursor"),
    # so words in the pack's own name don't decide the role.
    if len(files) > 1:
        names = list(stems.values())
        pre = os.path.commonprefix(names)
        suf = os.path.commonprefix([n[::-1] for n in names])[::-1]
        # Cut only at a separator, never inside a word ("arrow"/"alternate" share "a").
        m = re.match(r"^.*[\s_\-.]", pre)
        pre = m.group(0) if m else ""
        m = re.search(r"[\s_\-.].*$", suf)
        suf = m.group(0) if m else ""
        stems = {p: s[len(pre):len(s) - len(suf)] or s for p, s in stems.items()}
    # Sites like Sweezy name the arrow "cursor" and the hand "pointer", the way CSS
    # does; in Windows schemes "pointer" is the arrow. Read it as the hand only when
    # something else is clearly the arrow.
    has_arrow = any(guess_role(s) == "Arrow" and not re.search(r"pointer", s.lower()) for s in stems.values())
    for p in sorted(files, key=lambda p: len(stems[p])):
        s = stems[p]
        role = guess_role(s)
        if role is None and re.search(r"pointer|\bptr\b", s.lower()):
            role = "Hand" if has_arrow else "Arrow"
        elif role == "Arrow" and re.search(r"pointer", s.lower()) and has_arrow and not re.search(r"arrow|normal", s.lower()):
            role = "Hand"
        if role:
            roles.setdefault(role, p)
    if "Arrow" not in roles:
        left = [p for p in files if p not in roles.values()]
        if left:
            roles["Arrow"] = sorted(left)[0]
        elif len(files) == 1:
            roles["Arrow"] = files[0]
    return roles


def main():
    if len(sys.argv) != 4:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    src, dest, name = sys.argv[1:]
    files, infs = [], []
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        if dirpath[len(src):].count(os.sep) > 4:
            continue
        for f in sorted(filenames):
            p = os.path.join(dirpath, f)
            if os.path.islink(p):
                continue
            low = f.lower()
            if low.endswith((".cur", ".ani")):
                files.append(p)
            elif low.endswith(".inf"):
                infs.append(p)
    files = files[:MAX_FILES]
    if not files:
        print("error: no .cur or .ani files", file=sys.stderr)
        return 1
    by_name = {os.path.basename(p).lower(): p for p in files}
    roles = {}
    for inf in infs:
        r, _ = parse_inf(inf, by_name)
        for k, v in r.items():
            roles.setdefault(k, v)
    for k, v in roles_from_names(files).items():
        roles.setdefault(k, v)

    decoded = {}
    for role, path in roles.items():
        try:
            decoded[role] = read_cursor(path)
        except (BadCursor, OSError, struct.error, IndexError, ValueError, zlib.error) as e:
            print("skipped %s: %s" % (os.path.basename(path), e), file=sys.stderr)
    borrowed = {}
    for role, source in BORROW.items():
        if role not in decoded and source in decoded:
            borrowed[role] = source
    if "Arrow" not in decoded:
        print("error: no usable arrow cursor", file=sys.stderr)
        return 1

    cursors = os.path.join(dest, "cursors")
    os.makedirs(cursors, exist_ok=True)
    def link(alias, target):
        path = os.path.join(cursors, alias)
        if not os.path.lexists(path):
            os.symlink(target, path)

    for role, frames in decoded.items():
        names = XCURSOR_NAMES.get(role) or []
        if not names:
            continue
        with open(os.path.join(cursors, names[0]), "wb") as f:
            f.write(xcursor_bytes(frames))
        for alias in names[1:]:
            link(alias, names[0])
    for role, source in borrowed.items():
        for alias in XCURSOR_NAMES[role]:
            link(alias, XCURSOR_NAMES[source][0])
    with open(os.path.join(dest, "index.theme"), "w") as f:
        f.write("[Icon Theme]\nName=%s\nComment=Converted from Windows cursors\nInherits=Adwaita\n" % name)
    print("converted: " + ", ".join(sorted(decoded)) +
          ("; borrowed: " + ", ".join(sorted(borrowed)) if borrowed else ""), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
