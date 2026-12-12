# Real-time FFT spectrum analyzer: Raspberry Pi Pico 2 + INMP441 mic + 128x64 OLED
#
# Live sound in, spectrum out, 50 times a second:
#
#   mic (I2S) -> Hann window -> 512-point FFT -> power -> 32 log-spaced bars
#
# Every per-sample step runs as native ARM code on the Cortex-M33's FPU:
#   window + int->float    _window()                (this file, asm_thumb)
#   the FFT itself         fft_asm.FFT              (lib/fft_asm.py, asm_thumb)
#   power + band peaks     _power(), _band_max()    (this file, asm_thumb)
# Python only handles 32 bars and a little text, which is what it's good at.
#
# Each frame is a 512-sample (40 ms) window that slides forward 256 samples
# (20 ms), so the screen updates 50 times a second with 25 Hz frequency bins.
#
# Screen:  top line   the loudest frequency in Hz, and the FFT's measured time
#          bars       dB above the room's own noise, with falling peak markers
#          bottom     frequency labels (the bars are log-spaced)
#
# The room's noise is measured for the first second: keep quiet while
# "listening to the room" shows. Each bar's floor is the room's typical level
# plus a margin, and a bar that is unusually noisy (a fan, a furnace, mains
# hum) gets its own higher floor, so a silent room draws an almost empty screen
# and anything new stands out. Stage timings print to serial every 2 s.
#
# Wiring (same as the FFT lab kit):
#   OLED  SPI0   SCK GP2, MOSI GP3, RES GP4, DC GP5, CS GP6
#   Mic   I2S0   SCK GP10, WS GP11, SD GP12
#
# Copy to the Pico as main.py to start at power-up. Ctrl-C stops it.

import gc
import math
import micropython
import time
from array import array
from machine import Pin, SPI, I2S
from uctypes import addressof

import ssd1306
from fft_asm import FFT

PROGRAM = "fast-fft-oled-demo"
VERSION = "1.0.0"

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
TOP = 10                    # first row of the bar area
BASE = 54                   # last row of the bar area
BAR_H = BASE - TOP + 1      # 45 px
LABEL_Y = 56

# --- Scale ------------------------------------------------------------------
RANGE_DB = 50.0             # a full-height bar is this many dB above the floor
FLOOR_MARGIN_DB = 6.0       # each floor sits this far above the room's noise
CAL_FRAMES = 50             # 1 s of room noise measured at startup
PEAK_HOLD = 15              # frames a peak marker waits before it falls
PEAK_SHOW_DB = 15.0         # name a frequency only this far above the floor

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

def make_edges():
    """Bin indices bounding each bar: log-spaced, at least one bin per bar."""
    lo = int(F_LO / BIN_HZ)
    hi = N // 2
    e = [int(lo * (hi / lo) ** (b / BARS) + 0.5) for b in range(BARS + 1)]
    for b in range(1, BARS + 1):
        if e[b] <= e[b - 1]:
            e[b] = e[b - 1] + 1
    e[BARS] = hi
    return e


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

fft = FFT(N)
re, im = fft.make_buffers()
window = array("f", [0.5 - 0.5 * math.cos(2 * math.pi * i / N)
                     for i in range(N)])       # periodic Hann: DC stays in bins 0-1
