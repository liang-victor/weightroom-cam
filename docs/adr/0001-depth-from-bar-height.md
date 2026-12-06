# Depth is judged from bar height, not pose estimation

Squat depth is properly a body measure (hip crease below the top of the knee), but we judge it from the Bar Marker's height against a Depth Line set by an empty-bar Depth Calibration each Session. The lifter's goal is consistent depth under heavy load, not rulebook-perfect depth. A bar-height proxy is cheap enough to run live on the gym laptop's i5-10610U (integrated graphics), which a live Depth Cue requires. Pose estimation is also unreliable here, because the power rack's safeties can block the view of the hips and knees.

## Consequences

- Depth is relative to the Session's calibration. If the camera moves mid-Session, the Depth Line is wrong until the next Depth Calibration.
- Pose estimation remains a possible future addition for a true hip-below-knee check, but it would complement the bar-height check, not replace it.
