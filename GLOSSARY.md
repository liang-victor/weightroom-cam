# Weightroom Cam

A webcam-based coach for barbell lifts in a home gym. It tracks the bar from a side view, gives live depth feedback, and analyses each set after it ends.

## Structure

**Session**:
One gym visit, from starting the app to closing it; it holds one Depth Calibration and any number of Sets.
_Avoid_: workout, training

**Set**:
A run of consecutive Reps between the bar leaving Rack Height and returning to it.
_Avoid_: attempt, bout

**Rep**:
One Eccentric followed by one Concentric.
_Avoid_: repetition, lift

**Eccentric**:
The lowering phase of a Rep, from standing to the bottom.
_Avoid_: descent, negative

**Concentric**:
The rising phase of a Rep, from the bottom back to standing.
_Avoid_: ascent, drive, positive

**Rack Height**:
The Bar Marker's height while the bar rests in the rack hooks.
_Avoid_: hook height

## Tracking

**Bar Marker**:
The single tracked point on the bar, on the sleeve end facing the camera, whose position stands in for the bar's position.
_Avoid_: target, tag, dot

**Bar Path**:
The trace of the Bar Marker through one Rep, seen from the side.
_Avoid_: trajectory

## Depth

**Depth Calibration**:
A Rep done with an empty bar to verified true depth, once per Session, whose lowest point sets the Depth Line.
_Avoid_: setup rep, baseline

**Depth Line**:
The lowest bar height reached during Depth Calibration; the 100% point of the Depth Fraction.
_Avoid_: target depth, bottom line

**Depth Fraction**:
How far the bar has descended, as a share of the Depth Calibration rep's descent: 0% at its standing height, 100% at the Depth Line.
_Avoid_: depth percent, depth ratio

**Depth Threshold**:
The Depth Fraction at which a Rep counts as deep; deliberately a little under 100%, since the aim is consistently good depth, not maximal range of motion.
_Avoid_: cue threshold, target

**Depth Cue**:
The live audio signal that the Depth Fraction has crossed the Depth Threshold.
_Avoid_: beep, alert

**Short Rep**:
A Rep whose Concentric begins before the Depth Fraction reaches the Depth Threshold; announced live with its own tone.
_Avoid_: high rep, no-rep, failed rep

**Time at Depth**:
How long a Rep's Depth Fraction stays at or beyond the Depth Threshold.
_Avoid_: pause time, hold
