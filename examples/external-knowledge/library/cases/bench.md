# Synthetic bench

## Rate test

Prediction for an ideal sampler, not a measurement. At 200 samples/s, a 130 Hz tone appears at 70 Hz, just like a real 70 Hz tone.
Change only the rate to 240 samples/s, holding the source, analog bandwidth and clock accuracy fixed.
The 130 Hz input now appears at 110 Hz while the real 70 Hz tone stays at 70 Hz.

### Limits

A shift distinguishes these two hypotheses but does not uniquely identify the input. Other frequencies can fold to the same pair.
Increasing FFT length alone cannot separate identical samples. Use an independent reference to verify the input.

## Unrelated control

Record acquisition time separately.
