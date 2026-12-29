# Filtering and missing peaks

[Signal processing](MEMORY.md) · [Sampling and aliasing](sampling.md)

## Operating principle

A two-sample moving average replaces each sample by the mean of it and its predecessor. At half the sample rate a pure alternating sequence has equal and opposite neighbors.

## Diagnostic symptom and experiment

A line disappears after smoothing. Replay the same synthetic sequence with the filter on and off and hold the sample rate fixed. If the raw samples alternate between +1 V and −1 V, the filtered output is zero after the first pair. This separates filter cancellation from loss of the original samples.

## Limits and refuted approach

The exact null requires equal weights and a perfectly alternating sequence. A quiet filtered trace alone cannot establish a quiet input. Inspect the unfiltered sequence before inferring signal loss.
