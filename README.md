# AutoCast Vision

Real-time computer vision engine that watches PUBG Mobile match video and
detects broadcast events (eliminations, alive-team count, "Winner Winner
Chicken Dinner"). Events are sent to the overlay server and saved to a
CSV/PDF match report.

Programming for AI (PAI) term project - Bahria University.

## Dataset

No model is trained, so there is no training dataset. The project uses:

* `data/demo_match.mp4`: a synthetic match video with ground truth in `data/demo_match_truth.json`.
* Digit and HUD templates, plus test frames, taken from a 1080p BGMI Legacy Showdown Grand Finals recording.

## Approach

OpenCV processes each frame's regions of interest. Template matching and a digit reader (with Tesseract OCR as an option) detect the alive counters, kill-feed entries and the winner banner.

## Sample results (synthetic demo video)

| Event | Correct | False | Missed | Precision | Recall |
|---|---|---|---|---|---|
| Alive count | 10 | 0 | 0 | 1.00 | 1.00 |
| Elimination | 9 | 0 | 0 | 1.00 | 1.00 |
| Winner banner | 1 | 0 | 0 | 1.00 | 1.00 |

These scores are for synthetic footage only, not real matches.

## Install

```bash
pip install -r requirements.txt
# Optional but recommended for reading team tags: install the Tesseract program
#   Windows: https://github.com/UB-Mannheim/tesseract/wiki   (add it to PATH)
#   Linux:   sudo apt install tesseract-ocr python3-tk
```

Without Tesseract the project still works: the alive counter is read by the
built-in OpenCV digit reader, and team tags show as `UNKNOWN`.

## Quick demo (no game footage needed)

```bash
python main.py demo
```

This generates a synthetic match video with known events, analyses it, prints
the detected events, compares them with the ground truth (precision/recall)
and writes `output/match_report.pdf` and `output/match_report.csv`.

## Use on your own footage

1. Calibrate the regions once per video layout (alive counter, kill feed,
   winner banner). Pick a frame near the end of the match for the banner:
   `python main.py calibrate --video my_match.mp4 --time 5`
   (or drag the regions on the preview inside the GUI and press *Save calibration*).
2. Analyse: `python main.py run --video my_match.mp4 --dry-run --report`
3. Live: `python main.py run --screen --overlay-url http://localhost:3000`
4. Interface: `python main.py gui`

`--dry-run` analyses without contacting the overlay server.

### Connecting to the PUBGM Broadcast Toolkit

AutoCast can drive the toolkit's own graphics (elimination cards, Chicken
Dinner screen). The toolkit is **not modified**; AutoCast uses its existing
`/api/action` and `/api/state` routes.

1. Start the toolkit (`start.bat`) and add your teams in its control panel.
   **Each team's Tag must match the tag shown in the game's kill feed**
   (if the OCR reads it differently, add a mapping in `team_names` in
   `config/default_config.json`, e.g. `"PLAYER1": "ALPHA"`).
2. In OBS the overlay (`http://localhost:3000/overlay.html`) should already be showing.
3. Run AutoCast with the toolkit switched on:
   `python main.py run --video my_match.mp4 --toolkit`
   (live screen: `--screen --toolkit`; GUI: untick *Dry run*, keep *PUBGM Toolkit mode* ticked).
4. What happens: the first elimination starts the toolkit match automatically
   (disable with `--no-auto-start` if you press *Start match* yourself); every
   detected elimination plays the toolkit's elimination card; the winner
   banner plays Chicken Dinner. The toolkit only accepts Chicken Dinner when one
   team is left, so all other teams must have been eliminated first.
   Kills (+1) are not detected: the kill feed does not say who got the kill.

For any other overlay, `OverlayClient` POSTs each event as JSON to
`overlay_url + overlay_endpoint`. `python -m autocast.tools.mock_overlay_server`
is a stand-in server for trying that out.

## Real broadcast footage (BGMI Legacy Showdown layout)

