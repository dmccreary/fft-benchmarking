# Real-time FFT spectrum analyzer: Raspberry Pi Pico 2 + INMP441 mic + 128x64 OLED
#
# Live sound in, picture out, 50 times a second:
#
#   mic (I2S) -> Hann window -> 512-point FFT -> power -> bands -> one of 4 views
#
# Four views. MODE (GP14) steps through them:
#   BARS       32 log-spaced bars with falling peak markers (the default)
#   WATERFALL  a scrolling spectrogram: time runs right to left, pitch runs up
#   NOTE       the loudest pitch as a musical note, with a tuning needle
#   SCOPE      the raw waveform: the time domain the FFT transforms
# SELECT (GP15) freezes the picture; press it again to resume. Hold SELECT for
# a second to re-measure the room's noise.
#
# Every per-sample step runs as native ARM code on the Cortex-M33's FPU:
#   window + int->float    _window()                (this file, asm_thumb)
#   the FFT itself         fft_asm.FFT              (lib/fft_asm.py, asm_thumb)
#   power + band peaks     _power(), _band_max()    (this file, asm_thumb)
# Python only handles a few dozen bands and the drawing.
#
# Each frame is a 512-sample (40 ms) window that slides forward 256 samples
# (20 ms), so the screen updates 50 times a second with 25 Hz frequency bins.
#
# The room's noise is measured for the first second: keep quiet while
# "listening to the room" shows. Each band's floor is the room's typical level
# plus a margin, and a band that is unusually noisy (a fan, a furnace, mains
# hum) gets its own higher floor, so a silent room draws an almost empty screen
# and anything new stands out. Stage timings print to serial every 2 s.
#
# Wiring (same as the FFT lab kit):
#   OLED     SPI0   SCK GP2, MOSI GP3, RES GP4, DC GP5, CS GP6
#   Mic      I2S0   SCK GP10, WS GP11, SD GP12
#   Buttons         MODE GP14, SELECT GP15, each to GND (internal pull-ups)
#
# Copy to the Pico as main.py to start at power-up. Ctrl-C stops it.

import framebuf
import gc
import sys
import math
import micropython
import time
from array import array
from machine import Pin, SPI, I2S
from uctypes import addressof

import ssd1306
from fft_asm import FFT

PROGRAM = "fast-fft-oled-demo"
VERSION = "2.0.1"           # 2.0.1: NOTE no longer crashes on low hums

# --- Audio ------------------------------------------------------------------
N = 512                     # FFT size: 40 ms of sound
HOP = 256                   # new samples per frame: 20 ms -> 50 frames/s
RATE = 12800
BIN_HZ = RATE / N           # 25 Hz per bin
F_LO = 100                  # lowest frequency drawn
MIC_BUFFER_BYTES = 8192     # 160 ms; small, so the screen can never lag far

# --- Screen -----------------------------------------------------------------
W = 128
H = 64
BARS = 32
BAR_W = W // BARS           # 4 px: 3 lit + 1 gap
TOP = 10                    # first row below the header line
BASE = 54                   # last row of the bar area
BAR_H = BASE - TOP + 1      # 45 px
LABEL_Y = 56
WF_ROWS = H - TOP           # 54 waterfall rows, one band each
SCOPE_W = 128               # waveform samples shown: 10 ms of sound
SCOPE_MID = 37              # waveform centre line
SCOPE_HALF = 26             # waveform half-height in pixels
SCOPE_MIN = 4000            # smallest peak the scope zooms in to (room noise ~2000)

# --- Scale ------------------------------------------------------------------
RANGE_DB = 50.0             # a full-height bar is this many dB above the floor
FLOOR_MARGIN_DB = 6.0       # each floor sits this far above the room's noise
CAL_FRAMES = 50             # 1 s of room noise measured at startup
PEAK_HOLD = 15              # frames a peak marker waits before it falls
PEAK_SHOW_DB = 15.0         # name a frequency only this far above the floor
WF_LEVELS = (18.0, 10.0, 5.0)   # dB for solid, half and quarter waterfall shading

