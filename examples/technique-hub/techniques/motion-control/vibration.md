# Vibration after a move

[Motion control](MEMORY.md) · [Compare endpoint error](positioning.md)

## Operating principle and symptom

A decaying sinusoid can appear after a simulated step. Estimate its frequency from equally spaced peaks on the same side of the baseline. A 10 ms period corresponds to 100 Hz.

## Competing explanations and experiment

A lower residual after a slower sweep supports timing effects but cannot establish a unique cause. Independently check clock drift with a static reference.
Compare the stationary trace with the post-step trace at the same sampling rate. A persistent line in both weakens a pure ring-down explanation. A transient alone does not separate mechanical resonance from a controller mode.

## Limits and refuted approach

This period estimate assumes one resolved mode, a reliable clock and adequate sampling. In the synthetic trace, averaging signed error hides the oscillation because opposite peaks cancel. Compare peak envelopes instead.
