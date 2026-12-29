# Results of experiments/REGISTRATION-2026-12-30.md (registered in commit c515e92, before any number)

Command: `python research/calibrated.py --out results/anatomy/2026-12-30-calibrated.json` (deterministic, under two minutes on 2 CPUs, no LLM; writes the full
JSON with every interval). All 135 committed TPE@40 picks reproduce their TEST scores. Views: v3 without tune twins, v2 and v4 all test releases.

Two notes on the implementation. (1) A first partial run fixed the number of risk images per category at 9 in Q2; the registration draws 30 images per category, so
the number varies. The script was corrected to the registered model after part of the v3 output had been seen; the correction is not a tuning choice, but it is
recorded here. (2) The output was later rounded to four decimals and trimmed to the registered comparisons; no number changed.

## Q1. History-calibrated gate (catch / pass = catch x pass on TEST; history = 30 or 31 safe benign retrains, 5 tuning draws)

| Benchmark, split | Default | Two-parameter | TPE@40 | CAL-95 | CAL-FW |
|---|---|---|---|---|---|
| v2, 0 | .948/.539=.511 | .850/.887=.754 | .804/.903=.724 | .920/.659=.606 | .860/.796=.685 |
| v2, 1 | .933/.498=.464 | .821/.851=.699 | .784/.867=.676 | .881/.652=.574 | .862/.749=.646 |
| v2, 2 | .930/.508=.473 | .833/.872=.726 | .814/.837=.677 | .885/.703=.622 | .878/.740=.649 |
| v3, 0 | .868/.531=.461 | .668/.868=.580 | .783/.674=.518 | .796/.661=.526 | .785/.689=.541 |
| v3, 1 | .824/.534=.440 | .589/.872=.514 | .684/.736=.495 | .733/.618=.453 | .680/.700=.476 |
| v3, 2 | .873/.522=.455 | .678/.863=.585 | .737/.709=.515 | .841/.532=.447 | .762/.680=.518 |
| v4, 0 | .946/.277=.262 | .740/.822=.608 | .747/.817=.605 | .830/.603=.501 | .745/.760=.566 |
| v4, 1 | .952/.293=.279 | .741/.822=.609 | .781/.803=.622 | .852/.618=.527 | .716/.833=.596 |
| v4, 2 | .959/.293=.281 | .769/.819=.629 | .813/.795=.644 | .872/.612=.533 | .786/.782=.615 |

v3 with all test releases (Table of the paper): CAL-95 .527 / .467 / .446; CAL-FW .542 / .490 / .517.

Differences in catch x pass with 95% release-bootstrap intervals, and the registered verdict:

| Comparison | v3 | v4 |
|---|---|---|
| CAL-95 - default | +.066 [.037, .094], +.013 [-.016, .042], -.008 [-.019, .003]: level | +.239 [.203, .273], +.248 [.213, .280], +.253 [.217, .285]: beats |
| CAL-95 - two-parameter | -.054 [-.113, .006], -.061 [-.120, .001], -.138 [-.203, -.074]: level | -.107, -.082, -.096, all below zero: loses |
| CAL-95 - TPE@40 | +.008 [-.023, .042], -.042 [-.078, .002], -.068 [-.114, -.013]: level | -.104, -.095, -.111, all below zero: loses |
| CAL-FW - default | +.080 [.050, .110], +.036 [.002, .072], +.063 [.033, .093]: beats | +.304 [.239, .369], +.317 [.234, .397], +.334 [.266, .399]: beats |
| CAL-FW - two-parameter | -.039 [-.093, .017], -.038 [-.086, .013], -.067 [-.108, -.026]: level | -.042 [-.067, -.018], -.013 [-.043, .014], -.014 [-.037, .008]: level |
| CAL-FW - TPE@40 | +.023 [.000, .048], -.019 [-.044, .012], +.003 [-.037, .058]: level | -.039 [-.059, -.015], -.026 [-.053, -.001], -.029 [-.044, -.015]: loses |

v2 (descriptive): CAL-FW - TPE@40 -.039 [-.072, -.006], -.031 [-.071, .008], -.028 [-.066, .014].

Expectation: CAL-95 beats the default on v4 (held), is level or better on v3 (held), is level with TPE@40 (held on v3, failed on v4).
With 100 calibration draws CAL-95 blocks 20-24% of the history and CAL-FW only 2-5% but with looser tolerances (v4 catch .59-.60, pass .95-.97).

## Q2. Predicted false-block rate of the default gate on safe TEST releases

| Benchmark, split | Measured | Predicted from sampling | No true drop, noise only | Per-category check alone, measured / predicted |
|---|---|---|---|---|
| v2, 0 / 1 / 2 | .461 / .502 / .492 | .486 / .521 / .511 | .435 / .444 / .444 | .439, .475, .479 / .459, .491, .491 |
| v3, 0 / 1 / 2 | .469 / .460 / .478 | .462 / .458 / .469 | .415 / .402 / .404 | .427, .425, .451 / .416, .416, .432 |
| v4, 0 / 1 / 2 | .723 / .707 / .707 | .715 / .703 / .700 | .734 / .735 / .740 | .701, .684, .684 / .684, .670, .668 |

Largest difference between prediction and measurement .025 (v2, split 0), within the registered .05 on all splits: agreement is good.

## Q3. Without TEST releases whose production drop is within 0.01 of a limit

| Benchmark, split | Releases kept (unsafe) | TPE@40 - default | Full-sample gain |
|---|---|---|---|
| v3, 0 / 1 / 2 | 44 (5) / 45 (8) / 48 (11) | +.116 [.078, .143] / +.091 [.035, .149] / +.042 [-.057, .114] | +.058 / +.055 / +.060 |
| v4, 0 / 1 / 2 | 60 (18) / 59 (19) / 58 (18) | +.414 [.335, .485] / +.413 [.345, .476] / +.419 [.350, .480] | +.343 / +.342 / +.364 |

Registered claim ("the gain does not rest on borderline releases", interval above zero on every split): holds on v4, not met on v3 (split 2).