# --- Buttons ----------------------------------------------------------------
MODE_PIN = 14
SELECT_PIN = 15
HOLD_FRAMES = 50            # hold SELECT this long (1 s) to re-measure the room
BANNER_FRAMES = 50          # show a new mode's name for 1 s

MODES = ("BARS", "WATERFALL", "NOTE", "SCOPE")
BARS_MODE, WATERFALL_MODE, NOTE_MODE, SCOPE_MODE = 0, 1, 2, 3
START_MODE = BARS_MODE

REPORT_MS = 2000
MAX_FRAMES = 0              # 0 = run forever; set for a timed test run


# --- Native code ------------------------------------------------------------

@micropython.asm_thumb
def _window(r0, r1, r2, r3):
    # r0 = &samples (int32 words, 24-bit audio in the top bits)
    # r1 = &re (float32)    r2 = &window (float32)
    # r3 = &ctrl (int32):   ctrl[0] = count, ctrl[1] = &im (zeroed as we go)
    ldr(r4, [r3, 0])
    ldr(r5, [r3, 4])
    mov(r6, 0)
    vmov(s2, r6)                # 0.0
    label(LOOP)
    ldr(r6, [r0, 0])
    asr(r6, r6, 8)              # recover the signed 24-bit sample
    vmov(s0, r6)
    vcvt_f32_s32(s0, s0)
    vldr(s1, [r2, 0])
    vmul(s0, s0, s1)
    vstr(s0, [r1, 0])
    vstr(s2, [r5, 0])
    add(r0, 4)
    add(r1, 4)
    add(r2, 4)
    add(r5, 4)
    sub(r4, 1)
    cmp(r4, 0)
    bgt(LOOP)


# --8<-- [start:power]
@micropython.asm_thumb
def _power(r0, r1, r2, r3):
    # out[k] = re[k]^2 + im[k]^2 for k < count
    # r0 = &re   r1 = &im   r2 = &out   r3 = count
    label(LOOP)
    vldr(s0, [r0, 0])
    vldr(s1, [r1, 0])
    vmul(s0, s0, s0)
    vmul(s1, s1, s1)
    vadd(s0, s0, s1)
    vstr(s0, [r2, 0])
    add(r0, 4)
    add(r1, 4)
    add(r2, 4)
    sub(r3, 1)
    cmp(r3, 0)
    bgt(LOOP)
# --8<-- [end:power]


@micropython.asm_thumb
def _band_max(r0, r1, r2, r3):
    # out[b] = max(power[edges[b]] .. power[edges[b+1] - 1])
    # r0 = &power (float32)   r1 = &edges (int32, bands + 1 bin indices)
    # r2 = &out (float32)     r3 = number of bands
    label(BAND)
    ldr(r4, [r1, 0])            # lo bin
    ldr(r5, [r1, 4])            # hi bin, exclusive
    lsl(r6, r4, 2)
    add(r6, r0, r6)             # &power[lo]
    vldr(s0, [r6, 0])           # best so far
    add(r4, 1)
    label(BIN)
    cmp(r4, r5)
    bge(STORE)
    add(r6, 4)
    vldr(s1, [r6, 0])
    vcmp(s1, s0)
    vmrs(APSR_nzcv, FPSCR)
    ble(NEXT)
    vmov(r7, s1)                # no s-to-s move in asm_thumb, so go via r7
    vmov(s0, r7)
    label(NEXT)
    add(r4, 1)
    b(BIN)
    label(STORE)
    vstr(s0, [r2, 0])
    add(r1, 4)
    add(r2, 4)
    sub(r3, 1)
    cmp(r3, 0)
    bgt(BAND)



# --- Setup ------------------------------------------------------------------

def make_edges(count):
    """Bin indices bounding each band: log-spaced, at least one bin per band."""
    lo = int(F_LO / BIN_HZ)
    hi = N // 2
    e = [int(lo * (hi / lo) ** (b / count) + 0.5) for b in range(count + 1)]
    for b in range(1, count + 1):
        if e[b] <= e[b - 1]:
            e[b] = e[b - 1] + 1
    e[count] = hi
    return e


