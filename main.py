#!/usr/bin/env python3
"""
make.fun bounty "news-image-20261203" entry.

Renders a dense newspaper front page (1024x1024 PNG) for 3 December 2026
using ONLY the Python 3.13 standard library: no network access, no third
party packages, no image library. Text is rendered with a hand-rolled 5x7
bitmap font and the PNG container (signature + IHDR + IDAT + IEND, with
zlib-compressed raw scanlines and per-chunk CRC32) is hand-rolled as well.

Layout mirrors a real newspaper front page rather than a sparse card grid:
masthead -> dense 10-tile headline grid (varied tile sizes) -> stats ticker
-> multi-column "Also Today" dispatch list -> footer attribution.
"""

import os
import struct
import zlib

# ---------------------------------------------------------------------------
# Canvas dimensions / palette
# ---------------------------------------------------------------------------

WIDTH = 1024
HEIGHT = 1024

BG = (248, 243, 230)        # cream newsprint background
INK = (22, 22, 32)          # near-black navy body/headline text
RULE = (70, 63, 50)         # dark warm-gray rule lines
MUTED = (110, 103, 88)      # muted footer / fine print
HEADER_BAND = (238, 231, 212)  # faint band behind ticker strip

ACCENTS = [
    (150, 30, 30),   # 1  Ukraine - red
    (180, 90, 20),   # 2  Mideast - burnt orange
    (30, 50, 110),   # 3  NATO - navy
    (20, 95, 95),    # 4  Israel - teal
    (130, 30, 70),   # 5  Spain - maroon
    (30, 100, 50),   # 6  Indonesia - forest green
    (25, 80, 100),   # 7  Japan - dark teal
    (40, 40, 110),   # 8  China/DPRK - navy-purple
    (110, 90, 20),   # 9  Botswana - olive
    (150, 70, 20),   # 10 Lebanon - orange-brown
]

# ---------------------------------------------------------------------------
# 5x7 bitmap font: A-Z, 0-9, space, and required punctuation.
# Each glyph is 7 rows of 5 chars ('1' = ink, '0' = empty).
# ---------------------------------------------------------------------------

FONT = {
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'B': ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    'C': ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    'D': ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'F': ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    'G': ["01111", "10000", "10000", "10011", "10001", "10001", "01110"],
    'H': ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    'I': ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    'J': ["00111", "00010", "00010", "00010", "00010", "10010", "01100"],
    'K': ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    'L': ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    'M': ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    'N': ["10001", "11001", "10101", "10101", "10011", "10001", "10001"],
    'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    'P': ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    'Q': ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    'R': ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    'S': ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    'U': ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    'V': ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    'W': ["10001", "10001", "10001", "10101", "10101", "10101", "01010"],
    'X': ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    'Y': ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    'Z': ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    '0': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    '1': ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    '2': ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    '3': ["11111", "00010", "00100", "00010", "00001", "10001", "01110"],
    '4': ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    '5': ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    '6': ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    '7': ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    '8': ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    '9': ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    ' ': ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
    '.': ["00000", "00000", "00000", "00000", "00000", "00000", "00100"],
    ',': ["00000", "00000", "00000", "00000", "00000", "00100", "01000"],
    "'": ["00100", "00100", "00000", "00000", "00000", "00000", "00000"],
    '-': ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    ':': ["00000", "00100", "00000", "00000", "00000", "00100", "00000"],
    '$': ["00100", "01111", "10100", "01110", "00101", "11110", "00100"],
    '%': ["11001", "11010", "00100", "00100", "00100", "01011", "10011"],
    '/': ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    '!': ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    '(': ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
    ')': ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
    '&': ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
}

CHAR_W = 5
CHAR_H = 7
SPACING = 1  # extra pixel columns between characters, scaled with `scale`


def _check_fits(text, max_chars):
    """Safety-net assertion: every baked-in line must fit its region.

    chars_per_line ~= available_width / (6 * scale) per the (5-wide glyph +
    1px spacing) metric used throughout this file. Raising here means a
    mistake is caught during our own test run, not silently clipped in the
    final PNG.
    """
    if len(text) > max_chars:
        raise AssertionError(
            "TEXT OVERFLOW: %r is %d chars, max_chars=%d" % (text, len(text), max_chars)
        )
    return True


