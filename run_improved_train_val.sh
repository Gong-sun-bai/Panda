#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODEL="${1:-yolo26n-panda-p2-cbam.yaml}"
EPOCHS="${2:-300}"
BATCH="${3:-32}"
IMGSZ="${4:-640}"
NAME="${5:-yolo26_panda_p2_cbam_exp}"
DATA="${6:-$ROOT_DIR/yolo_dataset/data.yaml}"

python3 "$ROOT_DIR/train.py" \
  --model "$MODEL" \
  --data "$DATA" \
  --epochs "$EPOCHS" \
  --batch "$BATCH" \
  --imgsz "$IMGSZ" \
  --optimizer AdamW \
  --lr0 0.003 \
  --lrf 0.01 \
  --weight-decay 0.0005 \
  --warmup-epochs 5 \
  --cos-lr \
  --close-mosaic 15 \
  --mosaic 1.0 \
  --mixup 0.1 \
  --copy-paste 0.2 \
  --erasing 0.2 \
  --name "$NAME"

BEST_PT="$ROOT_DIR/runs/$NAME/weights/best.pt"
if [[ ! -f "$BEST_PT" ]]; then
  echo "best.pt not found: $BEST_PT" >&2
  exit 1
fi

python3 "$ROOT_DIR/train.py" \
  --mode val \
  --model "$BEST_PT" \
  --data "$DATA" \
  --imgsz "$IMGSZ" \
  --batch "$BATCH" \
  --name "${NAME}_val"

echo "train done: $ROOT_DIR/runs/$NAME"
echo "val done:   $ROOT_DIR/runs/${NAME}_val"