class Bands:
    """One way of slicing the spectrum: edges, the room's floors, live levels."""

    def __init__(self, count):
        self.n = count
        self.edge_list = make_edges(count)
        self.edges = array("i", self.edge_list)
        self.peak = array("f", bytearray(4 * count))   # loudest bin's power
        self.floors = [0.0] * count
        self.up = [0.0] * count                        # dB above the floor
        self._edges_a = addressof(self.edges)
        self._peak_a = addressof(self.peak)

    def measure(self):
        _band_max(pw_a, self._edges_a, self._peak_a, self.n)

    def levels(self):
        """Fill self.up; return (band, dB) of the band furthest above its floor."""
        best_b, best_up = 0, -999.0
        up, fl, pk = self.up, self.floors, self.peak
        for b in range(self.n):
            u = db(pk[b]) - fl[b]
            up[b] = u
            if u > best_up:
                best_b, best_up = b, u
        return best_b, best_up

    def peak_hz(self, b):
        """Loudest frequency inside band b, refined between bins."""
        lo, hi = self.edge_list[b], self.edge_list[b + 1]
        k = lo
        for j in range(lo + 1, hi):
            if power[j] > power[k]:
                k = j
        # The band's loudest bin can sit on the slope of a bigger peak just
        # outside the band (low bands are one bin wide). Climb to the top of
        # that peak first. A parabola through three bins only lands between
        # them when the middle bin is the highest; on a slope it can run off
        # to any frequency, even a negative one.
        bottom, top = self.edge_list[0], N // 2 - 2
        k = max(bottom, min(k, top))        # keep k-1 and k+1 inside the spectrum
        while True:
            if k < top and power[k + 1] > power[k]:
                k += 1
            elif k > bottom and power[k - 1] > power[k]:
                k -= 1
            else:
                break
        a, c, d = db(power[k - 1]), db(power[k]), db(power[k + 1])
        den = a - 2 * c + d
        if den < 0:
            off = 0.5 * (a - d) / den
            return (k + max(-0.5, min(0.5, off))) * BIN_HZ
        return k * BIN_HZ


def make_labels(edges):
    """(x, text) for each frequency label, placed under its bar."""
    out = []
    right = -2
    for hz, s in ((100, "100"), (200, "200"), (500, "500"),
                  (1000, "1k"), (2000, "2k"), (5000, "5k")):
        k = hz / BIN_HZ
        for b in range(BARS):
            if edges[b] <= k < edges[b + 1]:
                x = b * BAR_W + BAR_W // 2 - 4 * len(s)
                x = max(0, min(W - 8 * len(s), x))
                if x >= right + 2:          # skip a label that would overlap
                    out.append((x, s))
                    right = x + 8 * len(s)
                break
    return out


spi = SPI(0, baudrate=10_000_000, sck=Pin(2), mosi=Pin(3))
oled = ssd1306.SSD1306_SPI(W, H, spi, Pin(5), Pin(4), Pin(6))

mic = I2S(0, sck=Pin(10), ws=Pin(11), sd=Pin(12), mode=I2S.RX, bits=32,
          format=I2S.MONO, rate=RATE, ibuf=MIC_BUFFER_BYTES)

btn_mode = Pin(MODE_PIN, Pin.IN, Pin.PULL_UP)        # a press reads 0
btn_select = Pin(SELECT_PIN, Pin.IN, Pin.PULL_UP)

fft = FFT(N)
re, im = fft.make_buffers()
window = array("f", [0.5 - 0.5 * math.cos(2 * math.pi * i / N)
                     for i in range(N)])       # periodic Hann: DC stays in bins 0-1