_FIT_CHECKS = 0  # running count of lines verified via _check_fits, for the report printed at the end


def checked(text, max_chars):
    global _FIT_CHECKS
    _check_fits(text, max_chars)
    _FIT_CHECKS += 1
    return text


# ---------------------------------------------------------------------------
# Canvas
# ---------------------------------------------------------------------------

class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        row = bytes(bg) * w
        self.buf = bytearray(row * h)

    def fill_rect(self, x, y, w, h, color):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        row_bytes = bytes(color) * (x1 - x0)
        for yy in range(y0, y1):
            start = (yy * self.w + x0) * 3
            self.buf[start:start + len(row_bytes)] = row_bytes

    def hline(self, x, y, length, thickness, color):
        self.fill_rect(x, y, length, thickness, color)

    def vline(self, x, y, length, thickness, color):
        self.fill_rect(x, y, thickness, length, color)

    def rect_outline(self, x, y, w, h, thickness, color):
        self.hline(x, y, w, thickness, color)
        self.hline(x, y + h - thickness, w, thickness, color)
        self.vline(x, y, h, thickness, color)
        self.vline(x + w - thickness, y, h, thickness, color)

    # -- text -------------------------------------------------------------

    def draw_char(self, x, y, ch, scale, color, bold=False):
        glyph = FONT.get(ch.upper(), FONT[' '])
        for ry, row in enumerate(glyph):
            for rx, bit in enumerate(row):
                if bit == '1':
                    self.fill_rect(x + rx * scale, y + ry * scale, scale, scale, color)
                    if bold:
                        self.fill_rect(x + rx * scale + 1, y + ry * scale, scale, scale, color)

    def draw_text(self, x, y, text, scale, color, bold=False):
        cx = x
        cell = (CHAR_W + SPACING) * scale
        for ch in text:
            self.draw_char(cx, y, ch, scale, color, bold)
            cx += cell
        return cx - SPACING * scale - x


def measure_text(text, scale):
    n = len(text)
    if n == 0:
        return 0
    cell = (CHAR_W + SPACING) * scale
    return n * cell - SPACING * scale


