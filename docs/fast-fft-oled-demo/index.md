---
title: "Fast FFT OLED Demo: A Real-Time Spectrum Analyzer"
description: A Raspberry Pi Pico 2 listens through an INMP441 microphone and shows the sound four ways on a 128x64 OLED (bars, waterfall, note tuner and oscilloscope) 50 times a second, with every per-sample step in ARM assembly.
image: fast-fft-oled-demo/img/social-preview.png
og:image: fast-fft-oled-demo/img/social-preview.png
twitter:image: fast-fft-oled-demo/img/social-preview.png
social:
   cards: false
---

# Fast FFT OLED Demo: A Real-Time Spectrum Analyzer

!!! mascot-welcome "Time to transform, live!"
    ![Echo waving welcome](../img/mascot/welcome.png){ class="mascot-admonition-img" }
    Everything in this course has been building to this: a $5 chip that listens to the
    room and shows you every frequency in it, 50 times a second. Let's tune in.

![A test tone sweeping from 300 Hz to 5 kHz on the OLED. A single tall bar glides from left to right while the readout counts up the frequency and the FFT time holds steady near 880 microseconds.](img/sweep.gif){ width="560" }

*A tone sweeping from 300 Hz to 5 kHz, captured from the real OLED. The readout in the top
left follows it to the hertz, and the FFT time in the top right never budges.*

This demo is a complete **real-time spectrum analyzer** running on a Raspberry Pi Pico 2.
Sound comes in through the INMP441 microphone, a 512-point FFT runs every 20 milliseconds,
and the OLED shows the result four ways: dancing bars, a scrolling waterfall, a musical-note
tuner, or the raw sound wave. The FFT itself takes **0.85 ms**, so even the busiest screen
leaves the chip idle for 40% of every frame.

That speed is the whole point. [Lab 24](../labs/24-realtime-analyzer/index.md) built this same
pipeline in plain MicroPython, and it managed 12 frames a second, four times too slow to keep
up with the sound. This demo is the same idea with every per-sample step moved into ARM
assembly, and it runs at 50.

## Four Screens, Two Buttons

