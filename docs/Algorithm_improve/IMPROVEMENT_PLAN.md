# Panda food detection improvement plan

## 1) Baseline analysis from existing runs

Data sources:
- `runs/yolov5n_exp/results.csv`
- `runs/yolov8n_exp/results.csv`
- `runs/yolo11n_exp/results.csv`
- `runs/yolo26n_exp/results.csv`
- `runs/yolo_world_v2m_exp/results.csv`

Best epoch snapshot (by `mAP50-95(B)`):

| model | best epoch | P | R | mAP50 | mAP50-95 |
|---|---:|---:|---:|---:|---:|
| yolov5n | 227 | 0.5822 | 0.5243 | 0.5003 | 0.2306 |
| yolov8n | 209 | 0.6043 | 0.5034 | 0.4833 | 0.2254 |
| yolo11n | 162 | 0.5916 | 0.5281 | 0.4904 | 0.2255 |
| yolo26n | 183 | 0.5754 | 0.5458 | 0.5186 | 0.2406 |
| yolo-world-v2m | 193 | 0.6179 | 0.5276 | 0.5184 | 0.2527 |

Observed bottlenecks:
- The current best closed-set baseline is YOLO26n, but `mAP50-95` remains around 0.24.
- Label statistics indicate extremely small objects dominate: about 94.81% are smaller than 1% image area, and about 90.12% are smaller than 0.5% image area.
- The task requires food-in-hand detection under bamboo/leaf clutter, so both tiny-object sensitivity and clutter suppression matter.

## 2) Chosen improvement strategy

The new model combines two mainstream, practical improvements that are already compatible with this codebase:

1. **Add P2 detection branch** (from YOLO26 P2 design):
   - Improves recall for tiny objects by adding finer stride feature map to detection.
2. **Add CBAM attention in fine-scale head**:
   - Applied on P2/P3 head features to suppress background clutter and strengthen foreground cues under heavy occlusion-like scenes.

Training strategy updates:
- Larger input size (`imgsz=960`) to preserve tiny food detail.
- `AdamW + cosine LR` for stable optimization on small objects.
- Keep strong Mosaic, add moderate MixUp and Copy-Paste for robustness.

## 3) Implemented files

1. New model:
- `ultralytics/ultralytics/cfg/models/26/yolo26n-panda-p2-cbam.yaml`

2. One-click train+val script:
- `run_improved_train_val.sh`

## 4) One-click usage

Run with defaults:

```bash
./run_improved_train_val.sh
```

Arguments:

```bash
./run_improved_train_val.sh <model> <epochs> <batch> <imgsz> <name> <data_yaml>
```

Example:

```bash
./run_improved_train_val.sh yolo26n-panda-p2-cbam.yaml 300 64 960 y26_p2_cbam_exp /home/bai/demo/Panda/yolo_dataset/data.yaml
```

Behavior:
- Step 1: train with tuned hyperparameters.
- Step 2: automatically validate `runs/<name>/weights/best.pt`.
- Outputs:
  - train: `runs/<name>/`
  - val: `runs/<name>_val/`

## 5) Suggested ablation order

To isolate contribution:
1. `yolo26n` baseline
2. `yolo26-p2` only
3. `yolo26-p2 + CBAM` (current)
4. `+ imgsz 960` and augmentation tuning

Track for each run:
- `mAP50`, `mAP50-95`, `precision`, `recall`
- per-class AP for `feeds/Bamboo/Bamboo_leaves/shoot`
- qualitative misses in dense bamboo background
