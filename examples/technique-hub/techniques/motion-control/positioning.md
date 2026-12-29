# Positioning and approach direction

[Motion control](MEMORY.md) · [Check vibration first](vibration.md)

## Operating principle

For a fixed target, define signed error as measured position minus target position.
Compare means from opposite approaches after equal dwell times. A common offset shifts both means. A direction-dependent term changes their difference.

## Implementation and limits

In the simulated low-speed run only, with a constant payload and the reference at 20 °C, wait 80 ms before reading position. Re-establish the dwell time if either load or temperature changes.

## Diagnostic symptoms and competing explanations

The simulated means are +3 µm and −1 µm. Their difference is 4 µm. Backlash, controller hysteresis and time-dependent drift can all affect a pair of readings.

## Discriminating experiment

Interleave positive and negative approaches, record an independent position reference, and repeat with the order reversed. A sign change with approach but not with time order argues against monotonic drift alone. It cannot isolate backlash from control hysteresis.

## Refuted approach

Subtracting a fixed 1 µm offset centers these two means but leaves the 4 µm separation unchanged.
