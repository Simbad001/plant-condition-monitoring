# Sources used to check signal_tools

Fetched 30 Dec 2026. Only free, official copies; no logins.

| source | URL | licence | what was checked |
|---|---|---|---|
| G. Heinzel, A. Rüdiger, R. Schilling, "Spectrum and spectral density estimation by the Discrete Fourier transform (DFT), including a comprehensive list of window functions and some new flat-top windows", Max-Planck-Institut für Gravitationsphysik, 15 Feb 2002 | https://pure.mpg.de/rest/items/item_152164_1/component/file_152163/content | no licence stated in the PDF, so the PDF is **not committed**; download it from the link (2.4 MB) | Table 2, Hanning row: NENBW 1.5 bins, 3 dB bandwidth 1.4382 bins, flatness (worst amplitude loss, half a bin off) -1.4236 dB = factor 0.84883. Our Hann spectrum of a sine at 100.5 Hz with 1 Hz bins reads 0.84883. Also Eq. (21) NENBW = N S2 / S1^2 and the S1/S2 amplitude and power scaling used in `amplitude_spectrum` |
| SciPy source, `scipy/signal/windows/_windows.py`, function `flattop` | https://github.com/scipy/scipy/blob/main/scipy/signal/windows/_windows.py | BSD-3-Clause (SciPy) | flat-top coefficients 0.21557895, 0.41663158, 0.277263158, 0.083578947, 0.006947368; SciPy cites D'Antona and Ferrero, "Digital Signal Processing for Measurement Systems", Springer 2006, p. 70 |
| RFC 8785, JSON Canonicalization Scheme (JCS), June 2020 | https://www.rfc-editor.org/rfc/rfc8785.txt | IETF Trust, BCP 78 (free to read and quote) | keys sorted by UTF-16 code units; numbers by ECMA-262 Number::toString; control characters as lower-case \u00hh except \b \t \n \f \r; NaN, infinity and lone surrogates are errors. `evidence.canonical` and PlantPulse `canonicalJson` follow this |