`config/legacy_showdown.json` is calibrated on a real 1080p observer-view
recording of the Legacy Showdown Grand Finals. It reads the two counters at the
top-left (**Remaining** = players alive, **Team** = teams alive) and only
analyses frames where the match HUD is on screen (commentator cams, replays,
paused players and dark screens are ignored).

```bash
python main.py run --video my_match.mp4 --config config/legacy_showdown.json --dry-run --report
# only part of a long recording:
python main.py run --video my_match.mp4 --config config/legacy_showdown.json --start 120 --seconds 60
```

What is calibrated and what is not:

| Part | Status |
|---|---|
| Players alive / teams alive counters | Calibrated and checked on the recording (7 -> 6 -> 5 -> 4 -> 3, teams 2) |
| Match-only gate | Calibrated; closes on dark screens and paused-player frames |
| Digits 2-7 | Learned from the recording |
| Digits 0, 1, 8, 9 and 2-3 digit counts | **Not learned yet** (needs early-match footage) |
| Kill feed (who was eliminated) | **Not calibrated** for this layout |
| Winner banner | **Not calibrated** (not in the recording) |
| Driving the toolkit from real matches | **Not validated** (needs team-elimination footage) |

### Teaching AutoCast a different stream

1. Calibrate the regions: `python main.py calibrate --video clip.mp4 --config config/my_stream.json`
2. Save the HUD gate template (a frame where the match HUD is visible):
   `python -m autocast.tools.learn_template gate --video clip.mp4 --time 5 --config config/my_stream.json`
3. Teach the broadcast font, one digit at a time (pick a second where the counter
   shows a known number and give that number):
   `python -m autocast.tools.learn_template digit --video clip.mp4 --time 53 --roi alive_counter --value 6 --config config/my_stream.json`
   Repeat for every digit 0-9 and for the team counter (`--roi team_counter`).
4. Put `"hud_template"` / `"digit_templates"` paths and the detector list
   (`"detectors": ["hud_gate", "players", "teams"]`) in your config.

Digits that were never learned are never guessed: the reader returns nothing
and Tesseract (if installed) is used as a fallback.

## Project structure

```
main.py                     command line entry point
autocast/
  config.py                 ROI + detector settings (JSON, relative coordinates)
  exceptions.py             custom exception hierarchy
  evaluation.py             precision / recall against ground truth
  models/                   Event classes, MatchState (encapsulated)
  sources/                  FrameSource (ABC) -> VideoFile / ScreenCapture / Webcam
  processing/               FramePreprocessor, OCR readers (Tesseract / template)
  detectors/                BaseDetector (ABC) -> Elimination / WWCD / AliveCounter / HudGate
  services/                 DetectionEngine, OverlayClient, ToolkitClient, factory
  reports/                  EventLog (Pandas), ReportGenerator (Matplotlib PDF)
  gui/                      Tkinter app + headless-testable controller
  tools/                    demo video generator, calibration, mock overlay server
tests/                      pytest suite
```

## OOP concepts

* **Abstraction / inheritance / polymorphism:** `FrameSource` and `BaseDetector`
  are abstract base classes; the engine calls `read_frame()` / `detect()` on
  any subclass. `OcrReader` has two interchangeable back-ends.
* **Encapsulation:** `MatchState` stores data in private attributes and only
  changes through `apply()`; callers get read-only properties and copies.
* **Composition / observer:** `DetectionEngine` owns the detectors and
  publishes events to subscribed listeners (overlay client, GUI, console).
* **Exception handling:** custom errors (`SourceUnavailableError`,
  `ConfigError`, `OverlayConnectionError`, `DetectionError`); an overlay
  outage does not stop the analysis.

## Tests

```bash
python -m pytest -q
```

## Known limitations

* Thresholds (`config/default_config.json`) and ROIs were tuned on the synthetic
  demo HUD. Real PUBG Mobile footage needs calibration and some threshold tuning.
* Elimination detection counts occupied kill-feed rows: two kills that appear
  in the same instant as another entry expires can be merged into one.
* The Scikit-Learn event verifier from the proposal is an optional stretch
  and is not implemented.