power = array("f", bytearray(4 * (N // 2)))
re_a = addressof(re)
im_a = addressof(im)
win_a = addressof(window)
pw_a = addressof(power)

bars = Bands(BARS)
rows = Bands(WF_ROWS)
LABELS = make_labels(bars.edge_list)

# Two half-frame buffers of raw 32-bit microphone words, swapped every frame:
# the window covers the older half then the newer one, so nothing is copied.
HALF = 4 * HOP
bufs = [array("i", bytearray(HALF)), array("i", bytearray(HALF))]
views = [memoryview(bufs[0]), memoryview(bufs[1])]
ctrl_old = array("i", [HOP, im_a])
ctrl_new = array("i", [HOP, im_a + HALF])
ctrl_old_a = addressof(ctrl_old)
ctrl_new_a = addressof(ctrl_new)

heights = [0] * BARS
peaks = [0] * BARS
hold = [0] * BARS

_big = framebuf.FrameBuffer(bytearray(32), 32, 8, framebuf.MONO_VLSB)
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
LOG2 = math.log(2)


def read_half(i):
    """Block until HOP fresh samples fill buffer i."""
    mv = views[i]
    got = mic.readinto(mv)
    while got < HALF:
        got += mic.readinto(mv[got // 4:])


def analyze(old, new):
    """Window, FFT and power spectrum for one frame. Returns the FFT time in us."""
    _window(addressof(bufs[old]), re_a, win_a, ctrl_old_a)
    _window(addressof(bufs[new]), re_a + HALF, win_a + HALF, ctrl_new_a)
    t0 = time.ticks_us()
    fft.run(re, im)
    t1 = time.ticks_us()
    _power(re_a, im_a, pw_a, N // 2)
    return time.ticks_diff(t1, t0)


def db(p):
    return 10.0 * math.log10(p + 1.0)       # +1 keeps log() finite in silence


def splash(lines):
    oled.fill(0)
    for i, s in enumerate(lines):
        oled.text(s, (W - 8 * len(s)) // 2, 8 + 12 * i, 1)
    oled.show()


def big_text(s, x, y, k):
    """Draw s at k times the normal 8 px font size."""
    _big.fill(0)
    _big.text(s, 0, 0, 1)
    for i in range(8 * len(s)):
        for j in range(8):
            if _big.pixel(i, j):
                oled.fill_rect(x + i * k, y + j * k, k, k, 1)


# --- The four views ---------------------------------------------------------

def header(left):
    """Top line: a mode banner, or the readout on the left and FFT time on the right."""
    oled.fill_rect(0, 0, W, TOP - 1, 0)
    if frames < banner_until:
        name = MODES[mode]
        oled.text(name, (W - 8 * len(name)) // 2, 0, 1)
    else:
        oled.text(left, 0, 0, 1)
        oled.text(fft_text, W - 8 * len(fft_text), 0, 1)


def draw_bars():
    for b in range(BARS):
        h = int(bars.up[b] * px_per_db)
        if h < 0:
            h = 0
        elif h > BAR_H:
            h = BAR_H
        heights[b] = h
        if h >= peaks[b]:
            peaks[b] = h
            hold[b] = PEAK_HOLD
        elif hold[b]:
            hold[b] -= 1
        elif peaks[b]:
            peaks[b] -= 1
    oled.fill(0)
    header(hz_text)
    for b in range(BARS):
        x = b * BAR_W
        h = heights[b]
        if h:
            oled.fill_rect(x, BASE + 1 - h, BAR_W - 1, h, 1)
        p = peaks[b]
        if p > h:
            oled.hline(x, BASE + 1 - p, BAR_W - 1, 1)
    oled.hline(0, BASE + 1, W, 1)
    for x, s in LABELS:
        oled.text(s, x, LABEL_Y, 1)


def draw_waterfall():
    """Scroll everything left one pixel and paint the newest spectrum at the right.

    Each band is one row, lowest pitch at the bottom. A 1-bit screen has no
    grey, so loudness is shaded with patterns: solid, every other pixel, then
    every fourth pixel.
    """
    oled.scroll(-1, 0)
    x = W - 1
    oled.vline(x, TOP, WF_ROWS, 0)
    solid, half, quarter = WF_LEVELS
    odd = frames & 1
    up = rows.up
    for r in range(WF_ROWS):
        u = up[r]
        if u > solid or (u > half and (r + odd) & 1) or (u > quarter and not (r & 1 or odd)):
            oled.pixel(x, H - 1 - r, 1)
    header(hz_text)


def draw_note():
    """The loudest pitch as a note name, with a needle showing how far off it is."""
    oled.fill(0)
    header(hz_text)
    if hz_value <= 0:
        big_text("--", (W - 48) // 2, 14, 3)
        return
    n = 12 * math.log(hz_value / 440) / LOG2 + 69       # MIDI note number
    m = int(n + 0.5)
    cents = int((n - m) * 100)
    name = NOTE_NAMES[m % 12] + str(m // 12 - 1)
    big_text(name, (W - 24 * len(name)) // 2, 13, 3)
    y = 46
    oled.hline(4, y, W - 7, 1)
    for c in (-50, -25, 0, 25, 50):
        t = 5 if c == 0 else 2
        oled.vline(64 + c * 6 // 5, y - t, 2 * t + 1, 1)
    nx = 64 + cents * 6 // 5
    oled.fill_rect(nx - 1, y - 7, 3, 15, 1)
    s = "in tune" if -5 <= cents <= 5 else "%+d cents" % cents
    oled.text(s, (W - 8 * len(s)) // 2, 56, 1)


def draw_scope(raw):
    """The newest 10 ms of the raw waveform, triggered on a rising crossing."""
    global scope_peak
    oled.fill(0)
    header(hz_text)
    v = [w >> 8 for w in raw]
    dc = sum(v) // HOP
    start = 0
    for i in range(1, HOP - SCOPE_W):
        if v[i - 1] < dc <= v[i]:
            start = i
            break
    lo = hi = dc
    for i in range(start, start + SCOPE_W):
        s = v[i]
        if s < lo:
            lo = s
        elif s > hi:
            hi = s
    pk = max(hi - dc, dc - lo, SCOPE_MIN)
    scope_peak = pk if pk > scope_peak else scope_peak * 0.95 + pk * 0.05
    k = SCOPE_HALF / scope_peak
    for x in range(0, W, 4):
        oled.pixel(x, SCOPE_MID, 1)                       # dotted centre line
    prev = SCOPE_MID - int((v[start] - dc) * k)
    for x in range(1, SCOPE_W):
        y = SCOPE_MID - int((v[start + x] - dc) * k)
        oled.line(x - 1, prev, x, y, 1)
        prev = y


errors = 0


def report_error(where, e):
    """Print the first few errors in full, then just a running count."""
    global errors
    errors += 1
    if errors <= 3:
        print("ERROR in %s (frame %d):" % (where, frames))
        sys.print_exception(e)
    elif errors % 100 == 0:
        print("%d errors so far" % errors)


def freeze_banner():
    oled.fill_rect(W - 32, 0, 32, 8, 1)
    oled.text("HOLD", W - 32, 0, 0)
    oled.show()


# --- Measure the room -------------------------------------------------------

def measure_room():
    """Listen for CAL_FRAMES frames and set every band's floor from the result."""
    global old, new
    splash(["Real-time FFT", "512-pt, ARM asm", "", "listening to", "the room..."])
    sums = [[0.0] * bars.n, [0.0] * rows.n]
    for _ in range(CAL_FRAMES):
        read_half(new)
        analyze(old, new)
        for bs, s in ((bars, sums[0]), (rows, sums[1])):
            bs.measure()
            for b in range(bs.n):
                s[b] += db(bs.peak[b])
        old, new = new, old
    for bs, s in ((bars, sums[0]), (rows, sums[1])):
        room = [x / CAL_FRAMES for x in s]
        typical = sorted(room)[bs.n // 2]
        for b in range(bs.n):
            bs.floors[b] = max(room[b], typical) + FLOOR_MARGIN_DB
    room = [x / CAL_FRAMES for x in sums[0]]
    typical = sorted(room)[BARS // 2]
    print("room noise by bar (dB): " + " ".join("%.0f" % r for r in room))
    print("floor %.1f dB (typical bar + %.0f); %d noisier bar(s) get their own"
          % (typical + FLOOR_MARGIN_DB, FLOOR_MARGIN_DB,
             sum(1 for r in room if r > typical)))
    for b in range(BARS):
        peaks[b] = hold[b] = 0
    oled.fill(0)


print("%s v%s" % (PROGRAM, VERSION))
print("N=%d, hop=%d, %d Hz -> %.0f Hz bins, %.0f frames/s"
      % (N, HOP, RATE, BIN_HZ, RATE / HOP))
print("modes: " + ", ".join(MODES) + ".  MODE = next mode, SELECT = freeze, "
      "hold SELECT = re-measure the room")

old, new = 0, 1
for _ in range(10):                          # let the mic settle
    read_half(0)
read_half(old)
frames = 0
banner_until = 0
mode = START_MODE
measure_room()
px_per_db = BAR_H / RANGE_DB

# --- Run --------------------------------------------------------------------

hz_text = "    Hz"
hz_value = 0.0
fft_text = ""
fft_us_sum = 0
fft_us_n = 0
scope_peak = SCOPE_MIN
frozen = False
last_mode_btn = 1
select_frames = 0
t_read = t_dsp = t_draw = 0
report_frames = 0
last_report = time.ticks_ms()
banner_until = BANNER_FRAMES
gc.collect()

try:
    while MAX_FRAMES == 0 or frames < MAX_FRAMES:
        ta = time.ticks_us()
        read_half(new)
        tb = time.ticks_us()
        us = analyze(old, new)
        newest = bufs[new]
        old, new = new, old

        # Buttons, polled once a frame. 20 ms between looks also debounces them.
        b = btn_mode.value()
        if last_mode_btn and not b:
            mode = (mode + 1) % len(MODES)
            banner_until = frames + BANNER_FRAMES
            frozen = False
            oled.fill(0)
        last_mode_btn = b
        if not btn_select.value():
            select_frames += 1
            if select_frames == HOLD_FRAMES:
                frozen = False
                measure_room()
                banner_until = 0
        elif select_frames:
            if select_frames < HOLD_FRAMES:
                frozen = not frozen
                if frozen:
                    freeze_banner()
            select_frames = 0

        bs = rows if mode == WATERFALL_MODE else bars
        bs.measure()
        best_b, best_up = bs.levels()
        hz_value = 0.0
        hz_text = "  --Hz"
        if best_up > PEAK_SHOW_DB:
            try:
                hz_value = bs.peak_hz(best_b)
                hz_text = "%4dHz" % int(hz_value + 0.5)
            except Exception as e:
                report_error("readout", e)

        fft_us_sum += us
        fft_us_n += 1
        if fft_us_n == 25:
            avg = fft_us_sum / fft_us_n
            fft_text = ("FFT %dus" % avg) if avg < 1000 else ("FFT %.1fms" % (avg / 1000))
            fft_us_sum = fft_us_n = 0
        tc = time.ticks_us()

        if not frozen:
            # A bug in one screen must never freeze a live demo: log it to the
            # serial console, say so on the OLED, and keep listening.
            try:
                if mode == BARS_MODE:
                    draw_bars()
                elif mode == WATERFALL_MODE:
                    draw_waterfall()
                elif mode == NOTE_MODE:
                    draw_note()
                else:
                    draw_scope(newest)
            except Exception as e:
                report_error(MODES[mode], e)
                oled.fill_rect(0, 0, W, TOP - 1, 0)
                oled.text("%s error" % MODES[mode], 0, 0, 1)
            oled.show()
        td = time.ticks_us()

        t_read += time.ticks_diff(tb, ta)
        t_dsp += time.ticks_diff(tc, tb)
        t_draw += time.ticks_diff(td, tc)
        frames += 1
        report_frames += 1
        if frames % 25 == 0:
            gc.collect()

        now = time.ticks_ms()
        if time.ticks_diff(now, last_report) >= REPORT_MS:
            secs = time.ticks_diff(now, last_report) / 1000
            work = (t_dsp + t_draw) / report_frames / 1000
            print("%-9s %5.1f fps | wait %4.1f ms  dsp %4.1f ms  draw %4.1f ms | "
                  "work %4.1f of %.0f ms | %s | %s%s"
                  % (MODES[mode], report_frames / secs,
                     t_read / report_frames / 1000, t_dsp / report_frames / 1000,
                     t_draw / report_frames / 1000, work, HOP * 1000 / RATE,
                     fft_text, hz_text.strip(), " (frozen)" if frozen else ""))
            t_read = t_dsp = t_draw = 0
            report_frames = 0
            last_report = now

except KeyboardInterrupt:
    pass

mic.deinit()
splash(["Stopped."])
print("stopped after %d frames" % frames)