![The demo's four screens: bars showing a three-note chord, a waterfall showing a sweep and a chord, a note tuner showing A4 in tune, and a scope showing a 1 kHz sine wave.](img/four-modes.png)

All four screens run from the same FFT, 50 times a second:

| Screen | What it shows | Sounds to try |
|---|---|---|
| **1. Bars** | 32 bars, one per slice of the spectrum, with falling peak markers | tones, chords, keypad tones |
| **2. Waterfall** | a scrolling spectrogram of the last 2.5 seconds, newest at the right | sweeps, speech, music |
| **3. Note** | the loudest pitch as a musical note, with a tuning needle | a whistle, a sung note, an instrument |
| **4. Scope** | the raw sound wave, before the FFT | pure tones, then a keypad tone |

Two push buttons pick and hold the screen:

| Button | Press | Hold for 1 second |
|---|---|---|
| **MODE** (GP14) | go to the next screen; its name shows for a second | — |
| **SELECT** (GP15) | freeze the picture (`HOLD` appears top right); press again to resume | re-measure the room's noise |

The FFT and the serial timing report keep running while the picture is frozen. You can stop
on an interesting screen, talk about it, then pick up where the sound is now.

## Screen 1: Bars

The demo starts on the bars screen. Here's what each part of it means:

![The demo's screen with five labeled parts: the loudest frequency at top left, the FFT run time at top right, a bar showing dB above the room's noise, a peak marker hovering above a bar, and a log-spaced frequency axis from 100 Hz to 6.4 kHz.](img/screen-anatomy.png)

- **Loudest frequency.** The bar that stands furthest above its own noise floor, refined
  *between* FFT bins. Each bin is 25 Hz wide, yet a 1 kHz tone reads `1000Hz`, not
  "somewhere from 988 to 1013".
- **FFT run time.** Measured on the chip with `time.ticks_us()` around every transform and
  averaged over 25 frames. This is the number the whole course has been chasing.
- **Bars.** Each bar is the loudest frequency bin in its slice of the spectrum, in **dB above
  the room's own noise**. A full-height bar is 50 dB above the floor.
- **Peak markers.** The short line over a bar marks its recent maximum. It holds for 15 frames,
  then falls one pixel per frame, so you can see where a sound just was.
- **Log-spaced axis.** 32 bars cover 100 Hz to 6.4 kHz. Above about 300 Hz, each bar is about
  14% higher in frequency than the one before it, the way your ear hears pitch. The lowest few
  bars are one FFT bin (25 Hz) each, because no FFT can split frequencies finer than a bin.

### Sounds on the Bars Screen

Every screen on this page is a real capture from the demo, made while a laptop played test
sounds 15 inches from the microphone.

| What you hear | What the FFT sees |
|---|---|
| **A quiet room.** The demo measured this room's noise when it started, so silence draws an almost empty screen. | ![A nearly empty spectrum: the readout shows --Hz and only a few tiny bars flicker at the low end.](img/quiet.png){ width="300" } |
| **A 1 kHz tone.** One frequency, one spike. The readout says `1000Hz` exactly. | ![A single tall spike just left of the 2k label, with the readout showing 1000Hz.](img/tone-1khz.png){ width="300" } |
| **A phone keypad tone (the "5" key).** Every keypad button plays two tones at once, here 770 Hz and 1336 Hz. Two spikes, which is exactly how a phone exchange decodes your dialing. | ![Two separate spikes around 770 and 1336 Hz, with the readout showing 770Hz.](img/dtmf-5.png){ width="300" } |
| **An A-major chord** (440, 659 and 1109 Hz). Three notes, three spikes. On a log axis, equal musical intervals take equal widths, so a chord has the same *shape* in any key. | ![Three distinct spikes between 400 Hz and 1.2 kHz, with the readout showing 1109Hz.](img/chord.png){ width="300" } |
| **A voice saying "Time to transform! A real time FFT, on a five dollar chip."** Speech is rich: a low fundamental, a ladder of harmonics, and a shape that changes with every syllable. | ![An animated spectrum of speech: clusters of bars rise and fall across 200 Hz to 3 kHz with each syllable.](img/time-to-transform.gif){ width="300" } |

!!! mascot-thinking "The keypad tone is a decoder waiting to happen"
    ![Echo thinking](../img/mascot/thinking.png){ class="mascot-admonition-img" }
    Look at the keypad screen again: two clean spikes, each at a frequency you could name.
    Find the two tallest bars, look up which row and column they belong to, and you've
    built a phone-tone decoder. That's one of the project ideas in the
    [Capstone](../labs/35-capstone/index.md), and this screen shows it's within reach.

## Screen 2: Waterfall

![A waterfall display: a tone sweeping up and down draws a mountain shape that scrolls left, followed by three parallel lines from a chord, then the shifting stacked patterns of speech.](img/waterfall.gif){ width="560" }

*A sweep up and down, an A-major chord, then speech: "Time to transform! A real time FFT,
on a five dollar chip."*

The bars only show *now*. The waterfall shows the last 2.5 seconds, too. Every frame, the whole
picture scrolls one pixel to the left and the newest spectrum is painted down the right-hand
edge as a single column. Pitch runs up the screen in 54 log-spaced rows, from 100 Hz at the
bottom to 6.4 kHz at the top. Time runs from right (now) to left (2.5 seconds ago).

| What you hear | What the waterfall shows |
|---|---|
| **A sweep, then a chord.** The sweep up and back down draws a mountain. The chord draws three parallel lines, one per note, because each note holds its pitch. | ![The right side of a sweep's mountain shape on the left, and three horizontal lines from a chord on the right.](img/waterfall-sweep.png){ width="300" } |
| **Speech.** Each syllable is a stack of harmonics that rises and falls with the pitch of the voice. This picture, a **spectrogram**, is where speech recognizers start. | ![Scattered clusters of pixels in stacked bands, the spectrogram of speech.](img/waterfall-speech.png){ width="300" } |

An OLED pixel is either on or off, so how can it show "a bit loud" versus "very loud"? The
waterfall uses **dithering**. A cell more than 18 dB above the room's noise is solid. More than
10 dB lights every other pixel in a checkerboard, and more than 5 dB lights one pixel in four.
Your eye blends the patterns into three shades of grey, the same trick newspapers use to print
photographs.

The scrolling is nearly free. `scroll()` is a single call into MicroPython's C framebuffer
code, so Python only touches the 54 pixels of the new column.

## Screen 3: Note

![The note screen as a tone bends from 430 to 450 Hz: the big letters read A4 while the needle slides from left of centre, through in tune, to right of centre.](img/note-glide.gif){ width="450" }

*A tone bending from 430 Hz to 450 Hz. The needle moves from flat, through "in tune", to sharp.*

The note screen names the loudest frequency as a musical note. Pitch is logarithmic: every
octave doubles the frequency, and every octave has 12 semitones. So the number of semitones
above or below A4 (440 Hz) is `12 × log2(f / 440)`. The demo adds 69 to turn that into a
**MIDI note number**, where 69 is A4 and 60 is middle C:

```
n = 12 × log2(f / 440) + 69
```

Round `n` to the nearest whole number and you have the note. The leftover fraction, times 100,
is how many **cents** sharp or flat the sound is. A cent is 1/100 of a semitone. The needle
covers ±50 cents, and anything within ±5 cents reads "in tune".

| A4 at 440 Hz | A4 at 432 Hz | A4 at 446 Hz |
|---|---|---|
| ![A4, needle centred, in tune.](img/note-a4.png){ width="240" } | ![A4, needle left of centre, -30 cents.](img/note-flat.png){ width="240" } | ![A4, needle right of centre, +25 cents.](img/note-sharp.png){ width="240" } |

How precise is it? Peak interpolation makes the readout good to about 1 Hz. In testing, a
440 Hz tone read 439–440 Hz and a 392 Hz tone read 391–392 Hz. Near A4, 1 Hz is about 4 cents,
which is close enough to tune a guitar string. Low notes are harder: near A2 (110 Hz), 1 Hz is
16 cents.

!!! mascot-warning "It names the loudest pitch, not always the one you hear"
    ![Echo with a warning](../img/mascot/warning.png){ class="mascot-admonition-img" }
    Pure tones and whistles are easy. A voice or an instrument is a stack of harmonics, and the
    fundamental isn't always the loudest. If the second harmonic wins, the screen names a note
    an octave too high. If the third wins, it's an octave and a fifth too high. Real tuners
    hunt for the fundamental, and teaching this one to do the same makes a good project.

## Screen 4: Scope

![The scope screen showing ten cycles of a 1 kHz sine wave.](img/scope-1khz.png){ width="400" }

The scope screen draws the sound *before* the FFT: the newest 10 ms of raw microphone samples,
one sample per pixel. This is the **time domain**, which is what the FFT starts from.

| What you hear | What the scope shows |
|---|---|
| **A 300 Hz sine wave.** Three cycles in 10 ms, where the 1 kHz tone above fits ten. | ![Three cycles of a sine wave.](img/scope-300hz.png){ width="300" } |
| **The keypad "5" tone again.** Two tones drift in and out of step, so the wave swells and shrinks. It looks like a tangle here, yet the bars screen shows the same sound as two clean spikes. Turning one picture into the other is the FFT's whole job. | ![A tangled wave whose height swells and shrinks.](img/scope-keypad.png){ width="300" } |

Two tricks keep the trace steady:

- **A trigger.** Like a real oscilloscope, the trace starts where the wave first crosses upward
  through its average. A steady tone draws in the same place every frame instead of jittering
  sideways.
- **Auto-zoom.** The trace scales to fit the loudest recent peak, then relaxes slowly. A
  minimum zoom stops it from magnifying the room's hiss to full height.

## How Fast Is It?

![A bar chart of processing time per frame. Lab 24 as written takes 82.9 ms, mostly FFT. Lab 24 with the assembly FFT takes 22.2 ms, still over the 20 ms budget. This demo takes 7.7 ms, well under it.](img/frame-time.png)

A new frame of sound arrives every **20 ms**: 256 fresh samples at 12,800 samples per second.
Anything that takes longer falls behind the microphone. All three versions below were
measured on the same Pico 2:

| Version | FFT | Other processing | Drawing | **Total per frame** | Frame rate |
|---|---|---|---|---|---|
| Lab 24 as written (pure-Python FFT, 256 points) | 61.2 ms | 13.8 ms | 7.9 ms | **82.9 ms** | 12 fps |
| Lab 24 with the assembly FFT swapped in (256 points) | 0.5 ms | 14.0 ms | 7.7 ms | **22.2 ms** | 45 fps |
| This demo, bars screen (512 points, all DSP in assembly) | 0.85 ms | 2.75 ms | 4.1 ms | **7.7 ms** | 50 fps |

"Other processing" is capture, windowing and magnitudes in Lab 24. In the demo it's the
windowing, power, band peaks and the bar arithmetic.

Here's the surprise in the middle row. Swapping in the assembly FFT made the FFT **120 times
faster**, but the whole frame only got **3.7 times** faster, and it still missed the 20 ms
deadline. Once the FFT was quick, the Python loops around it became the slow part. That's
Amdahl's law from [Lab 24](../labs/24-realtime-analyzer/index.md): your speedup is capped by
the part you *didn't* speed up.

The demo fixes the rest. It finishes each frame in under 8 ms, then spends the remaining 12 ms
simply waiting for the microphone. It also does twice the work of Lab 24, with a 512-point FFT
for 25 Hz bins instead of 50 Hz ones.

Every screen fits in the 20 ms frame. The first number in each range is a quiet room; the
second is with loud test sounds playing, which gives the screens more to draw:

| Screen | Work per frame | Spare time per frame |
|---|---|---|
| Bars | 7–9 ms | 11–13 ms |
| Waterfall | 11–13 ms | 7–9 ms |
| Note | 7–10 ms | 10–13 ms |
| Scope | 12–16 ms | 4–8 ms |

The scope is the most expensive screen. Python shifts 256 raw samples and draws 127 line
segments every frame, and a loud, jagged wave means longer lines. Even then it has 4 ms to
spare.

## How It Gets So Fast

None of this speed comes from a cleverer algorithm. `fft_asm` is the radix-2 Cooley–Tukey FFT,
published in 1965 and run on the minicomputers of the 1970s and 1980s. A 512-point transform
was 2,304 butterflies then, and it's 2,304 butterflies now. What changed is the hardware
underneath: a floating-point unit on the chip, a 150 MHz clock, and hand-written assembly with
no interpreter in the way.

The pipeline is the same one you built in Lab 24:

```
mic (I2S) -> Hann window -> 512-point FFT -> power -> 32 band peaks -> draw
             assembly       assembly          assembly  assembly        Python
```

Four ideas do the heavy lifting.

**1. Every per-sample loop runs as ARM assembly.** Anything that touches all 512 samples, or
all 256 frequency bins, is an `@micropython.asm_thumb` function using the Cortex-M33's FPU:

- `_window()` converts each 24-bit microphone sample to a float and multiplies it by the
  Hann window, in one pass.
- `fft_asm.FFT` is the assembly FFT from [Lab 31](../labs/31-assembly-fft/index.md), unchanged.
- `_power()` squares and adds each bin's real and imaginary parts.
- `_band_max()` finds the loudest bin inside each of the 32 bars.

Python only touches a few dozen numbers per frame, one per bar or waterfall row. Here's the whole power routine. Each
pass through the loop handles one frequency bin, in eleven instructions:

```python
--8<-- "src/fast-fft-oled-demo/main.py:power"
```

**2. The window slides instead of starting over.** Each FFT looks at 512 samples (40 ms of
sound) but moves forward by only 256 (20 ms). You get 25 Hz frequency bins *and* 50 updates a
second. The two halves live in separate buffers that swap roles every frame, so nothing is
ever copied.

**3. No square roots, almost no logarithms.** The bars need loudness in dB, and dB comes from
power directly: `10 × log10(re² + im²)`. So the demo never takes a square root. It calls
`log10()` only 32 times per frame, once per bar, not 256 times.

**4. A small microphone buffer.** The I2S buffer holds only 160 ms of audio. If the demo ever
fell behind, the screen could lag at most that far behind the sound, never seconds.

!!! mascot-tip "Measure every stage, every time"
    ![Echo giving a tip](../img/mascot/tip.png){ class="mascot-admonition-img" }
    The demo prints its own stage timings to the serial port every two seconds. A line like
    `wait 11.7 ms  dsp 3.6 ms  draw 4.3 ms | work 7.9 of 20 ms` is a live health check.
    As long as `work` stays under 20, you're keeping up with the microphone.

## A Scale That Adapts to the Room

A spectrum analyzer that fills the screen with noise in a quiet room isn't much of a demo.
So the demo spends its first second **listening to the room** before it draws anything:

![The startup screen: "Real-time FFT, 512-pt, ARM asm, listening to the room..."](img/splash.png){ width="400" }

It measures the average noise in every bar and sets each bar's floor 6 dB above the room's
typical level. A bar that's unusually noisy, such as one sitting on a furnace fan or mains
hum, gets its own higher floor, so it doesn't sit permanently lit. After that, a bar's height
means "this many dB louder than this room usually is", and anything new stands out. If the
room changes, say a fan switches on, hold SELECT for a second to measure it again.

The frequency readout uses **peak interpolation** to beat the 25 Hz bin width. It takes the
loudest bin and its two neighbours, in dB, and fits a parabola through the three points. The
top of that parabola lands *between* bins:

```
offset = 0.5 × (left − right) / (left − 2 × centre + right)
frequency = (bin + offset) × 25 Hz
```

That's how a 1 kHz tone reads `1000Hz` and the sweep reads smoothly through every hertz in
between.

## Run It Yourself

**Hardware:** the standard FFT lab kit. The demo uses the OLED, the microphone and two push
buttons.

| Part | Pins |
|---|---|
| SSD1306/SSD1309 128×64 OLED, SPI0 | SCK GP2, MOSI GP3, RES GP4, DC GP5, CS GP6 |
| INMP441 microphone, I2S0 | SCK GP10, WS GP11, SD GP12 |
| MODE and SELECT push buttons | GP14 and GP15, each with its other leg to GND. The Pico's internal pull-ups do the rest. |

**Install:** plug in the Pico 2, close Thonny, and run the upload script from the repository
root. As `main.py` the demo starts every time the Pico powers up.

```bash
src/fast-fft-oled-demo/upload-code.sh
```

!!! note "One command uploads the demo *and* its supporting libraries"
    The demo's code lives in three different folders of the repository, and a fresh Pico 2
    has none of it. `upload-code.sh` gathers everything the demo imports, plus the button
    test, and copies all five files in one go:

    | From the repository | To the Pico | What it is |
    |---|---|---|
    | `src/fast-fft-oled-demo/main.py` | `/main.py` | the demo itself |
    | `src/fft-benchmark/device/fft_asm.py` | `/lib/fft_asm.py` | the assembly FFT |
    | `src/fft-benchmark/device/dwt_timer.py` | `/lib/dwt_timer.py` | the cycle timer, which `fft_asm` imports |
    | `src/kits/fft-lab-kit/lib/ssd1306.py` | `/lib/ssd1306.py` | the OLED driver |
    | `src/fast-fft-oled-demo/button-test.py` | `/button-test.py` | a wiring check for the two buttons |

[`upload-code.sh`](https://github.com/dmccreary/fft-benchmarking/blob/main/src/fast-fft-oled-demo/upload-code.sh)
also finds the Pico's port and checks that the board is a Pico 2. After uploading, it imports
the libraries on the board, which assembles the FFT. If the firmware is
too old you find out right there, not from a blank screen. Nothing on the board is deleted, and
a different `main.py` already there is renamed to `main-before-fft-demo.py` first.

A brand-new Pico 2 needs MicroPython (v1.24 or newer) first. Hold BOOTSEL while you plug it
in, then copy the RPI_PICO2 `.uf2` file from
[micropython.org](https://micropython.org/download/RPI_PICO2/) onto the RPI-RP2 drive that
appears.

To install by hand instead, run these four commands from the repository root:

```bash
mpremote mkdir :lib
```

```bash
mpremote cp src/fft-benchmark/device/fft_asm.py src/fft-benchmark/device/dwt_timer.py src/kits/fft-lab-kit/lib/ssd1306.py :lib/
```

```bash
mpremote cp src/fast-fft-oled-demo/main.py :main.py
```

```bash
mpremote reset
```

To try it once without installing it, use `mpremote run src/fast-fft-oled-demo/main.py`. To stop
it starting at power-up, use `mpremote rm :main.py`.

**Check the buttons:** before the first run, make sure MODE and SELECT are wired the way the
demo reads them.

```bash
mpremote run src/fast-fft-oled-demo/button-test.py
```

You can also run `button-test.py` from Thonny, since the upload script puts it on the board.
Each box fills while you hold its button and counts presses, and the screen says `PASS` once
both work. It also catches the usual breadboard mistakes: a 4-leg button turned 90° (it reads
pressed with nothing touching it), a wire one hole off (a press shows up on some other pin),
or a leg wired to 3V3 instead of GND.

![The button test screen: two boxes labeled MODE GP14 and SELECT GP15, each with a press count of zero, and the prompt "press each one".](img/button-test.png){ width="400" }

**Use it:**

1. Keep quiet for the first second, while "listening to the room" shows.
2. Whistle, hum, talk, or play a tone from a phone app, and watch the bars and the readout.
3. Press MODE to step through the waterfall, note and scope screens. Press SELECT to freeze
   the picture.
4. If the room gets louder or quieter, hold SELECT for a second to measure it again.

### Running a Live Demo

The sounds on this page make a ready-made tour of all four screens. Run
[`demo-sounds.py`](https://github.com/dmccreary/fft-benchmarking/blob/main/src/fast-fft-oled-demo/demo-sounds.py)
on a laptop next to the Pico. It plays one sound each time you press Enter, tells you when to
press MODE, and prints a line to say while each sound plays:

| Screen | Sounds |
|---|---|
| Bars | a 1 kHz tone, the keypad "5" tone, an A-major chord |
| Waterfall | a sweep up and down followed by the chord, then a spoken "Time to transform!" |
| Note | A4, a bend from 430 to 450 Hz, then C5, E5 and G4 |
| Scope | 1 kHz and 300 Hz sine waves, then the keypad tone again |

```bash
python3 src/fast-fft-oled-demo/demo-sounds.py
```

It uses only the Python standard library. Add `--auto` to play everything back to back, or
`--list` to see the steps first. Laptop speakers at about a quarter of full volume worked well
15 inches from the microphone.

## Try This

1. **Double the FFT.** Set `N = 1024` and `HOP = 512`. You get 12.5 Hz bins, but how many
   frames per second? Predict it before you run it.
2. **Put the slow FFT back.** Replace `fft_asm` with the pure-Python `fftlab` FFT from Lab 20.
   How far over the 20 ms budget does the demo fall, and what does the screen look like when
   it can't keep up?
3. **Add a fifth screen.** Some ideas: a keypad-tone decoder that prints the key it hears, a
   sound-level meter, or a waterfall with frequency labels. Add a name to `MODES` and a draw
   function, and the MODE button finds it. Then check the serial report: does it still fit
   in 20 ms?
4. **Go fixed-point.** The Cortex-M33's DSP instructions can process two 16-bit values at once.
   [Beyond the Assembler](../chapters/25-beyond-the-assembler/index.md) shows how to reach them
   from MicroPython. Could a Q15 FFT beat 0.85 ms?

!!! mascot-celebration "Now *that's* a superpower"
    ![Echo celebrating](../img/mascot/celebration.png){ class="mascot-admonition-img" }
    A 512-point FFT in under a millisecond, 50 times a second, on a chip that costs less
    than a sandwich. Not bad for a $5 chip! Everything that makes it fast is something you
    built, measured or read in this course.

??? note "How the screens on this page were made"
    Nothing here is a mock-up. A copy of the demo sent its 1,024-byte screen buffer over USB
    every second frame while a laptop played the test sounds, and a short script on the
    laptop redrew each buffer pixel for pixel. For the waterfall, note and scope screens, the
    test copy switched screens on a timer instead of waiting for the MODE button. Streaming those screens kept the USB port busy,
    so the captured FFT times read 880–886 µs, slightly above the 0.84–0.85 ms the demo shows
    when it runs on its own.

??? example "The complete demo source: `src/fast-fft-oled-demo/main.py`"
    ```python
    --8<-- "src/fast-fft-oled-demo/main.py"
    ```
