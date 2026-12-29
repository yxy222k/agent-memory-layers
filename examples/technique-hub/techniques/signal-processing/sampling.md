# Sampling and aliasing

[Signal processing](MEMORY.md) · [Filtering limits](filtering.md)

## Operating principle

For a uniformly sampled real sinusoid at frequency f and sample rate fs, choose integer k such that |f − k fs| lies between zero and fs/2. That is the apparent baseband frequency.

## Competing explanations

In this synthetic record, a fixed 130 Hz tone sampled at 200 samples/s appears at 70 Hz. A real 70 Hz tone gives the same apparent frequency.

## Discriminating experiment and limits

Change only the sample rate to 240 samples/s. The 130 Hz input now appears at 110 Hz while a real 70 Hz tone stays at 70 Hz. This comparison assumes an unchanged source, analog bandwidth and clock accuracy. Other input frequencies can also fold into the band.

## Refuted approach

Increasing the FFT length at the original sample rate cannot distinguish two tones that generated identical samples.
