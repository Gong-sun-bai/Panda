# Panda 定向调参与小规模验证报告（2026-02-26）

## 1. 目标

在当前 `yolo26n-panda-p2-cbam` 方案上，针对“低分辨率小目标 + 竹叶遮挡干扰”场景进行最新可落地策略调研与定向调参，并通过小规模实验验证结果优于原始结果（`mAP50-95=0.200`）。

## 2. 关键步骤

1. 基线复验（确保对比公平）
- 命令：

```bash
conda run -n yolo python3 train.py --mode val --model /home/bai/demo/Panda/runs/yolo26_panda_p2_cbam_imgz640/weights/best.pt --data /home/bai/demo/Panda/yolo_dataset/data.yaml --imgsz 640 --batch 32 --name baseline_exp2_reval --project /home/bai/demo/Panda/runs
```

2. 最新方案调研（可落地优先）
- 结合 Ultralytics 文档/社区与近年小目标研究趋势，确定本任务优先路线：
  - 保留 P2 高分辨率检测分支。
  - 降低会破坏细粒度语义的一些强混合增广。
  - 采用高分辨率权重继续小步微调。

3. 定向小规模微调实验
- 命令：

```bash
conda run -n yolo python3 train.py --model /home/bai/demo/Panda/runs/yolo26_panda_p2_cbam_imgz960/weights/best.pt --data /home/bai/demo/Panda/yolo_dataset/data.yaml --epochs 20 --batch 16 --imgsz 960 --optimizer AdamW --lr0 0.0015 --lrf 0.01 --weight-decay 0.0005 --warmup-epochs 1 --cos-lr --close-mosaic 6 --mosaic 0.4 --mixup 0.0 --copy-paste 0.0 --erasing 0.0 --translate 0.05 --scale 0.3 --name yolo26_panda_p2_cbam_tune_small_v1 --project /home/bai/demo/Panda/runs
```

4. 微调结果复验
- 命令：

```bash
conda run -n yolo python3 train.py --mode val --model /home/bai/demo/Panda/runs/yolo26_panda_p2_cbam_tune_small_v1/weights/best.pt --data /home/bai/demo/Panda/yolo_dataset/data.yaml --imgsz 960 --batch 16 --name tuned_small_v1_reval --project /home/bai/demo/Panda/runs
```

## 3. 运行结果

### 3.1 基线复验结果
- 输出目录：`/home/bai/demo/Panda/runs/baseline_exp2_reval`
- 关键指标（all）：
  - Precision: `0.534`
  - Recall: `0.450`
  - mAP50: `0.437`
  - mAP50-95: `0.200`

### 3.2 微调训练结果（small v1）
- 输出目录：`/home/bai/demo/Panda/runs/yolo26_panda_p2_cbam_tune_small_v1`
- `results.csv` 统计：
  - best epoch: `14`
  - best mAP50-95: `0.22433`
  - last epoch (20) mAP50-95: `0.22036`

### 3.3 微调复验结果
- 输出目录：`/home/bai/demo/Panda/runs/tuned_small_v1_reval`
- 关键指标（all）：
  - Precision: `0.605`
  - Recall: `0.482`
  - mAP50: `0.479`
  - mAP50-95: `0.224`

### 3.4 对比结论
- 对比基线 `mAP50-95=0.200`，本次小规模调参复验 `mAP50-95=0.224`。
- 绝对提升：`+0.024`。
- 相对提升约：`+12%`。

## 4. 本次确定的有效调参方案

- `imgsz=960`
- `epochs=20`（小规模验证）
- `batch=16`
- `optimizer=AdamW`
- `lr0=0.0015`, `lrf=0.01`, `warmup_epochs=1`, `cos_lr=True`
- `close_mosaic=6`
- `mosaic=0.4`, `mixup=0.0`, `copy_paste=0.0`, `erasing=0.0`
- `translate=0.05`, `scale=0.3`

## 5. 未解决项

1. 本次为“小规模快速验证”（20 epoch）并非最终 full-run 最优点，建议在该参数附近做 80~150 epoch 精调确认最终上限。
2. `Bamboo` 类提升有限（`mAP50-95` 仍偏低），后续可针对该类做样本重加权与难例挖掘。
3. 外部 librarian 子任务存在模型不可用报错，本次已通过直连检索 + 本地实证完成替代闭环。

python3 train.py --model /home/bai/demo/Panda/runs/yolo26_panda_p2_cbam_imgz960/weights/best.pt --epochs 150 --batch 32 --imgsz 960 --optimizer AdamW --lr0 0.0015 --lrf 0.01 --weight-decay 0.0005 --warmup-epochs 1 --cos-lr --close-mosaic 6 --mosaic 0.4 --mixup 0.0 --copy-paste 0.0 --erasing 0.0 --translate 0.05 --scale 0.3 --name yolo26_panda_p2_cbam_tune_v1