#!/usr/bin/env bash
# Install the Fast FFT OLED demo on a connected Raspberry Pi Pico 2 using
# mpremote. Run it from this directory or from anywhere: the script resolves
# its own location.
#
# What gets uploaded:
#   src/fft-benchmark/device/fft_asm.py    the assembly FFT     -> :lib/fft_asm.py
#   src/fft-benchmark/device/dwt_timer.py  imported by fft_asm  -> :lib/dwt_timer.py
#   src/kits/fft-lab-kit/lib/ssd1306.py    the OLED driver      -> :lib/ssd1306.py
#   src/fast-fft-oled-demo/main.py         the demo             -> :main.py
#   src/fast-fft-oled-demo/button-test.py  checks the buttons   -> :button-test.py
#
# As main.py, the demo starts every time the Pico powers up. Nothing else on
# the board is deleted. If the board already has a different main.py, it is
# renamed to main-before-fft-demo.py first, so it isn't lost.
#
# The board needs MicroPython for the Pico 2 (RP2350), v1.24 or newer. A brand
# new Pico 2 has none: hold BOOTSEL while plugging it in, then copy the
# RPI_PICO2 .uf2 file from https://micropython.org/download/RPI_PICO2/ onto the
# RPI-RP2 drive that appears. Then run this script.
#
# IMPORTANT: Quit (or "Stop/Disconnect" from) Thonny before running this.
# Only one program can use the Pico's serial port at a time. If Thonny is
# connected, mpremote fails with:
#   "failed to access /dev/cu.usbmodem... (it may be in use by another program)"
#
# Usage:
#   ./upload-code.sh
#   PORT=/dev/cu.usbmodem14301 ./upload-code.sh     # pick the port yourself

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

FILES=(
    "$REPO_ROOT/src/fft-benchmark/device/fft_asm.py:lib/fft_asm.py"
    "$REPO_ROOT/src/fft-benchmark/device/dwt_timer.py:lib/dwt_timer.py"
    "$REPO_ROOT/src/kits/fft-lab-kit/lib/ssd1306.py:lib/ssd1306.py"
    "$SCRIPT_DIR/main.py:main.py"
    "$SCRIPT_DIR/button-test.py:button-test.py"
)

if ! command -v mpremote >/dev/null 2>&1; then
    echo "Error: mpremote is not installed. Install with: pip install mpremote" >&2
    exit 1
fi

for pair in "${FILES[@]}"; do
    src="${pair%%:*}"
    if [[ ! -f "$src" ]]; then
        echo "Error: missing $src (is this a complete checkout of the repository?)" >&2
        exit 1
    fi
done

echo "NOTE: Quit or disconnect Thonny first. Only one program can use the"
echo "      Pico's serial port at a time."
echo

echo "Checking for a connected Pico..."
# Pass the exact serial port to mpremote rather than using "connect auto",
# which only matches a fixed list of vendor/product IDs.
if [[ -n "${PORT:-}" ]]; then
    echo "Using device from PORT environment variable: $PORT"
else
    # macOS uses /dev/cu.usbmodem*; Linux uses /dev/ttyACM* or /dev/ttyUSB*.
    shopt -s nullglob
    serial_devs=(
        /dev/cu.usbmodem*
        /dev/tty.usbmodem*
        /dev/ttyACM*
        /dev/ttyUSB*
    )
    shopt -u nullglob
    # macOS lists each board twice, as cu.* and tty.*: keep only the cu.* one.
    if [[ -e "${serial_devs[0]:-}" && "${serial_devs[0]}" == /dev/cu.* ]]; then
        devs=()
        for d in "${serial_devs[@]}"; do
            [[ "$d" == /dev/tty.usbmodem* ]] || devs+=("$d")
        done
        serial_devs=("${devs[@]}")
    fi
    if (( ${#serial_devs[@]} == 0 )); then
        echo "Error: No Pico detected (no usbmodem/ttyACM/ttyUSB device)." >&2
        echo "Plug it in and try again. A brand new Pico 2 needs MicroPython first:" >&2
        echo "see the comments at the top of this script." >&2
        exit 1
    fi
    PORT="${serial_devs[0]}"
    if (( ${#serial_devs[@]} > 1 )); then
        echo "Multiple serial devices found; using the first:"
        printf '  %s\n' "${serial_devs[@]}"
        echo "Override with: PORT=/dev/your-device ./upload-code.sh"
    fi
    echo "Using device: $PORT"
fi

fail() {
    echo >&2
    echo "Error: $1" >&2
    echo "If the port is 'in use by another program', QUIT or DISCONNECT" >&2
    echo "Thonny (or any other serial monitor) and run this script again." >&2
    exit 1
}

# Connecting interrupts whatever is running (an older copy of the demo, say).
# Check the board while we're at it: the demo's assembly needs the RP2350's FPU.
machine="$(mpremote connect "$PORT" exec "import os; print(os.uname().machine)" 2>/dev/null)" \
    || fail "could not talk to MicroPython on $PORT."
echo "Board: $machine"
if [[ "$machine" != *RP2350* ]]; then
    echo "WARNING: this doesn't look like a Pico 2 (RP2350). The demo's assembly"
    echo "         uses the Cortex-M33 FPU, so it won't run on an original Pico."
fi

# Keep any main.py that isn't already this demo.
mpremote connect "$PORT" exec "
import os
if 'main.py' in os.listdir():
    if 'fast-fft-oled-demo' not in open('main.py').read():
        os.rename('main.py', 'main-before-fft-demo.py')
        print('Renamed the existing main.py to main-before-fft-demo.py')
" || fail "could not check the existing main.py."

mpremote connect "$PORT" mkdir :lib >/dev/null 2>&1 || true

echo "Uploading the demo..."
for pair in "${FILES[@]}"; do
    src="${pair%%:*}"
    dest="${pair#*:}"
    echo "  -> $dest"
    mpremote connect "$PORT" cp "$src" ":$dest" >/dev/null || fail "could not write $dest to the Pico."
done

# Import the libraries on the board: this assembles the asm_thumb FFT, so it
# catches an old or wrong firmware before the demo is left to fail silently.
echo "Checking the libraries on the board..."
mpremote connect "$PORT" exec "
import fft_asm, ssd1306
src = open('main.py').read()
i = src.index('VERSION = ')
print('Libraries OK. Demo version', src[i + 10:src.index(chr(10), i)].split('#')[0].strip().strip(chr(34)))
" || fail "the libraries did not load. Is this MicroPython v1.24 or newer for the RP2350?"

echo "Starting the demo..."
mpremote connect "$PORT" reset

echo
echo "Done. Keep quiet for the first second while the screen says"
echo "\"listening to the room\". MODE (GP14) changes screens; SELECT (GP15)"
echo "freezes the picture, and holding it re-measures the room."
echo "To check the buttons' wiring, run button-test.py from Thonny, or:"
echo "  mpremote connect $PORT run $SCRIPT_DIR/button-test.py"
echo "To watch the timing report: mpremote connect $PORT repl   (Ctrl-] to exit,"
echo "Ctrl-C stops the demo; press reset or unplug and replug to start it again.)"
