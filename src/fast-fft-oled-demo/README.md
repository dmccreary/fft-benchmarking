# Fast FFT OLED Demo

A real-time spectrum analyzer for the Raspberry Pi Pico 2. Live sound from the INMP441
microphone becomes 32 log-spaced bars on the 128×64 OLED, 50 times a second. The top line
shows the loudest frequency in Hz and the FFT's own measured run time.

```
mic (I2S) -> Hann window -> 512-point FFT -> power -> 32 log-spaced bars
             asm_thumb      asm_thumb        asm_thumb   Python draws
```

Every per-sample step runs as ARM assembly on the Cortex-M33's FPU. The FFT is
`fft_asm.py` from `src/fft-benchmark/device/`, and the window, power and band-peak loops
are in `main.py`. Python only draws 32 bars and two lines of text.

## Measured on a Pico 2 (2026-12-11)

| | Frame rate | Work per frame | FFT |
|---|---|---|---|
| Lab 24 as written (pure-Python FFT, N=256) | 12.1 fps | 82.9 ms | 61.2 ms |
| Lab 24 with `fft_asm` swapped in (N=256) | 45 fps | 22.2 ms | 0.50 ms |
| **This demo (N=512, 256-sample hop)** | **50 fps** | **7.5–8.9 ms of a 20 ms budget** | **0.85 ms** |

At 50 fps the demo keeps up with the audio, with more than half of each frame to spare.
Tones played from a laptop speaker read 999–1000 Hz for a 1 kHz tone and 2500 Hz for a
2.5 kHz tone.

## Hardware

Same wiring as the FFT lab kit. No speaker or buttons needed.

| Part | Pins |
|---|---|
| SSD1306/SSD1309 128×64 OLED, SPI0 | SCK GP2, MOSI GP3, RES GP4, DC GP5, CS GP6 |
| INMP441 microphone, I2S0 | SCK GP10, WS GP11, SD GP12 |

## Install

The demo needs three libraries in the Pico's `:lib/`, and it runs at power-up as
`main.py`. From the repository root:

```sh
mpremote mkdir :lib
mpremote cp src/fft-benchmark/device/fft_asm.py src/fft-benchmark/device/dwt_timer.py src/kits/fft-lab-kit/lib/ssd1306.py :lib/
mpremote cp src/fast-fft-oled-demo/main.py :main.py
mpremote reset
```

To try it without installing, run `mpremote run src/fast-fft-oled-demo/main.py`. To stop
it starting at power-up, run `mpremote rm :main.py`.

## Running the demo

1. **Keep quiet for the first second.** The screen says "listening to the room" while the
   demo measures the room's noise. Every bar's floor is set from that measurement, so a
   quiet room then draws an almost empty screen. Bars that are unusually noisy, such as a
   fan or furnace band, get their own higher floor.
2. **Whistle, hum or play a tone.** The tallest bar's frequency appears top left, refined
   to a few Hz between the 25 Hz bins. It shows `--Hz` when nothing stands at least 15 dB
   above its floor.
3. **To re-measure the room** after it gets louder or quieter, press reset or unplug and
   replug. Someone talking during the first second raises the floors and makes the display
   look deaf in those bars.

A serial terminal shows a timing line every 2 seconds:

```
 50.0 fps | wait 11.7 ms  dsp  3.6 ms  draw  4.3 ms | work  7.9 of 20 ms | FFT 842us | --Hz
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
