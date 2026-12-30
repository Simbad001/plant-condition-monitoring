# Signal tools

Started 30 Dec 2026.

## The story

- **Task:** take a vibration waveform from a machine, find out what is in it, compare it with the machine's own normal
  state, and keep a record of the decision that anyone can check later.
- **Problem:** a spectrum on its own is not evidence. Somebody later needs to know where every input came from
  (measured, catalogue, typed in, guessed), what the reading was compared with, which limits were used, and that the
  file was not changed afterwards.
- **Solution:** four small modules, the same in Python (here) and TypeScript (PlantPulse `src/monitoring/`), checked
  against each other by one shared case file, `docs/shared-cases/signal.json`.

| module | what it does |
|---|---|
| `spectrum.py` | waveform in (list + sample rate, or pasted text/CSV) -> amplitude spectrum, band RMS, envelope spectrum, fault-frequency marks |
| `baseline.py` | stores band levels as a baseline, compares a new reading with it (ratio, dB, which bands changed), trend CSV |
| `provenance.py` | tags each input measured / catalogue / user-entered / estimated, passes the weakest tag to results, one-line summary |
| `evidence.py` | one evidence file per case (JSON) with a sha256 anyone can recompute, plus a printable report (Markdown, and PDF through matplotlib) |

PlantPulse twins: `spectrum.ts` (reuses the FFT in `signals.ts`), `baseline.ts`, `provenance.ts`, `evidence.ts`,
`signal-cases.ts` (generated from the JSON) and their tests.

## Formulas (every symbol in words)

### Amplitude spectrum

- x = the waveform, n = number of samples, fs = sample rate in Hz.
- The mean is taken off first, then each sample is multiplied by a window w. The result is zero padded to nfft, the
  next power of two (the PlantPulse FFT only takes powers of two; Python pads the same way so both give the same bins).
- X[k] = the FFT value of bin k; the bin frequency is f = k fs / nfft; df = fs / nfft is the bin spacing.
- S1 = sum of the window values, S2 = sum of their squares.
- **amplitude** of bin k = 2 |X[k]| / S1 (the bins at 0 Hz and at fs/2 are not doubled). A sine of amplitude A that
  sits exactly on a bin reads A.
- **mean square** of bin k = 2 |X[k]|^2 / (nfft S2). Summing it over a band gives the band RMS squared (Parseval's
  theorem, with the window's power taken out).
- Windows (periodic form, i = 0 .. n-1, x = 2 pi i / n):
  - Hann: w = 0.5 - 0.5 cos x. Good for finding lines. A sine half a bin off reads 15 % low (1.4236 dB, Heinzel et al. 2002 Table 2; Harris 1978 rounds it to 1.42 dB).
  - Flat-top: w = a0 - a1 cos x + a2 cos 2x - a3 cos 3x + a4 cos 4x with a = 0.21557895, 0.41663158, 0.277263158,
    0.083578947, 0.006947368. Reads a sine at any frequency within about 0.11 % (worst case, half a bin off), but its lines are wide.
  - rect: w = 1 (only for checks).

### Band RMS, acceleration to velocity

- band RMS = square root of the sum of the bin mean squares with lo <= f <= hi.
- To get velocity from acceleration, each bin's mean square is divided by (2 pi f)^2 before summing (velocity
  amplitude = acceleration amplitude / (2 pi f) for a sine). m/s^2 in gives m/s out; scale = 1000 gives mm/s.
  The 0 Hz bin is skipped.
- With Hann, one line spreads over three bins (k-1, k, k+1). They are divided by slightly different (2 pi f)^2, so the
  velocity of a single tone comes out about 5e-5 too high at 100 Hz with 1 Hz bins. That is far below any limit.

### Envelope spectrum

Bearing faults make short impacts that ring a structural resonance (often 1 to 10 kHz). The impacts repeat at the
fault frequency (for example BPFO, the ball pass frequency of the outer race). The raw spectrum shows the resonance;
the envelope spectrum shows how often it is hit.

1. X = FFT of (x - mean), zero padded to nfft.
2. Keep only the bins with lo <= f <= hi (the band around the resonance). Double the positive-frequency bins and set
   every negative-frequency bin to zero. This band-passes and applies the Hilbert transform in one step.
3. The inverse FFT is the analytic signal of the band; its magnitude is the envelope (first n samples kept).
4. The envelope's amplitude spectrum (Hann) is the envelope spectrum. A carrier A (1 + m cos(2 pi fm t)) reads A m at fm.

### Fault-frequency marks

