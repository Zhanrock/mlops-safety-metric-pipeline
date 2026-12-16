# Research: tuning ML release gates

Experiments for a paper on how an ML release gate (which checks to run, with
what tolerances, and how to spend a small validation budget across edge cases)
should be configured, and whether an agentic LLM loop finds a good gate faster
than search. Separate from the demo pipeline in `src/`.

- `benchmark.py`: 49 model releases (benign retrains and fault-injected mutants) with
  production-measured safety labels; offline, built from scikit-learn's digits.
- `benchmark_v3.py`: confirmation benchmark (Fashion-MNIST, MLP detector, separate image pools for
  TUNE and TEST); hypotheses pre-registered in `experiments/LOG.md`, 2026-12-16-a.
- `gate.py`: the configurable gate, its text form, and catch x pass scoring on
  tune / test halves of the releases.
- `search.py`: default, random, TPE, OPRO (LLM proposes) and TextGrad (LLM critique + update).
- Runs: push a branch `run/<id>` with `experiments/plan.json`; GitHub Actions runs it and
  commits `results/<id>/`. Log of runs: `experiments/LOG.md`.
