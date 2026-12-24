"""Text that stays editable in a PDF written by Qt: real font names, whole words.

On Windows, Qt names an embedded font after its own request ("Arial-0-400"): Illustrator
looks for a font of that name, finds none and replaces it, though Arial is installed (user,
2026-12-24: "I want it to be the right font if edited with Illustrator"). The font program
Qt embeds still carries its PostScript name ("ArialMT"): ``name_fonts`` puts it in the PDF.

Qt also places every letter on its own, and Illustrator then opens a label as that many
loose letters. ``joined`` writes the letters of a line as one string, with the spacing
that keeps each exactly where Qt put it.

Nothing is rewritten: the corrected objects are appended with their own cross-reference
section (an incremental update, PDF 1.4 § 3.4.5), so the drawing cannot be damaged.
"""
import re
import struct
import zlib

from batoolset.tools.logger import TA_logger

logger = TA_logger()

_OBJ = re.compile(rb'(?<![\d])(\d+) 0 obj\b')


def postscript_name(font):
    """The PostScript name (name record 6) in the bytes of a TrueType / OpenType font, or None."""
    try:
        for i in range(struct.unpack('>H', font[4:6])[0]):
            tag, _, start, length = struct.unpack('>4sLLL', font[12 + 16 * i:28 + 16 * i])
            if tag != b'name':
                continue
            table = font[start:start + length]
            _, count, strings = struct.unpack('>HHH', table[:6])
            for r in range(count):
                platform, _, _, name_id, size, offset = struct.unpack('>6H', table[6 + 12 * r:18 + 12 * r])
                if name_id != 6:
                    continue
                raw = table[strings + offset:strings + offset + size]
                name = raw.decode('mac-roman' if platform == 1 else 'utf-16-be', 'ignore')
                # what a PostScript name may hold; anything else would need escaping in a PDF
                if re.fullmatch(r"[A-Za-z0-9._+-]{1,63}", name):
                    return name
    except (struct.error, IndexError):
        pass
    return None


def _objects(data):
    """{number: (start, end)} of the objects of a PDF, from its cross-reference table."""
    at = int(re.search(rb'startxref\s+(\d+)\s+%%EOF\s*$', data).group(1))
    head = re.match(rb'xref\s+0 (\d+)\s*?\n', data[at:at + 60])
    rows = at + head.end()
    starts = {}
    for n in range(int(head.group(1))):
        row = data[rows + 20 * n:rows + 20 * n + 20]
        if row[17:18] == b'n':
            starts[n] = int(row[:10])
    order = sorted(starts.values()) + [at]
    ends = dict(zip(order, order[1:]))
    return at, {n: (s, ends[s]) for n, s in starts.items()}


_RUN = re.compile(rb'/(\w+) ([\d.]+) Tf ([-\d. ]+) Tm\s+((?:[-\d.]+ [-\d.]+ Td <[0-9A-Fa-f]+> Tj\s*){2,})')
_STEP = re.compile(rb'([-\d.]+) ([-\d.]+) Td <([0-9A-Fa-f]+)> Tj')


def _widths(font):
    """{glyph: width} (thousandths of the size) of a CIDFont object, from its /W array."""
    out = {}
    m = re.search(rb'/W\s*\[(.*)\]', font, re.S)
    for first, row in re.findall(rb'(\d+)\s*\[([^\]]*)\]', m.group(1)) if m else ():
        for i, w in enumerate(row.split()):
            out[int(first) + i] = float(w)
    return out


def joined(content, widths):
    """The page *content* with the letters of each line of text written as one string.
    *widths*: {font resource name: {glyph: width}}; a line with a glyph of unknown width is
    left as it is."""
    def join(m):
        table, size = widths.get(m.group(1)), float(m.group(2))
        steps = [(float(x), float(y), g) for x, y, g in _STEP.findall(m.group(4))]
        if not table or size <= 0 or any(len(g) != 4 or int(g, 16) not in table for *_, g in steps):
            return m.group(0)
        out, line, at, moved = [], None, 0.0, 0.0
        for x, y, g in steps:
            # x is counted from the start of the line, i.e. from the letter before
            gap = None if line is None or y else (at + table[int(g0, 16)] - (moved + x) * 1000.0 / size)
            if gap is None or abs(gap) > 1500:           # another line, or far away: its own string
                if line is not None:
                    out.append(line)
                line = [x + moved, y, b'<' + g]
                moved, at = 0.0, 0.0
            else:
                moved += x
                at = moved * 1000.0 / size
                if abs(gap) >= 0.05:
                    line[2] += b'> %.4g <' % gap + g
                else:
                    line[2] += g
            g0 = g
        out.append(line)
        body = b''.join(b'%.8g %.8g Td [%s>] TJ\n' % tuple(ln) for ln in out)
        return b'/%s %s Tf %s Tm\n' % (m.group(1), m.group(2), m.group(3).strip()) + body
    return _RUN.sub(join, content)


