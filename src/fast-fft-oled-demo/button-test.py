# Button test for the Fast FFT OLED demo: are MODE and SELECT wired right?
#
# The demo expects two push buttons, each between a GPIO pin and GND:
#   MODE    GP14 (physical pin 19)
#   SELECT  GP15 (physical pin 20)
# It reads them with the Pico's internal pull-ups, so a released button reads
# 1 and a pressed button reads 0. This test reads them the same way.
#
# Run it, then press each button a few times:
#   mpremote run src/fast-fft-oled-demo/button-test.py
# (or open it in Thonny and press Run). Ctrl-C stops it. Press reset or unplug
# and replug afterwards to start the demo again.
#
# What it shows, on the OLED (if one is connected) and the serial console:
#   - each button's box fills while you hold it down, and counts presses
#   - "PASS" once both buttons have been pressed and released
# And what it catches:
#   - a button that reads pressed with no finger on it. Usually a 4-leg button
#     turned 90 degrees on the breadboard, so the pin is wired straight to GND
#   - a press that shows up on the wrong pin (a wire one hole off), by watching
#     the other free GPIO pins as well
#   - a button that never responds, with a checklist after 20 seconds

import time
from machine import Pin, SPI

PROGRAM = "button-test"
VERSION = "1.0.0"

BUTTONS = (("MODE", 14, 19), ("SELECT", 15, 20))   # name, GPIO, physical pin
# Free pins watched for a misplaced wire. Leaves out the OLED (GP2-6), the
# microphone (GP10-12), the buttons, and GP23-25 and GP29, which the board
# uses itself.
WATCH = (0, 1, 7, 8, 9, 13, 16, 17, 18, 19, 20, 21, 22, 26, 27, 28)
POLL_MS = 10
DEBOUNCE = 3                # equal reads in a row (30 ms) before a change counts
HINT_AFTER_S = 20
RUN_SECONDS = 0             # 0 = run until Ctrl-C; set for a timed test run

# --- OLED: optional, same wiring as the demo ----------------------------------
oled = None
try:
    import ssd1306
    spi = SPI(0, baudrate=10_000_000, sck=Pin(2), mosi=Pin(3))
    oled = ssd1306.SSD1306_SPI(128, 64, spi, Pin(5), Pin(4), Pin(6))
except Exception as e:      # no driver in :lib or no display: serial only
    print("(no OLED: %s; results on serial only)" % e)


class Button:
    def __init__(self, name, gpio, phys):
        self.name, self.gpio, self.phys = name, gpio, phys
        self.pin = Pin(gpio, Pin.IN, Pin.PULL_UP)
        self.state = 1          # debounced level: 1 released, 0 pressed
        self.run = 0            # reads in a row that differ from self.state
        self.presses = 0
        self.releases = 0
        self.down_at = 0

    def update(self, now):
        """Debounce one read. Returns 'press', 'release' or None."""
        v = self.pin.value()
        if v == self.state:
            self.run = 0
            return None
        self.run += 1
        if self.run < DEBOUNCE:
            return None
        self.state, self.run = v, 0
        if v == 0:
            self.presses += 1
            self.down_at = now
            return "press"
        self.releases += 1
        return "release"


buttons = [Button(*b) for b in BUTTONS]
watched = {}
for g in WATCH:
    p = Pin(g, Pin.IN, Pin.PULL_UP)
    watched[g] = [p, 1, 0]      # pin, debounced level, run
time.sleep_ms(50)               # let the pull-ups settle
for g in list(watched):
    if watched[g][0].value() == 0:
        del watched[g]          # already held low by something else: not ours

print("%s v%s" % (PROGRAM, VERSION))
print("Press MODE (GP14) and SELECT (GP15) a few times each. Ctrl-C to stop.")

# --- A button that reads pressed before anyone touches it ---------------------
stuck = []
for b in buttons:
    lows = 0
    for _ in range(20):
        lows += b.pin.value() == 0
        time.sleep_ms(10)
    if lows == 20:
        stuck.append(b)
        print("PROBLEM: %s (GP%d) reads PRESSED with nothing touching it."
              % (b.name, b.gpio))
        print("  The pin is connected to GND all the time. With a 4-leg button,")
        print("  it is probably turned 90 degrees: wire it using two legs on")
        print("  opposite corners (diagonal), which are always on opposite")
        print("  sides of the switch.")
        b.state = 0             # so its first real release isn't mistaken for one

