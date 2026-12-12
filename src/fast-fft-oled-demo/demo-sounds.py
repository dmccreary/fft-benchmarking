#!/usr/bin/env python3
"""Play a guided live-demo soundtrack for the Fast FFT OLED demo.

Run this on a laptop next to the Pico. It walks through all four screens of
the demo, one sound at a time. Each step says which screen to be on (press the
Pico's MODE button when it tells you to) and prints a line you can say while
the sound plays. Press Enter to play the next step.

    python3 demo-sounds.py            # step through the tour, Enter to advance
    python3 demo-sounds.py --auto     # play everything back to back
    python3 demo-sounds.py --list     # show the steps without playing them

Standard library only. Playback uses afplay on macOS, aplay on Linux and
winsound on Windows. The speech step uses macOS `say`; elsewhere it prints the
line for you to read aloud. Start the Pico first and let it finish "listening
to the room". Laptop speakers at about a quarter of full volume worked well
15 inches from the microphone.
"""

import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import wave

RATE = 44100
SPEECH = "Time to transform! A real time F F T, on a five dollar chip."


def envelope(n, ramp_s=0.03):
    r = int(ramp_s * RATE)
    return [min(1.0, i / r, (n - 1 - i) / r) for i in range(n)]


def tones(freqs, secs, amp):
    n = int(RATE * secs)
    env = envelope(n)
    return [env[i] * sum(amp * math.sin(2 * math.pi * f * i / RATE) for f in freqs)
            for i in range(n)]


def glide(f0, f1, secs, amp, log=True):
    """A tone sliding from f0 to f1: log for a sweep, linear for a slow bend."""
    n = int(RATE * secs)
    env = envelope(n)
    out, phase = [], 0.0
    for i in range(n):
        t = i / n
        f = f0 * (f1 / f0) ** t if log else f0 + (f1 - f0) * t
        phase += 2 * math.pi * f / RATE
        out.append(env[i] * amp * math.sin(phase))
    return out


def silence(secs):
    return [0.0] * int(RATE * secs)


def join(*parts):
    out = []
    for p in parts:
        out.extend(p)
    return out


SAY = "say"     # marks the step that speaks instead of playing a sound

# (screen, title, a line to say while it plays, the sound)
STEPS = [
    ("BARS", "Single tone, 1 kHz",
     "One frequency, one spike. The readout says 1000 Hz even though each FFT "
     "bin is 25 Hz wide.",
     lambda: tones([1000], 3.0, 0.85)),
    ("BARS", "Phone keypad tone: the '5' key",
     "Every keypad button is two tones at once, 770 Hz and 1336 Hz. Two "
     "spikes: that's how a phone decodes your dialing.",
     lambda: tones([770, 1336], 3.0, 0.42)),
    ("BARS", "A-major chord: A4, E5, C#6",
     "Three notes, three spikes. On a log axis, equal musical intervals take "
     "equal widths of the screen.",
     lambda: tones([440, 659.26, 1108.73], 3.0, 0.28)),
    ("WATERFALL", "Sweep up and down, then the chord",
     "Now we can see time. The newest sound enters at the right edge and high "
     "pitches are at the top. The sweep draws a mountain; the chord draws "
     "three parallel lines.",
     lambda: join(glide(300, 4000, 1.2, 0.85), glide(4000, 300, 1.2, 0.85),
                  silence(0.4), tones([440, 659.26, 1108.73], 1.5, 0.28))),
    ("WATERFALL", "Speech",
     "Speech is a moving pattern: harmonics stacked over each other, shifting "
     "with every syllable. This picture is what speech recognizers start from.",
     SAY),
    ("NOTE", "A4: 440 Hz",
     "The loudest pitch, named as a musical note. A 440 Hz tone is A4, dead "
     "in tune.",
     lambda: tones([440], 3.0, 0.85)),
    ("NOTE", "Bend from 430 Hz to 450 Hz",
     "Watch the needle move from flat, through in tune, to sharp. Near A4, "
     "one hertz is about four cents.",
     lambda: glide(430, 450, 4.0, 0.85, log=False)),
    ("NOTE", "C5, E5, G4",
     "A few more notes. A whistle or a guitar works too.",
     lambda: join(tones([523.25], 1.2, 0.85), silence(0.25),
                  tones([659.26], 1.2, 0.85), silence(0.25),
                  tones([392.0], 1.2, 0.85))),
    ("SCOPE", "Sine waves: 1 kHz, then 300 Hz",
     "This is the raw sound wave, the time domain the FFT starts from: ten "
     "cycles of a 1 kHz tone in 10 ms, then three cycles of 300 Hz.",
     lambda: join(tones([1000], 2.0, 0.85), silence(0.3), tones([300], 2.0, 0.85))),
    ("SCOPE", "The keypad tone again",
     "In time it's a tangled, beating wave. Go back to the bars and it's two "
     "clean spikes. That's the FFT's superpower.",
     lambda: tones([770, 1336], 4.0, 0.42)),
]


def write_wav(samples, path):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(32767 * max(-1.0, min(1.0, s))))
                               for s in samples))


def play(path):
    if sys.platform == "darwin":
        subprocess.run(["afplay", path], check=False)
    elif sys.platform.startswith("win"):
        import winsound
        winsound.PlaySound(path, winsound.SND_FILENAME)
    elif shutil.which("aplay"):
        subprocess.run(["aplay", "-q", path], check=False)
    else:
        print("  (no audio player found; the sound is in %s)" % path)


def speak(text):
    if shutil.which("say"):
        subprocess.run(["say", "-r", "170", text], check=False)
    else:
        print("  (no `say` command here, so read it aloud yourself:)")
        print("  \"%s\"" % text)


def main():
    auto = "--auto" in sys.argv
    if "--list" in sys.argv:
        screen = None
        for i, (scr, title, line, _) in enumerate(STEPS, 1):
            if scr != screen:
                print("\n%s%s" % (scr, "" if screen is None else "  (press MODE)"))
                screen = scr
            print("  %2d. %s\n      %s" % (i, title, line))
        return
    tmp = tempfile.mkdtemp(prefix="fft-demo-")
    print("Fast FFT OLED demo tour: %d steps over 4 screens.%s"
          % (len(STEPS), "" if auto else " Press Enter to play each one."))
    print("Start on the BARS screen, the one the Pico shows at power-up.")
    screen = "BARS"
    for i, (scr, title, line, make) in enumerate(STEPS, 1):
        if scr != screen:
            print("\n>>> Press MODE: switch to the %s screen." % scr)
            screen = scr
        if auto:
            print("\n%d/%d  %s: %s" % (i, len(STEPS), scr, title))
        else:
            input("\n[Enter] %d/%d  %s: %s " % (i, len(STEPS), scr, title))
        print("  " + line)
        if make is SAY:
            speak(SPEECH)
        else:
            path = os.path.join(tmp, "step%d.wav" % i)
            write_wav(make(), path)
            play(path)
    print("\n>>> Press MODE to return to BARS. Not bad for a $5 chip!")


if __name__ == "__main__":
    main()