def _stream(obj):
    """The decoded stream of a PDF object, or None when it is not plain or Flate."""
    m = re.search(rb'stream\r?\n', obj)
    if m is None:
        return None
    raw = obj[m.end():obj.rindex(b'endstream')]
    filters = re.search(rb'/Filter\s*(\[[^\]]*\]|/\w+)', obj[:m.start()])
    if filters is None:
        return raw
    return zlib.decompressobj().decompress(raw) if filters.group(1).strip(b'[] ') == b'/FlateDecode' else None


def named(data):
    """*data* (the bytes of a PDF written by Qt) with the real names of its embedded fonts
    and its text in whole strings."""
    table, objects = _objects(data)

    def body(n):
        start, end = objects[n]
        return data[start:end]

    def ref(text, key):
        m = re.search(rb'/' + key + rb'\s*\[?\s*(\d+) 0 R', text)
        return int(m.group(1)) if m else None
    changed = {}
    for n in objects:
        font = body(n)
        if not re.search(rb'/Subtype\s*/Type0\b', font[:400]):
            continue
        child = ref(font, b'DescendantFonts')
        descriptor = ref(body(child), b'FontDescriptor')
        program = ref(body(descriptor), b'FontFile2') or ref(body(descriptor), b'FontFile3')
        if program is None:
            continue
        name = postscript_name(_stream(body(program)) or b'')
        if name is None:
            continue
        for number, key in ((n, b'BaseFont'), (child, b'BaseFont'), (descriptor, b'FontName')):
            old = changed.get(number, body(number))
            new = re.sub(rb'(/' + key + rb'\s*/(?:[A-Z]{6}\+)?)[^\s/<>\[\]()]+',
                         lambda m: m.group(1) + name.encode('ascii'), old, count=1)
            if new != old:
                changed[number] = new
    for n in objects:
        page = body(n)
        if not re.search(rb'/Type\s*/Page\b', page[:200]) or ref(page, b'Contents') is None:
            continue
        resources = body(ref(page, b'Resources')) if ref(page, b'Resources') else page
        fonts = re.search(rb'/Font\s*<<(.*?)>>', resources, re.S)
        widths = {name: _widths(body(ref(body(int(number)), b'DescendantFonts')))
                  for name, number in re.findall(rb'/(\w+)\s+(\d+) 0 R', fonts.group(1) if fonts else b'')
                  if ref(body(int(number)), b'DescendantFonts')}
        number = ref(page, b'Contents')
        content = _stream(body(number))
        new = joined(content, widths) if content is not None else None
        if new != content:
            packed = zlib.compress(new)
            changed[number] = (b'%d 0 obj\n<<\n/Length %d\n/Filter /FlateDecode\n>>\nstream\n' % (number, len(packed))
                               + packed + b'\nendstream\nendobj')
    if not changed:
        return data
    out = bytearray(data if data.endswith(b'\n') else data + b'\n')
    rows = b''
    for number in sorted(changed):
        rows += b'%d 1\n%010d 00000 n \n' % (number, len(out))
        out += changed[number].rstrip() + b'\n'
    trailer = re.search(rb'trailer\s*<<(.*?)>>\s*startxref', data[table:], re.S).group(1).strip()
    start = len(out)
    out += b'xref\n' + rows + b'trailer\n<<\n' + trailer + b'\n/Prev %d\n>>\nstartxref\n%d\n%%%%EOF\n' % (table, start)
    return bytes(out)


def name_fonts(path):
    """Correct the text of the PDF at *path* (see module docstring). A PDF this does
    not understand is left as Qt wrote it."""
    try:
        with open(path, 'rb') as f:
            data = f.read()
        new = named(data)
        if new != data:
            with open(path, 'ab') as f:
                f.write(new[len(data):])
    except Exception:
        logger.warning('the font names in the PDF could not be corrected', exc_info=True)