status = "press each one"
status_until = 0


def draw():
    if oled is None:
        return
    oled.fill(0)
    title = "Button test"
    oled.text(title, (128 - 8 * len(title)) // 2, 0, 1)
    for i, b in enumerate(buttons):
        x, y, w, h = 2 + i * 64, 11, 60, 38
        down = b.state == 0
        if down:
            oled.fill_rect(x, y, w, h, 1)
        else:
            oled.rect(x, y, w, h, 1)
        c = 0 if down else 1
        for j, s in enumerate((b.name, "GP%d" % b.gpio, "x%d" % b.presses)):
            oled.text(s, x + (w - 8 * len(s)) // 2, y + 4 + 11 * j, c)
    oled.text(status[:16], (128 - 8 * len(status[:16])) // 2, 55, 1)
    oled.show()


def works(b):
    """A real press and release, not just a stuck button letting go."""
    return b.presses > 0 and b.releases > 0


def overall():
    if any(b.state == 0 and b in stuck for b in buttons):
        return "GP%d stuck low!" % [b for b in buttons if b in stuck][0].gpio
    done = [works(b) for b in buttons]
    if all(done):
        return "PASS - all good"
    if done[0]:
        return "now press SELECT"
    if done[1]:
        return "now press MODE"
    return "press each one"


status = overall()
draw()
t0 = time.ticks_ms()
hinted = False
passed = False

try:
    while RUN_SECONDS == 0 or time.ticks_diff(time.ticks_ms(), t0) < RUN_SECONDS * 1000:
        now = time.ticks_ms()
        changed = False
        for b in buttons:
            ev = b.update(now)
            if ev == "press":
                print("%-6s GP%d pressed   (press #%d)" % (b.name, b.gpio, b.presses))
                changed = True
            elif ev == "release":
                if b in stuck:
                    stuck.remove(b)
                    print("%-6s GP%d released: no longer stuck" % (b.name, b.gpio))
                else:
                    print("%-6s GP%d released after %d ms"
                          % (b.name, b.gpio, time.ticks_diff(now, b.down_at)))
                changed = True

        # A press that lands on some other pin means a wire is in the wrong hole.
        for g, w in watched.items():
            v = w[0].value()
            if v == w[1]:
                w[2] = 0
                continue
            w[2] += 1
            if w[2] >= DEBOUNCE:
                w[1], w[2] = v, 0
                if v == 0:
                    print("WRONG PIN? A press showed up on GP%d. The demo expects MODE on"
                          " GP14 (pin 19) and SELECT on GP15 (pin 20)." % g)
                    status = "press on GP%d?!" % g
                    status_until = time.ticks_add(now, 3000)
                    changed = True

        if time.ticks_diff(now, status_until) >= 0:
            s = overall()
            if s != status:
                status, changed = s, True
        if not passed and all(works(b) for b in buttons):
            passed = True
            print("PASS: both buttons work. The demo will see them.")

        if not hinted and not passed and time.ticks_diff(now, t0) > HINT_AFTER_S * 1000:
            hinted = True
            for b in buttons:
                if b.presses == 0 and b not in stuck:
                    print("No press seen on %s yet. Check that:" % b.name)
                    print("  - one leg is wired to GP%d (physical pin %d)" % (b.gpio, b.phys))
                    print("  - the diagonally opposite leg goes to GND (e.g. pin 18 or 23),")
                    print("    not to 3V3: the pull-up already supplies the high level")

        if changed:
            draw()
        time.sleep_ms(POLL_MS)
except KeyboardInterrupt:
    pass

print()
for b in buttons:
    print("%-6s GP%d: %d press(es), %d release(s)%s"
          % (b.name, b.gpio, b.presses, b.releases, "  STUCK LOW" if b in stuck else ""))
print("PASS" if passed else "Not passed yet: each button needs one press and release.")
if oled:
    status = "PASS - all good" if passed else "stopped"
    draw()
