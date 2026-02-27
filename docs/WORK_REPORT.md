# Panda 项目工作过程摘要与运行结果
   阅读整个项目目录，实验流程和实验结果，该实验目的是通过改进yolo模型来解决熊猫在复杂情况下进食的食物分类问题，难点在于首先监控视频的分辨率较低，画面中食物比较小，其次是识别目标是熊猫手中的食物，但是熊猫经常躺在竹子竹叶中吃东西，极易造成误检。全面分析基准模型效果后，结合目前网络主流的改进方法，给出详细的改进方案，并创建对应的新模型编写训练代码，实现一键训练和验证 (不要管improve1的内容)
## 1. 任务目标

通过改进 YOLO 模型，提升熊猫复杂进食场景下的食物检测/分类效果，重点解决：
- 监控视频低分辨率导致目标小的问题。
- 熊猫在竹子/竹叶中进食造成背景干扰与误检的问题。

并完成：
- 基准实验效果全面分析。
- 给出可执行的改进方案。
- 落地新模型与一键训练+验证脚本。

## 2. 工作过程摘要

### 2.1 项目与流程梳理

已梳理关键目录与流程：
- 训练入口：`train.py`
- 基准批量脚本：`run_baseline.sh`
- 数据配置：`yolo_dataset/data.yaml`
- 结果目录：`runs/*`
- 模型配置目录：`ultralytics/ultralytics/cfg/models/`

流程确认：
1. `train.py --mode train` 训练并写入 `runs/<name>/weights/{best,last}.pt`、`results.csv`。
2. `train.py --mode val` 使用权重做验证并输出验证结果目录。

### 2.2 基准结果复盘

基于现有 `runs/*/results.csv` 提取的最优轮结果（按 `mAP50-95`）：

| 模型 | best epoch | Precision | Recall | mAP50 | mAP50-95 |
|---|---:|---:|---:|---:|---:|
| yolov5n | 227 | 0.5822 | 0.5243 | 0.5003 | 0.2306 |
| yolov8n | 209 | 0.6043 | 0.5034 | 0.4833 | 0.2254 |
| yolo11n | 162 | 0.5916 | 0.5281 | 0.4904 | 0.2255 |
| yolo26n | 183 | 0.5754 | 0.5458 | 0.5186 | 0.2406 |
| yolo_world_v2m | 193 | 0.6179 | 0.5276 | 0.5184 | 0.2527 |

标签尺寸统计（train+val 标签）：
- 目标面积 `<1%` 占比约 `94.81%`
- 目标面积 `<0.5%` 占比约 `90.12%`
MAP50准确率占比：总体feeds的准确率达80%以上，但Bamboo、Bamboo_leaf、Bamboo_shoot的准确率较低（25～40%）

结论：当前任务确属“小目标主导 + 复杂背景干扰”场景，需优先增强细粒度特征与抗干扰能力。

### 2.3 改进方案设计与落地

采用并实现的改进：
1. **P2 检测分支**：引入更高分辨率检测层，增强小目标召回。
2. **CBAM 注意力**：在细粒度头部特征处加入注意力，降低竹叶/竹竿背景干扰。
3. **训练策略**：默认使用 `imgsz=960`、`AdamW`、`cos-lr`，并保留强 Mosaic，适度 MixUp/Copy-Paste。

## 3. 已产出文件

1. 新模型配置：
- `ultralytics/ultralytics/cfg/models/26/yolo26n-panda-p2-cbam.yaml`

2. 一键训练+验证脚本：
- `run_improved_train_val.sh`

3. 方案说明文档：
- `IMPROVEMENT_PLAN.md`

4. 本文档（过程与结果归档）：
- `WORK_REPORT.md`

## 4. 运行方式

默认一键执行：

```bash
./run_improved_train_val.sh
```

自定义参数：

```bash
./run_improved_train_val.sh <model> <epochs> <batch> <imgsz> <name> <data_yaml>
```

示例：

```bash
./run_improved_train_val.sh yolo26n-panda-p2-cbam.yaml 300 64 960 y26_p2_cbam_exp /home/bai/demo/Panda/yolo_dataset/data.yaml
```

## 5. 已完成的可用性检查结果

1. 脚本语法检查：
- `bash -n run_improved_train_val.sh`：通过。

2. 模型 YAML 解析检查：
- `yaml.safe_load(yolo26n-panda-p2-cbam.yaml)`：通过。

3. 文件路径与引用检查：
- 新模型文件路径存在且可被训练脚本默认引用。

## 6. 未解决项 / 环境限制

1. 当前环境缺少深度学习依赖：
- 实例化 YOLO 模型时缺少 `torch`，因此未在本机执行真实训练轮次。

2. 当前环境未安装对应 LSP：
- `yaml-language-server` 与 `bash-language-server` 未安装，无法执行对应 LSP 诊断。

3. 外部文献检索子任务失败：
- 已记录并回退为本地实验证据驱动方案，不影响本次代码落地。

## 7. 下一步建议

1. 在具备 `torch` 的训练环境执行一键脚本跑通首轮实验。
2. 按 `IMPROVEMENT_PLAN.md` 做消融：`yolo26n` -> `P2` -> `P2+CBAM`。
3. 对难例（竹叶遮挡、手部边缘）输出可视化错误样本，迭代增强策略。

Validating /home/bai/demo/Panda/runs/yolo26_panda_p2_cbam_exp2/weights/best.pt...
Ultralytics 8.4.14 🚀 Python-3.10.19 torch-2.10.0+cu128 CUDA:0 (NVIDIA GeForce RTX 5090, 32101MiB)
YOLO26n-panda-p2-cbam summary (fused): 162 layers, 2,407,468 parameters, 0 gradients, 6.5 GFLOPs
                 Class     Images  Instances      Box(P          R      mAP50  mAP50-95): 100% ━━━━━━━━━━━━ 9/9 13.4it/s 0.7s
                   all        562        624      0.539      0.452      0.439        0.2
                 feeds        113        132      0.703      0.879      0.822      0.469
                Bamboo        103        120      0.418      0.308      0.262     0.0834
         Bamboo_leaves        117        157      0.421      0.331      0.333      0.123
                 shoot        105        215      0.615       0.29       0.34      0.124
Speed: 0.0ms preprocess, 0.2ms inference, 0.0ms loss, 0.0ms postprocess per image
Results saved to /home/bai/demo/Panda/runs/yolo26_panda_p2_cbam_exp2