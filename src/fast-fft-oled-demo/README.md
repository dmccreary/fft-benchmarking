# Fast FFT OLED Demo

A real-time spectrum analyzer for the Raspberry Pi Pico 2. Live sound from the INMP441
microphone appears on the 128×64 OLED 50 times a second, on one of four screens:

| Screen | What it shows |
|---|---|
| **BARS** (at power-up) | 32 log-spaced bars from 100 Hz to 6.4 kHz, with falling peak markers |
| **WATERFALL** | a scrolling spectrogram: 54 pitch rows, the last 2.5 s, newest at the right |
| **NOTE** | the loudest pitch as a note name (A4, C#5, ...) with a ±50-cent tuning needle |
| **SCOPE** | the newest 10 ms of the raw waveform, triggered and auto-zoomed |

The top line shows the loudest frequency in Hz and the FFT's own measured run time.

```
mic (I2S) -> Hann window -> 512-point FFT -> power -> band peaks -> one of 4 screens
             asm_thumb      asm_thumb        asm_thumb  asm_thumb     Python draws
```

Every per-sample step runs as ARM assembly on the Cortex-M33's FPU. The FFT is
`fft_asm.py` from `src/fft-benchmark/device/`, and the window, power and band-peak loops
are in `main.py`. Python only handles a few dozen band levels and the drawing.

The textbook page, with screen captures of every mode, is
`docs/fast-fft-oled-demo/index.md`.

## Measured on a Pico 2 (2026-12-11)

| | Frame rate | Work per frame | FFT |
|---|---|---|---|
| Lab 24 as written (pure-Python FFT, N=256) | 12.1 fps | 82.9 ms | 61.2 ms |
| Lab 24 with `fft_asm` swapped in (N=256) | 45 fps | 22.2 ms | 0.50 ms |
| **This demo (N=512, 256-sample hop)** | **50 fps** | **7.5–8.9 ms of a 20 ms budget** | **0.85 ms** |

At 50 fps the demo keeps up with the audio, with more than half of each frame to spare.
Tones played from a laptop speaker read 999–1000 Hz for a 1 kHz tone and 2500 Hz for a
2.5 kHz tone.

Work per frame by screen (v2.0.1), quiet room to loud test sounds: BARS 7–9 ms,
WATERFALL 11–13 ms, NOTE 7–10 ms, SCOPE 12–16 ms. Every screen holds 50 fps.

## Hardware

Same wiring as the FFT lab kit. No speaker needed.

| Part | Pins |
|---|---|
| SSD1306/SSD1309 128×64 OLED, SPI0 | SCK GP2, MOSI GP3, RES GP4, DC GP5, CS GP6 |
| INMP441 microphone, I2S0 | SCK GP10, WS GP11, SD GP12 |
| MODE push button | GP14 to GND (internal pull-up) |
| SELECT push button | GP15 to GND (internal pull-up) |

Without the buttons the demo still runs; it just stays on the BARS screen.

## Install

The demo needs three libraries in the Pico's `:lib/`, and it runs at power-up as
`main.py`. With the Pico 2 plugged in (and Thonny closed), run:

```sh
src/fast-fft-oled-demo/upload-code.sh
```

It uploads the demo **and the supporting libraries it imports**, which live in other
folders of this repository. A fresh Pico 2 needs nothing else but MicroPython:

| From the repository | To the Pico | What it is |
|---|---|---|
| `src/fast-fft-oled-demo/main.py` | `/main.py` | the demo itself |
| `src/fft-benchmark/device/fft_asm.py` | `/lib/fft_asm.py` | the assembly FFT |
| `src/fft-benchmark/device/dwt_timer.py` | `/lib/dwt_timer.py` | the cycle timer, which `fft_asm` imports |
| `src/kits/fft-lab-kit/lib/ssd1306.py` | `/lib/ssd1306.py` | the OLED driver |
| `src/fast-fft-oled-demo/button-test.py` | `/button-test.py` | a wiring check for the two buttons |

The script finds the Pico's port (or use `PORT=/dev/cu.usbmodem... ./upload-code.sh`),
checks that the board is an RP2350, uploads those five files, assembles the FFT on the board
to confirm the firmware works, and starts the demo. It deletes nothing. A different
`main.py` already on the board is renamed to `main-before-fft-demo.py` first.

A brand-new Pico 2 needs MicroPython (v1.24 or newer) before the script can talk to it:
hold BOOTSEL while plugging it in, then copy the RPI_PICO2 `.uf2` from
https://micropython.org/download/RPI_PICO2/ onto the RPI-RP2 drive.

To install by hand instead, from the repository root:

```sh
mpremote mkdir :lib
mpremote cp src/fft-benchmark/device/fft_asm.py src/fft-benchmark/device/dwt_timer.py src/kits/fft-lab-kit/lib/ssd1306.py :lib/
mpremote cp src/fast-fft-oled-demo/main.py :main.py
mpremote reset
```

To try it without installing, run `mpremote run src/fast-fft-oled-demo/main.py`. To stop
it starting at power-up, run `mpremote rm :main.py`.

## Checking the buttons

`button-test.py` checks that MODE and SELECT are wired the way the demo reads them: each
button between its GPIO pin and GND, with the Pico's internal pull-up.

```sh
mpremote run src/fast-fft-oled-demo/button-test.py
```

(or run `button-test.py` from Thonny: `upload-code.sh` puts it on the board.) Each button's
box on the OLED fills while you hold it and counts presses, and the serial console logs every
press and release. When both buttons have been pressed and released it says `PASS`. It also
catches the usual wiring mistakes:

- **A button that reads pressed with nothing touching it.** A 4-leg button turned 90° on the
  breadboard connects the pin straight to GND. Use two legs on opposite corners.
- **A press on the wrong pin.** It watches the other free GPIO pins too, so a wire one hole
  off shows up as "press on GP13?!".
- **A button that never responds.** After 20 seconds it prints a checklist: the GPIO's
  physical pin number, and the other leg to GND, not 3V3.

Ctrl-C stops it. Press reset afterwards to start the demo again.

## Running the demo

1. **Keep quiet for the first second.** The screen says "listening to the room" while the
   demo measures the room's noise. Every bar's floor is set from that measurement, so a
   quiet room then draws an almost empty screen. Bars that are unusually noisy, such as a
   fan or furnace band, get their own higher floor.
2. **Whistle, hum or play a tone.** The tallest bar's frequency appears top left, refined
   to a few Hz between the 25 Hz bins. It shows `--Hz` when nothing stands at least 15 dB
   above its floor.
3. **Press MODE** to step BARS → WATERFALL → NOTE → SCOPE → BARS. The new screen's name
   shows on the top line for a second.
4. **Press SELECT** to freeze the picture (`HOLD` appears top right). Press it again to
   resume. The FFT keeps running underneath.
5. **To re-measure the room** after it gets louder or quieter, hold SELECT for a second
   (or press reset). Someone talking during the measurement raises the floors and makes
   the display look deaf in those bands.

For a live audience, `demo-sounds.py` plays a guided tour from a laptop: one test sound per
Enter key, with a cue for when to press MODE and a line to say during each sound. It needs
only the Python standard library:

```sh
python3 src/fast-fft-oled-demo/demo-sounds.py          # or --auto, or --list
```

A serial terminal shows a timing line every 2 seconds:

```
BARS       50.0 fps | wait 12.5 ms  dsp  2.2 ms  draw  4.8 ms | work  7.0 of 20 ms | FFT 846us | --Hz
```

`wait` is time spent blocked waiting for fresh audio, which is good: it means the demo is
ahead of the microphone. If `work` ever goes over 20 ms, the demo has fallen behind real
time.

## Tuning

These constants are at the top of `main.py`:

| Constant | Default | Effect |
|---|---|---|
| `RANGE_DB` | 50 | dB from an empty bar to a full one. Lower it to make quiet sounds taller. |
| `FLOOR_MARGIN_DB` | 6 | How far above the room's noise the bars start. Raise it if silence flickers. |
| `PEAK_SHOW_DB` | 15 | How far above its floor a bar must be before its frequency is named. |
| `F_LO` | 100 | Lowest frequency drawn. Bars are log-spaced from here up to 6.4 kHz. |
| `PEAK_HOLD` | 15 | Frames a peak marker waits before it falls. |
| `WF_LEVELS` | (18, 10, 5) | dB above the floor for solid, checkerboard and one-in-four waterfall pixels. |
| `SCOPE_MIN` | 4000 | Smallest peak the scope zooms to, in 24-bit sample units. Room noise is about 2000. |
| `START_MODE` | `BARS_MODE` | The screen shown at power-up. |
| `HOLD_FRAMES` | 50 | Frames (1 s) SELECT must be held to re-measure the room. |
