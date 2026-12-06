# Gym laptop setup (Windows)

The checklist for Step 5 ([#5](https://github.com/liang-victor/weightroom-cam/issues/5)): first run in the home gym. Everything so far has been tested only on generated footage in WSL.

## 1. Install

In PowerShell:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
git clone https://github.com/liang-victor/weightroom-cam.git
cd weightroom-cam
uv sync
```

If you'll commit from this laptop, set the repo's email to your GitHub noreply address first (the repo is public):

```powershell
git config user.email "31334142+liang-victor@users.noreply.github.com"
```

## 2. Camera and marker

- **Windows camera permission:** go to Settings → Privacy & security → Camera and turn on *Let desktop apps access your camera*.
- **Placement:** side-on to the rack (sagittal view), at about hip height, square to the bar. Leave room so the whole Bar Path stays in frame.
- **Sticker:** a fluorescent green circle, ~40–50 mm, on the sleeve end facing the camera. The tracker looks for green by default.
- **Lighting:** bright, even light lets the webcam use short exposures, which means less blur. If the image looks smeared during reps, try `--exposure -7` (or -6, -8), then add light.
- **Clear view:** check that the J-hooks, uprights and safeties don't block the sleeve end anywhere along the bar's travel.

## 3. First run

```powershell
uv run weightroom-cam serve
```

Open http://localhost:8000.

1. With the bar racked and still, the page should go from "connecting" to "calibrating". The ring on the video should sit on the sticker.
2. **Calibration Set:** unrack the empty bar, do one rep to true depth, rerack. Check the bottom frame and press **Accept**.
3. Load the bar, type the weight, and press **Set**.
4. Lift. Listen for the high tone at depth, and the low buzz if a rep turns around before reaching it.
5. Rerack. A Set Report appears with a Bar Path plot. The scale (mm/px) is read from the 450 mm plate the first time the loaded bar sits in the rack.

For your phone: `uv run weightroom-cam serve --lan`, then allow Python through Windows Firewall on **private** networks when asked.

## 4. Things to check and note for #5

- [ ] **Tracking:** does the ring stay on the sticker through fast reps, without jumping to other green things?
- [ ] **Cue timing:** does the depth tone come at the right moment? Tune the threshold with `--threshold`, or `threshold` in `weightroom-cam.toml`.
- [ ] **Latency:** what does the terminal version (`uv run weightroom-cam live`) print for cue latency at exit?
- [ ] **CPU:** in Task Manager, is the laptop keeping up at 30 fps while clips are saving?
- [ ] **Scale:** does the scale reading look right? 450 mm divided by the plate's diameter in pixels.
- [ ] **Clip size:** how big are the clips in `data/clips/`? They're your real footage for the next round of tuning.
- [ ] Anything that felt wrong or slow in the gym.

Bring back a few clips from `data/clips/` (calibration Set and working Sets, ideally including a deliberately high rep). They'll become real test fixtures.
