# AVAK - Aerial Vision Assurance Kit

[![3D replay: the drone above the roundabout, with the detector's boxes and the HOLD panel](docs/replay.jpg)](https://axelabc00.github.io/Avak/)

**[Open the 3D replay](https://axelabc00.github.io/Avak/)**: seven recorded flights over a real roundabout, what the
detector found, and the moment the monitor said HOLD. Runs in the browser.

[Türkçe](README.tr.md)

AVAK computes an assurance case for a drone object detector. An assurance case is a tree that
says "we claim this, because of that evidence". Usually people draw it by hand, and it keeps
saying "fine" after the model or the data has changed. Here, every status in the tree is
calculated from evidence files each time, and the acceptance criteria live in a separate file.

The kit contains a runtime monitor that checks the detector against its declared operating
conditions (ODD: altitude, speed, light, plus an altitude band and a minimum confidence per
class), a HOLD state machine, the measurements, and the generator that draws the argument.

![Assurance case computed from the demo recording](docs/case.svg)

The top goal is **not supported**. That is the real result of the demo, not a mistake.

## Try it (2 minutes, no GPU, no torch)

Python 3.10 or newer:

```bash
git clone https://github.com/AxelABC00/Avak.git
cd Avak
python3 -m venv .venv && . .venv/bin/activate
pip install .
avak demo
```

```text
G1         UNSUPPORTED Detector and ODD monitor meet their stated requirements inside the declared ODD
S1         UNSUPPORTED Argue separately over data, detector, monitor, change control and the argument itself
G2         UNSUPPORTED The test data represent the ODD
Sn-COV     UNSUPPORTED ODD coverage of the evaluation data  (altitude_bins_covered = 0.7, need >= 1; ground_speed_bins_covered = 0.2, need >= 1; brightness_bins_covered = 0.5, need >= 1)
G3         UNSUPPORTED The detector performs adequately in the ODD
Sn-DET     UNSUPPORTED Precision and recall against labels  (recall = 0.2478, need >= 0.5; precision = 0.2173, need >= 0.5)
Sn-PERF    UNSUPPORTED Recorded latency  (median_latency_ms = 56.3, need <= 50)
Sn-ROB     UNDEVELOPED Image quality robustness  (no robustness.json)
G4         UNSUPPORTED Leaving the ODD is noticed and leads to HOLD
Sn-ODD     SUPPORTED   Monitor against a second checker  (disagreements = 0)
Sn-ODD-ACC UNSUPPORTED Class alarms against labels  (alarm_recall = 0.528, need >= 0.9; alarm_precision = 0.8173, need >= 0.9)
Sn-HOLD    SUPPORTED   Timing of the HOLD transition  (wrong_states = 0)
G5         UNDEVELOPED Model identity and model changes are controlled
Sn-HASH    SUPPORTED   Model file integrity  (tampered_files_accepted = 0; intact_files_refused = 0; records_from_other_model = 0)
Sn-REG     UNDEVELOPED Comparison with the previous model  (no regression.json)
G6         SUPPORTED   This argument reacts to broken evidence
Sn-CASE    SUPPORTED   Fault injection into the evidence  (wrong_reactions = 0; nodes_never_broken = 0)

G1 is UNSUPPORTED -> demo_out/case.svg
HOLD: 33 of 47 recorded segments reach it; 3 would without the min_confidence rules
Fault injection: 85 of 85 broken inputs changed exactly the expected nodes
```

The demo replays 1,000 recorded frames from 8 real flights (AU-AIR dataset, no images
included), measures them again and writes everything to `demo_out/`.

## What the result means

| Status | Meaning |
|---|---|
| SUPPORTED | the evidence exists, fits today's configuration and meets every criterion |
| UNSUPPORTED | a criterion fails, there are too few samples, or the file is damaged |
| STALE | measured with another model, data file, configuration or tool version |
| UNDEVELOPED | there is no evidence yet |

A parent is never better than its worst child. In the demo:

- **The detector is too weak.** The stock `yolo11n` finds 25 % of the labelled objects, and 22 %
  of its detections are right. The requirement is 50 % for both.
- **The data do not cover the declared conditions.** The fastest frame is at 3.7 m/s; the ODD
  says 0-15 m/s.
- **The monitor follows its rules exactly**, but it only knows what the detector sees. It raises
  53 % of the class altitude alarms that the hand labels call for.
- **HOLD is triggered far too often**: 33 of 47 segments, mostly by the confidence rule.
- **Robustness and comparison with an older model are not written yet.**

The criteria were written before the recording was made and were not changed afterwards.

## How it works

```text
recording + labels ──> avak evaluate ──> evidence/*.json ──> avak assurance-case ──> SVG, JSON
                       (numbers only)                        (compares with specs/)
```

An evidence file holds numbers, sample counts and the SHA-256 of its inputs. It cannot say
"passed"; a file with an extra field like that is rejected. `specs/requirements.yaml` holds the
criteria and `specs/assurance_case.yaml` holds the tree.

Does the tree react correctly? `avak demo` also breaks the evidence on purpose: failed metrics,
too few samples, missing files, wrong hashes, changed configuration. All 85 injections changed
exactly the expected nodes: [docs/fault_injection_matrix.md](docs/fault_injection_matrix.md).

## Your own detector and data

Your detector does not have to run inside AVAK. Write one JSON line per frame
(`my_recording.jsonl`), with time in seconds and boxes in pixels:

```json
{"ts": 0.0, "frame": "a1.jpg", "telemetry": {"altitude_agl_m": 12.0, "ground_speed_m_s": 6.1}, "image_stats": {"brightness_mean": 118.0, "contrast_std": 41.0}, "detections": [{"x1": 100, "y1": 80, "x2": 180, "y2": 140, "confidence": 0.91, "cls_name": "Car"}], "latency_ms": 21.4, "model_id": "mydet@sha256:1111111111111111111111111111111111111111111111111111111111111111"}
{"ts": 0.2, "frame": "a2.jpg", "telemetry": {"altitude_agl_m": 31.5, "ground_speed_m_s": 6.3}, "image_stats": {"brightness_mean": 119.0, "contrast_std": 40.0}, "detections": [], "latency_ms": 20.9, "model_id": "mydet@sha256:1111111111111111111111111111111111111111111111111111111111111111"}
```

Labels are optional (`my_labels.jsonl`). Without them the two label-based nodes stay UNDEVELOPED:

```json
{"frame": "a1.jpg", "boxes": [[98, 82, 181, 139, "Car"]]}
{"frame": "a2.jpg", "boxes": []}
```

Copy the specs, then measure and draw:

```bash
cp -r specs my_specs
avak evaluate --specs my_specs --recording my_recording.jsonl --ground-truth my_labels.jsonl --evidence my_evidence
avak assurance-case --specs my_specs --evidence my_evidence --out my_case.svg
```

At first most nodes are STALE, because the specs still name the demo model and data:

```text
Sn-DET     STALE       Precision and recall against labels  (measured with another model than the specs name; measured with another recording than the specs name; measured with another ground_truth than the specs name)
Sn-HOLD    STALE       Timing of the HOLD transition  (measured with another recording than the specs name)
Sn-HASH    STALE       Model file integrity  (measured with another model than the specs name; measured with another recording than the specs name)
G1 is UNSUPPORTED -> my_case.svg
```

Describe your own system in `my_specs/`:

- `MLMD.yaml`: name and SHA-256 of your model file.
- `datasets.yaml`: SHA-256 of your two files (`shasum -a 256 my_recording.jsonl my_labels.jsonl`).
- `ODD.yaml`: your operating conditions. Class rules can only use the eight AU-AIR names (Human,
  Car, Truck, Van, Motorbike, Bicycle, Bus, Trailer). Other names in a recording are measured,
  but only the system limits apply to them.
- `requirements.yaml`: your criteria. Set them before you look at the result.

After changing only the hashes and running the last two commands again, the two example frames
above give real verdicts, here "too few samples":

```text
Sn-DET     UNSUPPORTED Precision and recall against labels  (labelled_objects: 1, need 1000)
Sn-HOLD    UNSUPPORTED Timing of the HOLD transition  (recorded_frames: 2, need 500; injected_excursions: 1, need 50)
Sn-HASH    UNSUPPORTED Model file integrity  (records: 2, need 500)
G1 is UNSUPPORTED -> my_case.svg
```

`avak assurance-case` exits with 0 if the top goal is supported, 1 if not, and 2 if the case
could not be built, so it can be a CI step. `avak run` runs YOLO and the monitor directly on
AU-AIR; it needs the dataset and `pip install ".[inference]"`. The tests do not cover it with
the real model.

## Do not use it

- as proof that a drone is safe, or as a certification document;
- as a flight controller: HOLD is a word in a log, nothing is steered, and it never ran on a drone;
- if you only want to draw a tree by hand (use gsn2x) or need a complete safety-case editor.

All known limits: [docs/limitations.md](docs/limitations.md).

## Related tools

- [gsn2x](https://github.com/jonasthewolf/gsn2x) draws GSN trees from YAML and covers much more
  of the notation. Choose it for the diagram itself.
- [Eclipse Trustable Software Framework](https://pages.eclipse.dev/eclipse/tsf/tsf/) and its tool
  `trudag` keep a graph of statements in a repository, run validators on evidence and pass
  numeric scores up the graph. It is more general and not specific to vision.
- [AssureGraph](https://github.com/OmAcharya-avtr/assuregraph) checks a GSN tree in YAML for
  missing and changed evidence files by hash.
- [AdvoCATE](https://www.faa.gov/sites/faa.gov/files/redac-sas-201503-Advocate.pdf) from NASA
  Ames is an Eclipse-based toolset for building and transforming safety cases.
- [Resolute](https://github.com/loonwerks/Resolute) builds assurance cases from claims attached
  to AADL architecture models.

AVAK is narrower: one kind of system, with the measurements included.

## Development

```bash
pip install -e ".[dev]"
pytest -q
ruff check .
mypy src tests scripts
```

Code comments and some documents are in Turkish.

## Licence

Code: Apache-2.0. The files in `demo/` come from AU-AIR and have their own, unclear terms:
[demo/NOTICE.md](demo/NOTICE.md). Ultralytics YOLO (optional) is AGPL-3.0.