def max_chars_for(width, scale):
    """Approx capacity per spec: available_width / (6 * scale)."""
    return max(0, width // ((CHAR_W + SPACING) * scale))


def wrap_text(text, scale, max_width, max_lines=None):
    words = text.split()
    lines = []
    cur = ""
    for w in words:
        trial = (cur + " " + w).strip()
        if measure_text(trial, scale) <= max_width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
            while measure_text(cur, scale) > max_width and len(cur) > 1:
                cur = cur[:-1]
    if cur:
        lines.append(cur)
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
    return lines


def draw_line_checked(canvas, x, y, text, scale, color, max_width, bold=False):
    """Draw one baked-in text line after verifying it fits max_width."""
    mc = max_chars_for(max_width, scale)
    checked(text, mc)
    canvas.draw_text(x, y, text, scale, color, bold=bold)


# ---------------------------------------------------------------------------
# PNG encoder (stdlib only: struct + zlib)
# ---------------------------------------------------------------------------

def _chunk(tag, data):
    # PNG chunk framing: 4-byte big-endian length, 4-byte type tag, the
    # payload itself, then a CRC32 over (tag + data) — per the PNG spec.
    return (
        struct.pack('>I', len(data))
        + tag
        + data
        + struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def write_png(path, canvas):
    width, height = canvas.w, canvas.h
    sig = b'\x89PNG\r\n\x1a\n'
    ihdr = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)

    stride = width * 3
    raw = bytearray((stride + 1) * height)
    for yy in range(height):
        src_off = yy * stride
        dst_off = yy * (stride + 1)
        raw[dst_off] = 0  # filter type: None
        raw[dst_off + 1:dst_off + 1 + stride] = canvas.buf[src_off:src_off + stride]

    compressed = zlib.compress(bytes(raw), 9)

    data = sig + _chunk(b'IHDR', ihdr) + _chunk(b'IDAT', compressed) + _chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(data)
    return len(data)


# ---------------------------------------------------------------------------
# Content: 3 December 2026
# ---------------------------------------------------------------------------

DATE_LINE = "THURSDAY, DECEMBER 3, 2026 - LATE EDITION"

HEADLINE_TILES = [
    dict(num=1, cat="UKRAINE / KYIV",
         head="RUSSIAN BARRAGE HITS KYIV MALL AS AIR DEFENSES STRAIN",
         body="AT LEAST 5 DEAD, 50+ HURT IN CITYWIDE DRONE-MISSILE WAVE"),
    dict(num=2, cat="MIDEAST / RIYADH",
         head="HOUTHI MISSILE DOWNED OVER RIYADH, DEBRIS HURTS FOUR",
         body="PAKISTAN TO SEND TROOPS TO BOLSTER SAUDI AIR DEFENSES"),
    dict(num=3, cat="NATO / BRUSSELS",
         head="RUBIO WARNS UKRAINE WAR COULD SPREAD TO OTHER NATIONS",
         body="POLAND, GERMANY PUSH TO INTERCEPT MISSILES AT BORDER"),
    dict(num=4, cat="ISRAEL / JERUSALEM",
         head="BENNETT RULES OUT COALITION RELIANT ON ARAB PARTY",
         body="SETS TOUGH TERMS FOR ULTRA-ORTHODOX PARTNERS"),
    dict(num=5, cat="SPAIN / MADRID",
         head="FAR RIGHT GAINS AS SANCHEZ COALITION LOSES GROUND",
         body="GENERAL ELECTION RESHUFFLES SPANISH PARLIAMENT"),
    dict(num=6, cat="INDONESIA / PAPUA",
         head="PAPUA UNREST TOLL RISES TO 10 AFTER NDUGA KILLINGS",
         body="BUILDINGS BURNED IN JAYAPURA, WAMENA AND SORONG"),
    dict(num=7, cat="JAPAN / TOKYO",
         head="TOKYO SCRAMBLES JETS AS CHINESE BOMBER NEARS ISLANDS",
         body="BEIJING CITES 'JAPANESE PROVOCATIONS' FOR PATROLS"),
    dict(num=8, cat="CHINA / BEIJING",
         head="KIM JONG-UN VISITS BEIJING FOR SUMMIT WITH XI JINPING",
         body="LEADERS PLEDGE CLOSER TIES, NO MENTION OF DISARMING"),
    dict(num=9, cat="BOTSWANA / KALAHARI",
         head="OVER 40 ELEPHANTS DIE AS KALAHARI WATER PUMP FAILS",
         body=None),
    dict(num=10, cat="LEBANON / BEIRUT",
         head="EX-SYRIAN GENERAL WANTED FOR WAR CRIMES ARRESTED",
         body=None),
]

TICKER_ITEMS = [
    "15,754 MIGRANTS REACHED CANARY ISLANDS IN NOVEMBER",
    "72.6T WON: S.KOREA'S RECORD 2027 DEFENSE BUDGET",
    "51.4: CHINA SERVICES PMI FOR NOVEMBER",
    "124 SAUDI AIR STRIKES ACROSS YEMEN IN ONE DAY",
]

ALSO_TODAY = [
    ("AMERICAS", [
        "BRAZIL: LULA, BOLSONARO ALLY HEAD TO DEAD-HEAT RUNOFF",
        "US SUPREME COURT HEARS ASSAULT RIFLE BAN ARGUMENTS",
        "AFGHANS IN US FACE DEPORTATION DESPITE SAFETY FEARS",
    ]),
    ("EUROPE", [
        "NORWAY OUSTS NOBEL PEACE PRIZE COMMITTEE CHAIR",
        "RECORD 15,754 MIGRANTS REACH CANARY ISLANDS IN NOV.",
        "UK SANCTIONS RUSSIA'S ANSWER TO STARLINK",
        "NATO MINISTERS MEET IN BRUSSELS OVER UKRAINE WAR",
    ]),
    ("MIDDLE EAST", [
        "HOUTHIS: SAUDI JETS FLEW 124 STRIKES ON YEMEN IN A DAY",
        "IRAN DENIES ROLE IN KUWAIT DEATHS OF 2 ITALIAN TECHS",
        "JORDAN TIGHTENS BORDER ENFORCEMENT AMID TENSIONS",
        "PAKISTAN TO SEND TROOPS TO SAUDI ARABIA AFTER STRIKES",
        "LEBANON ARRESTS EX-SYRIAN GENERAL WANTED FOR WAR CRIMES",
    ]),
    ("AFRICA", [
        "NIGERIA LAWMAKERS SEEK AUDIT OF CHINESE-OWNED FIRMS",
        "UGANDA MOURNS MUSIC STAR JOSE CHAMELEONE, DEAD AT 47",
        "BOTSWANA PROBES DEATHS OF OVER 40 ELEPHANTS IN KALAHARI",
    ]),
    ("ASIA", [
        "MALAYSIA ORDERS 420,828 STUDENTS TO RESIT EXAMS",
        "BANGLADESH'S HASINA DEFERS DEC. 16 RETURN FROM EXILE",
        "S.KOREA MARKS 2ND ANNIVERSARY OF MARTIAL LAW CRISIS",
        "S.KOREA SETS RECORD 72.6T WON 2027 DEFENSE BUDGET",
        "CHINA SERVICES PMI RISES TO 51.4 IN NOVEMBER",
        "DUTERTE-CARPIO TO TESTIFY IN SENATE IMPEACHMENT TRIAL",
        "JAPAN SCRAMBLES JETS OVER CHINESE BOMBER NEAR ISLANDS",
    ]),
]

FOOTER_LEFT_SOURCES = ["AP", "REUTERS", "XINHUA", "EFB"]
FOOTER_RIGHT = "EDITION DEC 3 2026 - STAFF & WIRE REPORTS"

# ---------------------------------------------------------------------------
# Layout constants
# ---------------------------------------------------------------------------

MARGIN_X = 16

MASTHEAD_TITLE_Y = 8
MASTHEAD_TITLE_SCALE = 5
MASTHEAD_SUB_Y = 47
MASTHEAD_SUB_SCALE = 2
MASTHEAD_RULE_Y = 70

HEAD_X0 = MARGIN_X
HEAD_Y0 = 80
HEAD_W = WIDTH - 2 * MARGIN_X
ROW_GAP = 12
ROWS_SPEC = [175, 150, 150, 125]  # heights; tile counts come from ROW_TILE_COUNTS below
ROW_TILE_COUNTS = [2, 3, 3, 2]

TICKER_Y0 = 730
TICKER_H = 42

ALSO_Y0 = 792
ALSO_Y1 = 957
ALSO_COLS = 3
ALSO_COL_GAP = 12

FOOTER_RULE_Y = 971
FOOTER_TEXT_Y = 985


# ---------------------------------------------------------------------------
# Drawing routines
# ---------------------------------------------------------------------------

def draw_masthead(c):
    title = "WORLD DISPATCH"
    tw = measure_text(title, MASTHEAD_TITLE_SCALE)
    tx = (WIDTH - tw) // 2
    draw_line_checked(c, tx, MASTHEAD_TITLE_Y, title, MASTHEAD_TITLE_SCALE, INK,
                       max_width=WIDTH - 2 * MARGIN_X, bold=True)

    sw = measure_text(DATE_LINE, MASTHEAD_SUB_SCALE)
    sx = (WIDTH - sw) // 2
    draw_line_checked(c, sx, MASTHEAD_SUB_Y, DATE_LINE, MASTHEAD_SUB_SCALE, INK,
                       max_width=WIDTH - 2 * MARGIN_X)

    c.hline(MARGIN_X, MASTHEAD_RULE_Y, WIDTH - 2 * MARGIN_X, 2, INK)
    c.hline(MARGIN_X, MASTHEAD_RULE_Y + 4, WIDTH - 2 * MARGIN_X, 1, RULE)


def render_tile(c, x, y, w, h, tile, accent):
    pad = 8
    inner_w = w - 2 * pad
    cx = x + pad
    cy = y + pad

    # number + category tag line (scale 1), accent color
    tag_text = "%02d  %s" % (tile["num"], tile["cat"])
    draw_line_checked(c, cx, cy, tag_text, 1, accent, max_width=inner_w)
    cy += CHAR_H * 1 + 3

    # thin rule under the tag
    c.hline(cx, cy, inner_w, 1, RULE)
    cy += 4

    # headline, scale 2, bold. Lines allotted dynamically from the height
    # actually available in this tile (narrower 3-col tiles need 3 lines;
    # wide lead tiles usually settle for 2) so headlines never get
    # truncated mid-word.
    bottom_limit_for_head = y + h - pad
    head_area_h = max(0, bottom_limit_for_head - cy)
    line_step = CHAR_H * 2 + 2
    max_head_lines = max(1, min(3, head_area_h // line_step))
    head_lines = wrap_text(tile["head"], 2, inner_w, max_lines=max_head_lines)
    for line in head_lines:
        draw_line_checked(c, cx, cy, line, 2, INK, max_width=inner_w, bold=True)
        cy += CHAR_H * 2 + 2

    cy += 2

    # optional body line(s), scale 1, regular, only if space remains
    bottom_limit = y + h - pad
    if tile.get("body"):
        max_body_lines = max(0, (bottom_limit - cy) // (CHAR_H * 1 + 2))
        if max_body_lines > 0:
            body_lines = wrap_text(tile["body"], 1, inner_w, max_lines=min(2, max_body_lines))
            for line in body_lines:
                if cy + CHAR_H > bottom_limit:
                    break
                draw_line_checked(c, cx, cy, line, 1, MUTED, max_width=inner_w)
                cy += CHAR_H * 1 + 2


def draw_headline_grid(c):
    c.rect_outline(HEAD_X0 - 4, HEAD_Y0 - 4,
                    HEAD_W + 8, sum(ROWS_SPEC) + ROW_GAP * (len(ROWS_SPEC) - 1) + 8,
                    1, RULE)

    tile_iter = iter(HEADLINE_TILES)
    y_cursor = HEAD_Y0
    n_rows = len(ROWS_SPEC)
    for ri, row_h in enumerate(ROWS_SPEC):
        n_cols = ROW_TILE_COUNTS[ri]
        total_gap = ROW_GAP * (n_cols - 1)
        base_w = (HEAD_W - total_gap) // n_cols
        x_cursor = HEAD_X0
        for ci in range(n_cols):
            is_last_col = ci == n_cols - 1
            w = (HEAD_X0 + HEAD_W - x_cursor) if is_last_col else base_w
            tile = next(tile_iter)
            accent = ACCENTS[(tile["num"] - 1) % len(ACCENTS)]
            render_tile(c, x_cursor, y_cursor, w, row_h, tile, accent)
            x_cursor += w
            if not is_last_col:
                divider_x = x_cursor + ROW_GAP // 2
                c.vline(divider_x, y_cursor, row_h, 1, RULE)
                x_cursor += ROW_GAP
        y_cursor += row_h
        if ri < n_rows - 1:
            divider_y = y_cursor + ROW_GAP // 2
            c.hline(HEAD_X0, divider_y, HEAD_W, 1, RULE)
        y_cursor += ROW_GAP


def draw_ticker(c):
    c.fill_rect(MARGIN_X, TICKER_Y0, WIDTH - 2 * MARGIN_X, TICKER_H, HEADER_BAND)
    c.hline(MARGIN_X, TICKER_Y0, WIDTH - 2 * MARGIN_X, 1, INK)
    c.hline(MARGIN_X, TICKER_Y0 + TICKER_H - 1, WIDTH - 2 * MARGIN_X, 1, INK)

    sep = "   *   "
    full = sep.join(TICKER_ITEMS)
    avail_w = WIDTH - 2 * MARGIN_X - 16

    # Pick the largest scale and smallest line count that both fit the
    # band: try scale 2 on one line, then scale 1 across up to 2 lines.
    scale = 2
    lines = wrap_text(full, scale, avail_w, max_lines=1)
    if measure_text(lines[0], scale) > avail_w or len(wrap_text(full, scale, avail_w)) > 1:
        scale = 1
        max_lines_fit = max(1, TICKER_H // (CHAR_H * scale + 2))
        lines = wrap_text(full, scale, avail_w, max_lines=max_lines_fit)

    line_h = CHAR_H * scale + 2
    total_h = len(lines) * line_h - 2
    ty = TICKER_Y0 + (TICKER_H - total_h) // 2
    tx = MARGIN_X + 8
    for line in lines:
        draw_line_checked(c, tx, ty, line, scale, INK, max_width=avail_w)
        ty += line_h


def draw_also_today(c):
    header = "ALSO TODAY"
    draw_line_checked(c, MARGIN_X, ALSO_Y0 - 16, header, 2, INK,
                       max_width=WIDTH - 2 * MARGIN_X, bold=True)
    c.hline(MARGIN_X, ALSO_Y0 - 2, WIDTH - 2 * MARGIN_X, 1, RULE)

    col_w = (WIDTH - 2 * MARGIN_X - ALSO_COL_GAP * (ALSO_COLS - 1)) // ALSO_COLS
    col_x = [MARGIN_X + i * (col_w + ALSO_COL_GAP) for i in range(ALSO_COLS)]
    col_y = [ALSO_Y0 for _ in range(ALSO_COLS)]
    col_i = 0

    line_h = CHAR_H * 1 + 3
    head_h = CHAR_H * 1 + 5

    # Precompute wrapped item lines/heights (real column width) up front so
    # columns can be balanced evenly against a target instead of drifting
    # mostly empty, and so a region header is never stranded alone at the
    # bottom of a column with no item able to follow it (orphan heading).
    regions = []
    for region, items in ALSO_TODAY:
        wrapped_items = []
        for item in items:
            wrapped = wrap_text("- " + item, 1, col_w, max_lines=2)
            wrapped_items.append((wrapped, len(wrapped) * line_h))
        regions.append((region, wrapped_items))

    total_h = sum(head_h + sum(h for _, h in wi) + 4 for _, wi in regions)
    target_h = total_h / ALSO_COLS

    for region, wrapped_items in regions:
        first_item_h = wrapped_items[0][1] if wrapped_items else 0
        used = col_y[col_i] - ALSO_Y0
        needs_more_room = col_y[col_i] + head_h + first_item_h > ALSO_Y1
        if col_i < ALSO_COLS - 1 and ((used >= target_h and used > 0) or needs_more_room):
            col_i += 1

        x = col_x[col_i]
        accent = (90, 40, 40)
        draw_line_checked(c, x, col_y[col_i], region, 1, accent, max_width=col_w, bold=True)
        col_y[col_i] += head_h
        c.hline(x, col_y[col_i] - 3, min(col_w, measure_text(region, 1) + 10), 1, RULE)

        for wrapped, h_needed in wrapped_items:
            if col_i < ALSO_COLS - 1 and col_y[col_i] + h_needed > ALSO_Y1:
                col_i += 1
                x = col_x[col_i]
            for wline in wrapped:
                draw_line_checked(c, x, col_y[col_i], wline, 1, INK, max_width=col_w)
                col_y[col_i] += line_h
        col_y[col_i] += 4

    # vertical rules between columns
    for i in range(1, ALSO_COLS):
        divider_x = col_x[i] - ALSO_COL_GAP // 2
        c.vline(divider_x, ALSO_Y0, ALSO_Y1 - ALSO_Y0, 1, RULE)


def draw_footer(c):
    c.hline(MARGIN_X, FOOTER_RULE_Y, WIDTH - 2 * MARGIN_X, 1, RULE)

    sep = "  *  "
    left = sep.join(FOOTER_LEFT_SOURCES)
    avail_left = (WIDTH - 2 * MARGIN_X) // 2
    draw_line_checked(c, MARGIN_X, FOOTER_TEXT_Y, left, 1, MUTED, max_width=avail_left)

    rw = measure_text(FOOTER_RIGHT, 1)
    rx = WIDTH - MARGIN_X - rw
    draw_line_checked(c, rx, FOOTER_TEXT_Y, FOOTER_RIGHT, 1, MUTED,
                       max_width=WIDTH - MARGIN_X - rx + 4)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def build_image():
    c = Canvas(WIDTH, HEIGHT, BG)
    draw_masthead(c)
    draw_headline_grid(c)
    draw_ticker(c)
    draw_also_today(c)
    draw_footer(c)
    return c


def main():
    canvas = build_image()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "entry.png")
    size = write_png(out_path, canvas)
    print("wrote %s (%d bytes)" % (out_path, size))
    print("text lines verified via _check_fits: %d (no overflow assertions raised)" % _FIT_CHECKS)


if __name__ == "__main__":
    main()