For each target {name, hz} (for example BPFO x1, x2, x3 from `harmonics()`):

- search half-width = the larger of tol_pct % of hz (default 2 %) and one bin;
- the highest bin inside hz +/- search half-width is the found line (found_hz, amplitude, offset_pct);
- noise floor = median amplitude of the bins inside hz +/- floor half-width but outside the search window, where the
  floor half-width is the larger of floor_pct % (default 10 %) and the search half-width plus 10 bins;
- ratio = amplitude / noise floor; matched = ratio >= min_ratio (default 3, about 9.5 dB).
  The median is used because one other strong line nearby should not raise the floor.

The fault frequencies themselves come from the bearing geometry (PlantPulse `bearingFrequencies()`):
BPFO = (N / 2) fr (1 - (d / D) cos a), with N = number of balls, fr = shaft speed in Hz, d = ball diameter,
D = pitch diameter, a = contact angle. For the 6206-size example at 2950 rpm, N = 8, d = 19.05 mm, D = 80 mm:
fr = 49.1667 Hz, BPFO = 4 x 49.1667 x (1 - 0.238125) = 149.835 Hz.

### Pasted text / CSV

`parse_column(text, column=None)`: delimiter `;` if any line has one (a comma is then a decimal comma, as German Excel
writes it), else tab, else comma, else spaces. Empty lines and `#` lines are ignored; other lines with no number in the
column are skipped and counted. With no column given: if the first column rises in equal steps (within 1 %) and there
is a second column, the first is taken as time in seconds, fs = 1 / median step, and the values come from the second.

### Baseline and comparison

- A summary holds: overall RMS of (x - mean); peak = largest |x - mean|; crest = peak / RMS (1.414 for a sine);
  kurtosis = mean((x - mean)^4) / RMS^4 (1.5 for a sine, 3 for random noise, higher with impacts); and the RMS of each
  named band.
- ratio = reading / baseline; dB = 20 log10(ratio). +6 dB means the band has doubled, -6 dB halved.
- A band counts as changed when |dB| >= 6 (the default; it is a common rule of thumb, not a standard value). Bands are
  matched by name; a band missing on either side is an error.
- ratio and dB are stored to 10 significant digits. Python's and JavaScript's log10 can differ in the last bit, and the
  evidence hash must not depend on which language built the file. A 1e-9 dB slack keeps a band that sits exactly on
  the line counted as changed in both languages.
- Trend CSV: taken_at, label, overall_rms, crest, kurtosis, then one column per band. Numbers are written to 6
  significant digits the way JavaScript writes them, so both tools give the same text. A label starting with = + - @
  gets a leading ' so a spreadsheet does not run it as a formula.

### Input provenance

Tags, strongest first: **measured** (sensor or gauge on the machine), **catalogue** (maker's data sheet),
**user-entered** (typed in from a nameplate, a drawing or memory), **estimated** (worked out by a model or rule of
thumb). `derive(name, fn, inputs)` gives the result the weakest input tag and the oldest input date, and lists every
input, so `summary_line()` can say e.g. "BPFO counts as estimated (weakest input: ball count, estimated; inputs:
1 measured, 2 catalogue, 1 estimated)".

### Evidence file

Fields: format "condition-evidence", version 1, case_id, machine, point, created_at, decision (status, diagnosis,
decided_by, note), readings (summaries), baseline, comparison (worked out from the baseline and the last reading),
marks, thresholds, provenance, edge_messages (machine, point, seq, time; the same machine/point/seq as the edge box
condition message in `edge_monitoring/edge.py` and PlantPulse `ingest.ts`), photos (name and sha256 of the file).

sha256 is taken over the **canonical JSON** of the file without its sha256 field:

- object keys sorted by UTF-16 code units, no spaces or line breaks;
- numbers written as JavaScript writes them (1.0 -> 1, 1e-7 -> 1e-7, 1e21 -> 1e+21); NaN and infinity refused;
- strings escaped as JSON.stringify does; text as UTF-8.

This is RFC 8785 (JSON Canonicalization Scheme) for the values used here. Python whole numbers above 2^53 are refused
because JavaScript cannot hold them exactly. TypeScript uses Web Crypto `crypto.subtle.digest` (async) and falls back to
a plain SHA-256 where Web Crypto is missing; both are checked against the FIPS 180-2 examples.

Printable report: Markdown always; PDF through matplotlib (installed here; reportlab is not installed, so it is not
used). PlantPulse gives an HTML page for `window.print()` with every value escaped. The report explains each number in
plain words (what ratio, dB, crest, kurtosis and the noise-floor ratio mean).

