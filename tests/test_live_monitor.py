"""Step 2 seam: one Bar Marker height per frame in; live events out."""

import numpy as np
import pytest

from weightroom_cam.depth import DepthCalibration
from weightroom_cam.live import (
    DepthReached,
    LiveMonitor,
    RackHeightLearned,
    RepFinished,
    SetEnded,
    SetStarted,
    ShortRep,
)
from weightroom_cam.synth import SquatScript, session_motion

FPS = 30.0


def heights_of(motion, noise_px=0.3, seed=0):
    n = int(motion.duration * FPS)
    heights = np.array([motion.position(i / FPS)[1] for i in range(n)])
    return heights + np.random.default_rng(seed).normal(0, noise_px, n)


def calibration_for(script: SquatScript) -> DepthCalibration:
    standing = script.rack_height_px + script.unrack_lift_px
    return DepthCalibration(standing_height=standing, depth_line=standing - script.descent_px)


def run(monitor, heights):
    events = []
    for h in heights:
        events.extend(monitor.update(h))
    return events


def of_type(events, kind):
    return [e for e in events if isinstance(e, kind)]


def first_frame_at_or_below(heights, level, after_frame):
    return after_frame + int(np.flatnonzero(heights[after_frame:] <= level)[0])


def test_depth_cue_sounds_on_the_frame_the_depth_threshold_is_crossed_and_short_reps_are_flagged():
    script = SquatScript(rep_depths=[1.0, 0.97, 0.85])
    motion = session_motion([script])
    heights = heights_of(motion)
    calibration = calibration_for(script)
    threshold_height = calibration.standing_height - 0.95 * script.descent_px

    events = run(LiveMonitor(FPS, calibration=calibration, threshold=0.95), heights)

    cues = of_type(events, DepthReached)
    assert len(cues) == 2
    for cue, truth in zip(cues, motion.reps[:2]):
        expected = first_frame_at_or_below(heights, threshold_height, int(truth.eccentric_start * FPS))
        assert cue.frame == pytest.approx(expected, abs=1)

    shorts = of_type(events, ShortRep)
    assert len(shorts) == 1
    turnaround = motion.reps[2].concentric_start * FPS
    assert 0 <= shorts[0].frame - turnaround <= 0.3 * FPS
    assert shorts[0].max_fraction == pytest.approx(0.85, abs=0.02)

    finished = of_type(events, RepFinished)
    assert [r.reached_depth for r in finished] == [True, True, False]


def test_sets_start_when_the_bar_leaves_rack_height_and_end_once_it_is_back_and_still():
    scripts = [SquatScript(rep_depths=[1.0]), SquatScript(rep_depths=[1.0, 1.0])]
    motion = session_motion(scripts)
    heights = heights_of(motion)

    events = run(LiveMonitor(FPS, calibration=calibration_for(scripts[0])), heights)

    learned = of_type(events, RackHeightLearned)
    assert len(learned) == 1
    assert learned[0].height == pytest.approx(scripts[0].rack_height_px, abs=1.0)
    started, ended = of_type(events, SetStarted), of_type(events, SetEnded)
    assert len(started) == len(ended) == 2
    for start, end, (t0, t1) in zip(started, ended, motion.sets):
        assert start.frame == pytest.approx(t0 * FPS, abs=0.35 * FPS)
        # Ends once the bar has been still in the rack for a second.
        assert end.frame == pytest.approx(t1 * FPS + FPS, abs=0.35 * FPS)
    assert len(of_type(events, RepFinished)) == 3


def test_a_finished_set_carries_its_heights_from_before_the_unrack():
    script = SquatScript(rep_depths=[1.0])
    heights = heights_of(session_motion([script]))

    (ended,) = of_type(run(LiveMonitor(FPS), heights), SetEnded)

    assert ended.first_frame < ended.start_frame
    assert np.allclose(ended.heights, heights[ended.first_frame : ended.frame + 1])


def test_while_calibrating_there_are_set_events_but_no_depth_events():
    heights = heights_of(session_motion([SquatScript(rep_depths=[1.0, 0.8])]))

    events = run(LiveMonitor(FPS, calibration=None), heights)

    assert len(of_type(events, SetEnded)) == 1
    assert not of_type(events, DepthReached) and not of_type(events, ShortRep)
    assert not of_type(events, RepFinished)


def test_losing_the_marker_for_a_few_seconds_ends_the_set():
    script = SquatScript(rep_depths=[1.0])
    heights = heights_of(session_motion([script]))
    walked_out = int(session_motion([script]).reps[0].eccentric_start * FPS)
    heights[walked_out:] = np.nan  # stepped out of view

    (ended,) = of_type(run(LiveMonitor(FPS), heights), SetEnded)

    assert ended.frame == pytest.approx(walked_out + 3 * FPS, abs=2)


def test_a_paused_deep_rep_cues_once_and_is_never_flagged_short():
    script = SquatScript(rep_depths=[1.0, 1.0], bottom_pause_s=1.5)
    heights = heights_of(session_motion([script]), noise_px=1.5)

    events = run(LiveMonitor(FPS, calibration=calibration_for(script)), heights)

    assert len(of_type(events, DepthReached)) == 2
    assert of_type(events, ShortRep) == []


def test_keyboard_can_force_a_set_to_start_and_end():
    monitor = LiveMonitor(FPS)
    run(monitor, [500.0] * 60)  # racked and still: Rack Height learned

    started = monitor.force_set_start()
    run(monitor, [500.0] * 90)  # still at Rack Height, but a forced Set stays open
    assert monitor.in_set
    ended = monitor.force_set_end()

    assert of_type(started, SetStarted) and of_type(ended, SetEnded)
    assert not monitor.in_set
