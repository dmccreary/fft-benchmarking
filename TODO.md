# TODO

## Hardware and kit packaging

- **Add a Bill of Materials page.** The course is built around specific,
  inexpensive hardware, but there is no single page that tells a reader what
  to buy before Lab 1. Every one of the 35 labs declares its own parts in its
  `**Hardware:**` header field, so the information exists — it is just spread
  across 35 files and never totalled. A student, parent, or instructor
  currently has to open every lab to find out what the course costs and what
  arrives in the box.

    - **Why it matters:** this is the last thing standing between the course
      and someone being able to *assemble the hardware and follow it*. It is
      also a prerequisite for packaging the course as a physical kit, and for
      any instructor ordering parts for a class set.

    - **What the page should contain:**
        - One table of parts: name, quantity, approximate unit price,
          approximate total, and a "required vs optional" column — a
          meaningful share of the labs run on a bare Pico 2 with no
          peripherals, so the entry cost is far lower than the full kit and
          the page should say so.
        - Which labs need which parts, so a reader can buy in stages rather
          than all at once (Module 0 needs almost nothing; the microphone
          first appears in Lab 7).
        - A note on substitutions. Components go end-of-life, and a swapped
          microphone or display should not invalidate a chapter. Say what
          matters about each part (I2S output, SPI interface, 128×64) rather
          than only the part number.
        - A link from `docs/labs/index.md`, and a nav entry near the top of
          the Hands-On Labs section, since it is a before-Lab-1 page.

    - **Derived parts list**, from the labs' own `Hardware:` fields:

        | Part | First needed | Notes |
        |---|---|---|
        | Raspberry Pi Pico 2 (RP2350) | Lab 1 | The only universally required part |
        | USB cable | Lab 1 | Check the connector the board actually uses |
        | SSD1306 OLED, 128×64 | Lab 4 | SPI |
        | Breadboard and jumper wires | Lab 4 | |
        | Push buttons ×2 | Lab 5 | |
        | INMP441 microphone | Lab 7 | I2S |
        | A tone source | Lab 23 | A phone playing a tone works |

    - **Blocked on a small cleanup first.** The `Hardware:` fields are not
      written in a consistent vocabulary, so the list above cannot yet be
      generated or validated automatically. The same part appears as
      "Pico 2" and "Raspberry Pi Pico 2"; "OLED" and "SSD1306 OLED";
      "INMP441" and "INMP441 microphone"; "buttons" and "two push buttons".
      One lab says only "Pico 2 + kit", which tells the reader nothing.
      Normalising these to canonical names makes the BOM page derivable from
      the labs instead of a second thing to keep in sync by hand.

    - **(Done 2026-10-17: standardized to "$5 Pico 2" / "~$20 full kit" across README and site.)** ~~Resolve the price discrepancy while you are in there.~~ `README.md`
      describes a "$6 Raspberry Pi Pico 2" and `docs/labs/index.md` says
      "a $5 chip". Both are defensible depending on the variant and the
      seller, but a BOM page makes the number load-bearing — pick one, say
      which variant it refers to, and date the price.

    - **Status:** not started.

## Site configuration

- [ ] Finish the half-written `mkdocs.yml` comment `# Must run ...` above the `graph` plugin.
- [ ] Confirm the `social` plugin cards look right (240 cards generated at `assets/images/social/`; the home page overrides with `img/cover.png`).
- [ ] Confirm the experimental `graph` plugin behaves (writes `graph/graph.json`, 240 nodes / 696 edges) and decide whether to keep it.

## Broken links (from a 2026-10-17 crawl of the live site)

- [ ] Instructor's guide links to unpublished files:
    - [ ] `instructors-guide/plans/course-description.md`
    - [ ] `instructors-guide/plans/learning-graph/index.md`
    - [ ] `instructors-guide/plans/cornell-labs/pico-example.md` and `cornell-labs/pico-example.md`
    - [ ] `instructors-guide/arm-programming-guide/` (and the ARM Cortex-M33 user guide PDF linked from `plans/01-fft-test-plan.md`)
    - [ ] `src/fft-benchmark/outputs/verification-report.md` (from `plans/01-fft-test-plan.md`) and `variant-comparison.md` (from `appendices/benchmark-comparison/`)