power = array("f", bytearray(4 * (N // 2)))
band = array("f", bytearray(4 * BARS))
EDGES = make_edges()
edges = array("i", EDGES)
LABELS = make_labels(EDGES)

# Two half-frame buffers, swapped every frame: the window covers the older
# half then the newer one, so nothing is ever copied.
bufs = [bytearray(4 * HOP), bytearray(4 * HOP)]
views = [memoryview(bufs[0]), memoryview(bufs[1])]
HALF = 4 * HOP
re_a = addressof(re)
win_a = addressof(window)
pw_a = addressof(power)
band_a = addressof(band)
edges_a = addressof(edges)
im_a = addressof(im)
ctrl_old = array("i", [HOP, im_a])
ctrl_new = array("i", [HOP, im_a + HALF])
ctrl_old_a = addressof(ctrl_old)
ctrl_new_a = addressof(ctrl_new)

heights = [0] * BARS
peaks = [0] * BARS
hold = [0] * BARS


def read_half(i):
    """Block until HOP fresh samples fill buffer i."""
    mv = views[i]
    got = mic.readinto(mv)
    while got < HALF:
        got += mic.readinto(mv[got:])


def analyze(old, new):
    """Window, FFT and band peaks for one frame. Returns the FFT time in us."""
    _window(addressof(bufs[old]), re_a, win_a, ctrl_old_a)
    _window(addressof(bufs[new]), re_a + HALF, win_a + HALF, ctrl_new_a)
    t0 = time.ticks_us()
    fft.run(re, im)
    t1 = time.ticks_us()
    _power(re_a, im_a, pw_a, N // 2)
    _band_max(pw_a, edges_a, band_a, BARS)
    return time.ticks_diff(t1, t0)


def db(p):
    return 10.0 * math.log10(p + 1.0)       # +1 keeps log() finite in silence


def splash(lines):
    oled.fill(0)
    for i, s in enumerate(lines):
        oled.text(s, (W - 8 * len(s)) // 2, 8 + 12 * i, 1)
    oled.show()


def peak_hz(b):
    """Loudest frequency inside bar b, refined between bins."""
    lo, hi = EDGES[b], EDGES[b + 1]
    k = lo
    for j in range(lo + 1, hi):
        if power[j] > power[k]:
            k = j
    if 0 < k < N // 2 - 1:
        a, c, d = db(power[k - 1]), db(power[k]), db(power[k + 1])
        den = a - 2 * c + d
        if den < 0:
            return (k + 0.5 * (a - d) / den) * BIN_HZ
    return k * BIN_HZ


# --- Measure the room -------------------------------------------------------

print("%s v%s" % (PROGRAM, VERSION))
print("N=%d, hop=%d, %d Hz -> %.0f Hz bins, %.0f frames/s"
      % (N, HOP, RATE, BIN_HZ, RATE / HOP))
splash(["Real-time FFT", "512-pt, ARM asm", "", "listening to", "the room..."])

for _ in range(10):                          # let the mic settle
    read_half(0)

old, new = 0, 1
read_half(old)
sums = [0.0] * BARS
for _ in range(CAL_FRAMES):
    read_half(new)
    analyze(old, new)
    for b in range(BARS):
        sums[b] += db(band[b])
    old, new = new, old
room = [s / CAL_FRAMES for s in sums]
typical = sorted(room)[BARS // 2]
floors = [max(r, typical) + FLOOR_MARGIN_DB for r in room]
px_per_db = BAR_H / RANGE_DB
print("room noise by bar (dB): " + " ".join("%.0f" % r for r in room))
print("floor %.1f dB (typical bar + %.0f); %d noisier bar(s) get their own"
      % (typical + FLOOR_MARGIN_DB, FLOOR_MARGIN_DB,
         sum(1 for r in room if r > typical)))

# --- Run --------------------------------------------------------------------

hz_text = "    Hz"
fft_text = ""
fft_us_sum = 0
fft_us_n = 0
t_read = t_dsp = t_draw = 0
frames = 0
report_frames = 0
last_report = time.ticks_ms()
gc.collect()

try:
    while MAX_FRAMES == 0 or frames < MAX_FRAMES:
        ta = time.ticks_us()
        read_half(new)
        tb = time.ticks_us()
        us = analyze(old, new)
        old, new = new, old

        # Bars, peak markers and the bar furthest above its own floor.
        best_b = 0
        best_up = -999.0
        for b in range(BARS):
            up = db(band[b]) - floors[b]
            if up > best_up:
                best_up = up
                best_b = b
            h = int(up * px_per_db)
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

        if best_up > PEAK_SHOW_DB:
            hz_text = "%4dHz" % int(peak_hz(best_b) + 0.5)
        else:
            hz_text = "  --Hz"

        fft_us_sum += us
        fft_us_n += 1
        if fft_us_n == 25:
            avg = fft_us_sum / fft_us_n
            fft_text = ("FFT %dus" % avg) if avg < 1000 else ("FFT %.1fms" % (avg / 1000))
            fft_us_sum = fft_us_n = 0
        tc = time.ticks_us()

        oled.fill(0)
        oled.text(hz_text, 0, 0, 1)
        oled.text(fft_text, W - 8 * len(fft_text), 0, 1)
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
            print("%5.1f fps | wait %4.1f ms  dsp %4.1f ms  draw %4.1f ms | "
                  "work %4.1f of %.0f ms | %s | %s"
                  % (report_frames / secs, t_read / report_frames / 1000,
                     t_dsp / report_frames / 1000, t_draw / report_frames / 1000,
                     work, HOP * 1000 / RATE, fft_text, hz_text.strip()))
            t_read = t_dsp = t_draw = 0
            report_frames = 0
            last_report = now

except KeyboardInterrupt:
    pass

mic.deinit()
splash(["Stopped."])
print("stopped after %d frames" % frames)
