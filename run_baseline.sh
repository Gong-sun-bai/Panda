#!/bin/bash
# ============================================================
# Panda 基准实验: 自动依次训练 YOLOv5n / v8n / 11n / 26n / World
# ============================================================
set -e

EPOCHS=300
BATCH=128
COMMON_ARGS="--epochs $EPOCHS --batch $BATCH --imgsz 640"

echo "=============================================="
echo "🐼 Panda 基准实验开始"
echo "  Epochs: $EPOCHS  Batch: $BATCH"
echo "=============================================="

# 1. YOLOv5n
echo ""
echo "▶ [1/5] YOLOv5n 开始训练..."
python train.py --model yolov5n.pt $COMMON_ARGS --name yolov5n_exp
echo "✅ [1/5] YOLOv5n 完成"

# 2. YOLOv8n
echo ""
echo "▶ [2/5] YOLOv8n 开始训练..."
python train.py --model yolov8n.pt $COMMON_ARGS --name yolov8n_exp
echo "✅ [2/5] YOLOv8n 完成"

# 3. YOLO11n
echo ""
echo "▶ [3/5] YOLO11n 开始训练..."
python train.py --model yolo11n.pt $COMMON_ARGS --name yolo11n_exp
echo "✅ [3/5] YOLO11n 完成"

# 4. YOLO26n
echo ""
echo "▶ [4/5] YOLO26n 开始训练..."
python train.py --model yolo26n.pt $COMMON_ARGS --name yolo26n_exp
echo "✅ [4/5] YOLO26n 完成"

# 5. YOLO-World v2m
echo ""
echo "▶ [5/5] YOLO-World-v2m 开始训练..."
python train.py --world --model yolov8m-worldv2.pt $COMMON_ARGS --name yolo_world_v2m_exp --batch 64
echo "✅ [5/5] YOLO-World-v2m 完成"

echo ""
echo "=============================================="
echo "🎉 全部 5 个基准实验完成!"
echo "  结果目录: runs/"
echo "=============================================="
echo ""
echo "各实验结果路径:"
echo "  runs/yolov5n_exp/"
echo "  runs/yolov8n_exp/"
echo "  runs/yolo11n_exp/"
echo "  runs/yolo26n_exp/"
echo "  runs/yolo_world_v2m_exp/"
