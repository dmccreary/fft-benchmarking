# Probe 06: Do the DSP instructions run when you hand-encode them?
#
# Follow-up to 05-asm-instruction-probe.py. That probe showed MicroPython's
# asm_thumb refuses every DSP-extension mnemonic: smuad, smlad, qadd16, ssat,
# pkhbt and the rest all fail with "unsupported Thumb instruction".
#
# It refuses the NAME, not the instruction. The Cortex-M33 in the RP2350
# implements the DSP extension, and data() lets us emit the raw 32-bit Thumb-2
# instruction ourselves -- the same trick Lab 33 uses for vfma. This probe
# hand-encodes three DSP instructions a fixed-point Q15 FFT would lean on, runs
# each on known inputs, and checks the answers:
#
#   smuad   two 16x16 multiplies, products added   (its siblings smuadx and
#                                                   smusd give the two halves
#                                                   of a complex multiply)
#   smlad   the same, plus a 32-bit accumulator    (multiply-accumulate)
#   qadd16  two 16-bit adds at once, saturating    (both lanes of a butterfly's
#                                                   add in one instruction)
#
# Each is a 32-bit Thumb-2 instruction: two halfwords, first halfword first.
# The encoders below build every halfword from its bit fields (encoding T1 in
# the ARMv8-M Architecture Reference Manual), and the probe checks they agree
# with the constants written into the data() calls. If an encoder and a
# constant ever disagree, trust neither until you find out why.
#
# A data() instruction names its registers in its bits, so it is wired to
# exactly the registers you encoded. These use r0, r1 and r2, which is where
# asm_thumb puts a function's first three arguments; the result lands in r0,
# which is what the function returns.
#
# Verified on a Pico 2 (MicroPython 1.24.1) on 2026-12-11: every check passes.

import micropython


# --- Encoders: bit fields -> halfwords --------------------------------------

def enc_smlad(rd, rn, rm, ra):
    # SMLAD T1:   1111 1011 0010 Rn  |  Ra Rd 000 M Rm
    # M = 0 multiplies low*low and high*high. (M = 1 is smladx, which swaps
    # the halves of Rm first.)
    return 0xFB20 | rn, (ra << 12) | (rd << 8) | rm


def enc_smuad(rd, rn, rm):
    # SMUAD is SMLAD with Ra = 1111, which means "no accumulator".
    return enc_smlad(rd, rn, rm, 0b1111)


def enc_qadd16(rd, rn, rm):
    # QADD16 T1:  1111 1010 1001 Rn  |  1111 Rd 0001 Rm
    return 0xFA90 | rn, 0xF010 | (rd << 8) | rm


# --- The instructions, hand-encoded -----------------------------------------
# data() needs literal constants, so the encoders' output is written out here
# and cross-checked below.

@micropython.asm_thumb
def smuad(r0, r1):
    data(2, 0xFB20, 0xF001)          # smuad r0, r0, r1


@micropython.asm_thumb
def smlad(r0, r1, r2):
    data(2, 0xFB20, 0x2001)          # smlad r0, r0, r1, r2


@micropython.asm_thumb
def qadd16(r0, r1):
    data(2, 0xFA90, 0xF011)          # qadd16 r0, r0, r1


# --- Helpers -----------------------------------------------------------------

def pk(hi, lo):
    """Pack two signed 16-bit values into one 32-bit word: hi in the top half."""
    return ((hi & 0xFFFF) << 16) | (lo & 0xFFFF)


def s16(v):
    """Read the low 16 bits of v as a signed value."""
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def halves(v):
    return (s16(v >> 16), s16(v))


def hexpair(pair):
    return "%04X %04X" % pair


results = []


def check(label, got, want):
    ok = got == want
    results.append(ok)
    print("  %s  %-34s got %-16s want %s"
          % ("ok  " if ok else "FAIL", label, got, want))


# --- 1. Do the encoders agree with the constants? ---------------------------

print("=== Encodings (bit fields vs. the constants in data()) ===")
check("smuad r0, r0, r1", hexpair(enc_smuad(0, 0, 1)), "FB20 F001")
check("smlad r0, r0, r1, r2", hexpair(enc_smlad(0, 0, 1, 2)), "FB20 2001")
check("qadd16 r0, r0, r1", hexpair(enc_qadd16(0, 0, 1)), "FA90 F011")

# --- 2. Does the silicon compute the right answers? -------------------------
# Inputs are (high, low) pairs. Each case is chosen so a plausible wrong
# instruction gives a different answer: smuadx would give 22 for the first
# smuad case, and a non-saturating sadd16 would wrap 32767+1 to -32768.

print()
print("=== Execution on this chip ===")
check("smuad (3,2).(5,4)", smuad(pk(3, 2), pk(5, 4)), 23)
check("smuad (-1,2).(5,4)", smuad(pk(-1, 2), pk(5, 4)), 3)
check("smlad (3,2).(5,4) + 100", smlad(pk(3, 2), pk(5, 4), 100), 123)
check("qadd16 (32767,1)+(1,1)",
      halves(qadd16(pk(32767, 1), pk(1, 1))), (32767, 2))
check("qadd16 (-32768,-5)+(-1,3)",
      halves(qadd16(pk(-32768, -5), pk(-1, 3))), (-32768, -2))

# --- 3. Verdict --------------------------------------------------------------

print()
print("=== Verdict ===")
if all(results):
    print("  FEASIBLE     Fixed-point Q15 with packed SIMD, on stock MicroPython")
    print()
    print("The assembler cannot spell these instructions, but the chip runs")
    print("them. A Q15 FFT does not need a C toolchain -- it needs hand-encoding.")
else:
    print("  UNVERIFIED   %d of %d checks failed"
          % (results.count(False), len(results)))
    print()
    print("Check the encoding first: one wrong bit is a different, valid")
    print("instruction, not an error.")
