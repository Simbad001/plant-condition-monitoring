# Sources used to check the numbers

| file | URL | fetched | licence | what was checked |
|---|---|---|---|---|
| `nist-handbook-8.4.1.3-weibull-mle.htm` | https://itl.nist.gov/div898/handbook/apr/section4/apr413.htm | 30 Dec 2026 | NIST/SEMATECH e-Handbook of Statistical Methods, a US government work (no copyright notice on the page) | Weibull maximum likelihood with suspensions: 10 failures (54, 187, 216, 240, 244, 335, 361, 373, 375, 386 h) and 10 units removed at 500 h. NIST gives shape 1.7208, characteristic life 606.5280 h and log-likelihood -75.135. `weibull_mle` gives 1.720797, 606.5276 and -75.1346, the same to the digits NIST prints. This is a shared reference case in `docs/shared-cases/reliability.json`. |

Not downloaded (from memory, cross-checked with scipy only):
- Lawless, *Statistical Models and Methods for Lifetime Data* (Wiley): Lieblein-Zelen 23 ball bearings, MLE beta 2.10 and eta 81.9. The book is not freely available. scipy `weibull_min.fit` gives the same values, 2.10206 and 81.8783.