## How it was checked

| check | how | result |
|---|---|---|
| sine amplitude | 2.5 at 100 Hz, Hann, on a bin | 2.5 (exact to 1e-9); task asked for 1 % |
| sine between bins | 1.7 at 123.4, 200.5, 777.77 Hz, flat-top; sweep over a whole bin | within 0.01 % at those three; worst 0.11 % half a bin off |
| Hann half-bin loss | sine at 100.5 Hz | 0.84883; Heinzel et al. (2002) Table 2 gives -1.4236 dB = 0.84883 (Harris 1978: 1.42 dB) |
| amplitude scaling | against numpy.fft.rfft with scipy's hann / flattop windows | equal to 1e-9 |
| band RMS | against scipy.signal.periodogram (density x df), 3 bands | equal to 1e-9 |
| Parseval | rect window, full band vs time-domain RMS | equal to 1e-12 |
| velocity | 2.5 m/s^2 at 100 Hz -> 2.5 / (2 pi 100) / sqrt 2 = 2.8135 mm/s by hand | 2.8136 (see the note above) |
| envelope | against scipy.signal.hilbert on the same FFT band-pass | equal to 1e-9 |
| AM depth | carrier 2048 Hz, depth 0.5 at 64 Hz | envelope reads 0.5000 |
| BPFO in the envelope | impacts at BPFO = 149.835 Hz ringing 3 kHz, amplitude-modulated at shaft speed, plus noise | BPFO x1, x2, x3 matched (ratio 44, 42, 24), BPFI not (2.8); the envelope ratio is 6.8 times the raw-spectrum ratio |
| summary | sine: RMS A / sqrt 2, crest sqrt 2, kurtosis 1.5 (hand) | equal to 1e-6 |
| dB | 20 log10 4.2 = 12.4650, 20 log10 0.475 = -6.4661 (hand) | equal to 1e-4 |
| JavaScript numbers | ECMA-262 Number::toString examples (1e21, 1e-7, 5e-324, ...) | same text as node |
| sha256 | FIPS 180-2 "abc" and empty string | equal |
| Python vs TypeScript | `docs/shared-cases/signal.json`: 5 signals, baseline, provenance, 3 hash cases, one full evidence file | numbers to 1e-6 relative, texts and hashes exact; the TypeScript spectrum is checked against numpy slices stored in the JSON |

Run: `python -I test_spectrum.py`, `test_baseline.py`, `test_provenance.py`, `test_evidence.py`,
`test_shared_cases.py`. `python -I make_shared_cases.py --ts <PlantPulse>/src/monitoring/signal-cases.ts` rebuilds the
JSON and its TypeScript copy.

## Limits

- Radix-2 FFT with zero padding: a 1000-sample record is analysed as 1024, which changes the bin spacing to fs / 1024.
  The amplitude scaling still holds; the line just spreads a little.
- Hann reads up to 15 % low between bins. Use flat-top when the amplitude matters more than separating close lines.
- The envelope band must be chosen around a resonance; the tools do not search for it (no kurtogram).
- The noise floor is a median over nearby bins; with very few bins (short records, low frequencies) it is rough.
- The 6 dB change line and the ratio 3 match line are rules of thumb. Set them per machine and record them in the
  evidence file's thresholds.
- Synthetic signals only so far. A run on real data (for example the NASA IMS bearing set) is a later step.

## Sources

- G. Heinzel, A. Rüdiger, R. Schilling, "Spectrum and spectral density estimation by the DFT, including a
  comprehensive list of window functions and some new flat-top windows", MPI für Gravitationsphysik, 2002, Table 2 and
  Eq. (21). Details of every fetched source and what it checked: `sources/sources.md`.
- F. J. Harris, "On the use of windows for harmonic analysis with the discrete Fourier transform", Proc. IEEE 66(1),
  1978, Table 1 (Hann scalloping loss 1.42 dB, noise bandwidth 1.5 bins).
- Flat-top coefficients: SciPy `scipy.signal.windows.flattop` documentation (same as Matlab `flattopwin`).
- R. B. Randall, J. Antoni, "Rolling element bearing diagnostics - A tutorial", Mechanical Systems and Signal
  Processing 25, 2011 (envelope analysis, BPFO formula).
- RFC 8785, JSON Canonicalization Scheme (JCS), 2020; ECMA-262, Number::toString.
- FIPS 180-2 / 180-4, Secure Hash Standard (SHA-256 and its test values).
