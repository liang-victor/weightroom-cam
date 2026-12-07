# Measurement accuracy at 30 fps

These figures come from generated footage with known ground truth (`weightroom_cam.synth`), so they're a best case. Real footage adds lighting, compression and a real sticker, and Step 5 will re-measure on it ([#5](https://github.com/liang-victor/weightroom-cam/issues/5)).

| Measure | Accuracy on generated footage | Why |
|---|---|---|
| Bar Marker position | ~0.1–0.2 px (≈0.5 mm at 3.3 mm/px) | Saturation-weighted centroid; motion blur centres at mid-exposure |
| Rep phase boundaries | ±3 frames (100 ms) | Each phase eases in and out, so it has no single exact first frame. Boundaries are where speed falls below 10% of the phase's peak |
| Depth Fraction | ±1–2% | Bar height relative to the Depth Calibration |
| Scale (mm/px) from a 450 mm plate | ±2% | Edge found along rays from the marker while the bar is still |
| Mean Concentric Velocity | ±6% | Mean of smoothed velocity over the Concentric |
| Peak Concentric Velocity | ±5% | Savitzky–Golay derivative (0.3 s window) |
| Peak Concentric Acceleration | **±25%** | A second derivative of a 30 fps signal. Fast Concentrics (0.6 s) read ~20% low, because smoothing blunts the peak. Slow ones (1.5 s) read ~13% high, because the bottom turnaround bleeds into the Concentric |
| Peak force | as acceleration | F = m·(a + g), so it inherits the acceleration error, diluted by g |

## What would improve it

- **A higher frame rate.** At 60 fps, the smoothing window can halve for the same noise, which matters most for acceleration. See "A better camera" in the [roadmap](roadmap.md).
- **Shorter, brighter exposure.** This reduces blur, though the tracker already copes with blur.
- **Treat acceleration and force as trends, not absolutes.** Comparing the same lifter on the same setup over time is much more reliable than any single number.
