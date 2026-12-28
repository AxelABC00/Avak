# Data in this folder: not under Apache-2.0

`ground_truth.jsonl.gz` and the telemetry (altitude, speed, time, frame name) in
`recording.jsonl.gz` are a small excerpt (1,000 of 32,823 frames, **no images**) of the
**AU-AIR** dataset:

> I. Bozcan and E. Kayacan, "AU-AIR: A Multi-modal Unmanned Aerial Vehicle Dataset for Low
> Altitude Traffic Surveillance", ICRA 2020. https://arxiv.org/abs/2001.11737

The licence statements of the dataset contradict each other:

- The dataset page said that AU-AIR is available "under the CC-BY licence"
  ([archived copy, 2020](https://web.archive.org/web/20200314102252/https://bozcani.github.io/auairdataset);
  the original address returned 404 on 2026-12-28).
- `annotations.json` inside the download lists "Attribution-NonCommercial-ShareAlike"
  (CC BY-NC-SA 2.0) and "Attribution-NonCommercial" (CC BY-NC 2.0).

We cannot resolve this. If you need certainty, ask the dataset authors; until then treat
this folder as non-commercial, share-alike, with attribution. The Apache-2.0 licence of
this repository does **not** cover it.

Changes made to the data: units converted (mm to m), three speed components merged into one
magnitude, boxes rewritten as corner coordinates, frames selected by the fixed rule in
`scripts/record_demo.py`. The detections, image statistics, violations and states in
`recording.jsonl.gz` were computed by this project with the stock `yolo11n.pt`.
