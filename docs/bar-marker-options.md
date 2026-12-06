# Bar marker options: ArUco vs bright sticker

We need one point on the bar that the camera can find in every frame, seen from the side (sagittal view). The sleeve end is the natural spot: it sits on the bar's axis, so it moves exactly as the bar does. This doc compares the two candidates.

## What an ArUco marker is

An ArUco marker is a small black-and-white square grid, a bit like a simple QR code, that OpenCV can detect and identify out of the box. Each marker encodes an ID, and detection returns the marker's four corners to sub-pixel accuracy.

What it gives us:

- **No mistaking it for something else.** A random red water bottle won't be confused with it, because the ID must match.
- **Free scale calibration.** If the printed marker is exactly 100 mm wide, its corner spacing in pixels tells us mm-per-pixel at the bar's plane. We need that to report velocity in m/s.
- **Orientation**, which lets us notice if the camera isn't square to the bar.

## Weaknesses of ArUco for this use

### 1. It's small in the frame

A rough estimate for a typical 1280×720 webcam (~70° horizontal field of view) placed ~3 m from the rack:

| | value |
|---|---|
| Frame width covered at 3 m | ~4.2 m |
| Scale | ~3.3 mm per pixel |
| Marker that fits on a 50 mm Olympic sleeve end | ~15 px wide |
| One grid cell of a 4×4 marker (6 cells across, including the border) | ~2.5 px |

Detection needs several pixels per cell to work reliably, so **a marker the size of the sleeve end is too small.** It needs to be ~100–150 mm wide, which means mounting a rigid card on or beside the sleeve end, or on the face of the outermost plate.

### 2. Motion blur

Bar speed in a squat can reach ~1 m/s on the way up. With a webcam exposure of 1/60 s, that's ~17 mm of blur, around 5 px at the scale above. Blur smears the black-and-white grid, and ArUco detection tends to fail exactly during the fastest part of the rep, which is the part we care about most. Dim gym lighting makes it worse, because auto-exposure lengthens the exposure time.

A bright colour blob is much more tolerant of blur. A smeared blob is still a blob, and its centre lands at roughly the bar's mid-exposure position.

## Bright sticker (colour blob)

The sticker is a solid, saturated circle (fluorescent green or magenta) on the sleeve end. We find it by colour thresholding and take its centre.

- **Pros:** Survives motion blur, cheap to detect (well within reach of the i5-10610U at 30 fps), and works even when small in frame (~15 px).
- **Cons:** It can be confused with anything else in that colour, though restricting the search to a region around the last known position mostly fixes that. Detection depends on lighting colour. There's no built-in scale, unless the sticker's diameter is known, and blur makes measuring diameter unreliable.

## Note: the live depth cue doesn't need scale

The depth cue compares the bar's height to a line recorded during Depth Calibration, both in pixels. Real-world units (mm, m/s, m/s²) only matter for the post-set analysis. Scale can therefore come from a one-off static measurement while the bar sits still in the rack. Options are an ArUco card held at the sleeve end, the known plate diameter (450 mm for standard bumper plates), or the bar's sleeve length.

## Recommendation

**Hybrid:** a bright sticker on the sleeve end for frame-by-frame tracking, and a printed ArUco marker used only while static for scale calibration. If you'd rather keep it to one marker, use the bright sticker alone and get scale from the plate diameter.

## Making it work in practice (either option)

- **Lighting matters more than the marker.** Bright, even light lets the webcam use short exposures. If the webcam allows it, lock exposure manually rather than leaving it on auto.
- **Point the camera square to the sagittal plane**, at roughly hip height, far enough away that the whole bar path stays in frame with margin.
- **Use matte paper or vinyl.** Glossy prints reflect gym lights and wash out.
- **Keep the line of sight clear.** Make sure rack uprights and J-hooks don't block the sleeve end anywhere along the bar's travel.

## If you try ArUco: generating and detecting

Requires OpenCV ≥ 4.7 (`opencv-contrib-python` isn't needed for the core detector in recent versions).

```python
import cv2

dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)

# Generate marker ID 0 as a 600x600 px image, then print it at an exact
# physical size (e.g. 120 mm) and leave a white margin around it.
img = cv2.aruco.generateImageMarker(dictionary, 0, 600)
cv2.imwrite("aruco_4x4_id0.png", img)

# Detect
detector = cv2.aruco.ArucoDetector(dictionary, cv2.aruco.DetectorParameters())
gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
corners, ids, rejected = detector.detectMarkers(gray)
```

`DICT_4X4_50` is the coarsest grid (biggest cells), which is the best choice when the marker is small in frame.

## Open questions to settle with real footage

- At the real camera distance, how many pixels wide is the sleeve end?
- At the gym's lighting, how much do markers blur at peak concentric speed?
- How often does an ArUco card fail to detect mid-rep, compared with a colour sticker?