- [ ] `src/` code links that 404 on the site:
    - [ ] `src/fft-benchmark/device/dwt_timer.py`
    - [ ] `src/fft-benchmark/device/fft_asm.py`
    - [ ] `src/fft-benchmark/variants/README.md`
    - [ ] Probe scripts `src/kits/fft-lab-kit/probes/02-get-info.py`, `04-asm-thumb-probe.py`, `05-asm-instruction-probe.py`
    - Suggested fix: link to the files on GitHub instead of relative paths outside `docs/`.
- [ ] `javascripts/mathjax.js` returns 404, so equations may not render. Check `extra_javascript` in `mkdocs.yml`.

## Missing images

- [ ] `sims/butterfly-shares-computation/butterfly-shares-computation.png`
- [ ] `sims/graph-viewer/graph-viewer.png`

## Content consistency

- [ ] Best FFT time: `docs/index.md` says **0.622 ms**, `docs/course-description.md` says **0.59 ms**. Pick the measured number and use it everywhere.
- [ ] Audience: `README.md` says a 10-week college course for juniors and seniors, while promotion targets high school seniors plus college signal-processing students. Align the README, course description and FAQ.
- [x] (Done 2026-10-17: changed to "over 30,000x" everywhere.) `docs/index.md` claims both "35,000x" overall and "165x faster" than pure Python. Double-check both against the table (21,000 / 0.622 = about 33,800x).

## Textbook corrections (found 2026-12-11)

- [x] (Done 2026-12-11: committed and deployed.) **The DSP-instruction correction.** The course
  said a Q15 FFT "would need a C toolchain" because MicroPython's assembler exposes no DSP
  instructions. That was wrong: the assembler refuses the mnemonics, but hand-encoded with
  `data()`, `smuad`, `smlad` and `qadd16` gave correct results on the Pico 2, saturation
  included (`src/kits/fft-lab-kit/probes/06-dsp-hand-encode-probe.py`, 8/8 on hardware).
  Chapter 25, Lab 35, the FAQ, glossary, course description, variants README and two
  instructor plans now say so.
- [ ] **Chapter 25's VFMA example is wrong in two ways.** `index.md:168`, `:172` and `:196` and
  quiz question 5 use `data(4, 0xEE621A00)`.
    - The word is made up. `VFMA.F32 s2, s0, s1` really encodes as `0xEEA0 0x1A20`;
      the bit-builder sim (`docs/sims/instruction-encoding-bit-builder/`) already uses that.
    - `data(4, word)` stores the word little-endian, which puts the *second* halfword first.
      A 32-bit Thumb-2 instruction has to go in first halfword first: `data(2, 0xEEA0, 0x1A20)`,
      as Lab 33 does. The sim's text also says `data(4, ...)`.
    - Check on hardware before publishing: compare `data(4, 0xEEA01A20)` with
      `data(2, 0xEEA0, 0x1A20)` on known inputs.
- [ ] **Lab 28 doesn't probe DSP instructions**, though the course used to cite it as proof that
  they're missing. Its probe only covers FPU instructions and `data()`. Either add a DSP group
  (a short version of probes 05 and 06) or leave it alone now that nothing cites it.
- [ ] **`src/fft-benchmark/device/fft_asm.py` header says "512-point"**, but the class handles
  any power of two (the wake-word labs run it at N=256). Reword the header.
- [ ] **Lab 24's analyzer rescales its bars every frame** (`biggest` is that frame's maximum),
  so a silent room fills the screen with noise and loud sounds don't look louder. The bars are
  also linear in frequency, so most voice and music lands in the leftmost few. Consider a fixed
  dB scale and log-spaced bands, as the real-time demo in `src/fast-fft-oled-demo/` does.
- [ ] **`mkdocs build` aborts on this machine**: the `mkdocs` conda env lacks the `graph` plugin
  (`mkdocs-network-graph-plugin`). Install it, or make the plugin optional. Until then, the
  2026-12-11 deploys used a copy of `mkdocs.yml` without the `graph` line, built from a clean
  checkout of the commit so uncommitted edits stayed off the live site.

## Promotion

- [ ] Add a `docs/kits/` kit page (parts, photo, wiring, what you will build) so promos have a dedicated link.
- [ ] Decide whether to commit the video recipe in `media/kits/fft-lab-kit/` (currently untracked; videos are on the `kit-videos` GitHub release, never in git).
- [ ] Optional: fix the "~21,000 ms" line wrap in the vertical promo video (widen `.val` in the portrait CSS and re-render).
- [ ] Optional: write the recipe's `README.md`, `PORTRAIT.md` and `LANDSCAPE.md` notes, like the other kit videos have.

