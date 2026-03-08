# YOLOv13 通道不匹配 Bug 修复报告

## 1. 任务目标

- 修复 `YOLO('ultralytics/ultralytics/cfg/models/v13/yolov13n.yaml')` 初始化时的通道不匹配错误：
  - 报错位置：`ultralytics/ultralytics/nn/modules/block.py`
  - 报错信息：`The size of tensor a (128) must match the size of tensor b (256) at non-singleton dimension 1`
- 查询 YOLOv13 官方文档和本地实现方式后，完成修复。
- 在 `train.py` 中落地并完成小规模训练验证。

## 2. 问题根因

- 触发链路：`HyperACE -> FuseModule.forward()`。
- `FuseModule` 在多输入特征融合时直接做逐元素相加：`fused = fused + feat`。
- 输入特征来自不同尺度分支（如 `[4, 6, 8]`），其通道数可能不同（例如 `128` 与 `256`）。
- 原实现仅在最终输出做 `channel_adjust`，没有在每路输入相加前做通道对齐，导致运行时报错。

## 3. 官方文档与本地实现核对结论

- 官方仓库：`https://github.com/iMoonLab/yolov13`
- 官方训练使用方式包含 `model = YOLO('yolov13n.yaml')`。
- 本地项目仅有 `ultralytics/ultralytics/cfg/models/v13/yolov13.yaml`（统一配置 + scale 推断），因此 `yolov13n.yaml` 需要映射到 `yolov13.yaml` 才能对齐官方用法。

## 4. 代码改动

### 4.1 多尺度融合通道对齐修复

文件：`ultralytics/ultralytics/nn/modules/block.py`

- `FuseModule` 增强：
  - 支持 `c1` 为 `int` 或 `list/tuple[int]`。
  - 新增 `target_idx`，按目标分支的通道作为融合通道基准。
  - 对每个输入分支构建 `1x1 Conv` 投影（仅在通道不一致时启用），先对齐通道再相加。
  - 仍保留空间尺寸对齐逻辑（下采样/上采样）。
- `HyperACE` 增强：
  - 允许 `c1` 传入多输入通道列表。
  - `cv1` 输入通道采用融合目标分支通道。
  - `self.fuse = FuseModule(c1, channel_adjust, target_idx=...)`。

### 4.2 模型解析阶段传递多输入通道

文件：`ultralytics/ultralytics/nn/tasks.py`

- `parse_model()` 中 `HyperACE` 分支从原先单值通道改为多输入通道列表：
  - 原：`c1 = ch[f[1]]`
  - 新：`c1 = [ch[x] for x in f]`

使 `FuseModule` 能拿到每路真实通道并完成投影对齐。

### 4.3 train.py 落地（官方命名兼容 + 小样本测试支持）

文件：`train.py`

- 新增 `--fraction` 参数并透传到 `model.train()`，用于快速 smoke test。
- 在 `resolve_model_path()` 中增加 scale 后缀 YAML 映射：
  - 例如 `yolov13n.yaml -> yolov13.yaml`
  - 保持与官方 `YOLO('yolov13n.yaml')` 用法一致。

## 5. 验证过程与结果

### 5.1 模型构建验证

执行：

```bash
conda run -n yolo python -c "import sys; sys.path.insert(0,'ultralytics'); from ultralytics import YOLO; m = YOLO('ultralytics/ultralytics/cfg/models/v13/yolov13n.yaml'); print('OK parsed')"
```

结果：`OK parsed`，模型可成功解析与构建。

### 5.2 训练入口小规模 smoke test

执行：

```bash
conda run -n yolo python train.py --mode train --model yolov13n.yaml --data yolo_dataset/data.yaml --epochs 1 --batch 4 --imgsz 64 --device cpu --workers 0 --fraction 0.01 --patience 1 --no-amp --project runs --name smoke_yolov13 --exist-ok
```

结果：

- 成功完成 1 epoch 训练与验证。
- 成功生成权重文件：
  - `.../weights/last.pt`
  - `.../weights/best.pt`
- 训练链路全程未再出现 HyperACE/FuseModule 通道不匹配错误。

### 5.3 语法校验

执行：

```bash
conda run -n yolo python -m py_compile ultralytics/ultralytics/nn/modules/block.py ultralytics/ultralytics/nn/tasks.py train.py
```

结果：通过。

## 6. 产出清单

- 修复文件：
  - `ultralytics/ultralytics/nn/modules/block.py`
  - `ultralytics/ultralytics/nn/tasks.py`
  - `train.py`
- 验证输出目录：
  - `ultralytics/runs/detect/runs/smoke_yolov13`

## 7. 未解决项

- 无阻塞性未解决项。
- 当前 smoke test 为快速验证（`fraction=0.01`, `imgsz=64`, `epochs=1`）。若用于正式结论，建议使用完整训练配置复测。
