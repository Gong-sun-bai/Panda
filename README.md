# 🐼 Panda YOLO 目标检测实验项目

基于 [Ultralytics](https://github.com/ultralytics/ultralytics) 框架的熊猫食物检测实验，支持 **YOLOv8 / YOLO11 / YOLO26** 等多种 YOLO 变体。

---

## 📁 项目结构

```
Panda/
├── train.py                  # 🔥 主训练脚本 (统一入口)
├── README.md                 # 本文档
├── yolo_dataset/             # 数据集
│   ├── data.yaml             # 数据集配置 (4类: feeds, Bamboo, Bamboo_leaves, shoot)
│   ├── train/images/         # 训练集图像 (~1963 张)
│   ├── val/images/           # 验证集图像 (~562 张)
│   └── test/images/          # 测试集图像
├── runs/                     # 训练结果输出
│   └── detect/
│       └── train/
│           └── weights/
│               ├── best.pt   # 最优权重
│               └── last.pt   # 最后一轮权重
└── ultralytics/              # Ultralytics 框架源码 (可编辑安装)
    ├── yolov8n.pt            # YOLOv8-nano 预训练权重
    ├── yolo26n.pt            # YOLO26-nano 预训练权重
    └── ultralytics/          # 核心代码
        ├── cfg/
        │   ├── default.yaml          # 默认超参数配置
        │   └── models/               # ⭐ 模型结构 YAML
        │       ├── v8/yolov8.yaml
        │       ├── 11/yolo11.yaml
        │       └── 26/yolo26.yaml
        ├── nn/
        │   ├── tasks.py              # ⭐ 模型构建核心 (parse_model)
        │   └── modules/              # ⭐ 网络模块定义
        │       ├── block.py          #   C2f, C3k2, SPPF, C2PSA 等
        │       ├── conv.py           #   Conv, DWConv, GhostConv 等
        │       ├── head.py           #   Detect, Segment, Pose 检测头
        │       └── transformer.py    #   AIFI, TransformerBlock 等
        └── engine/
            └── trainer.py            # 训练器基类
```

---

## 🚀 快速开始

### 环境安装

```bash
cd Panda/ultralytics
pip install -e ".[dev]" -i https://pypi.tuna.tsinghua.edu.cn/simple
yolo checks   # 检查环境
```

### 训练基础模型

```bash
cd Panda

# YOLOv8n (已有预训练权重)
python train.py --model yolov8n.pt --epochs 100 --batch 16 --imgsz 640

# YOLO11n (会自动下载预训练权重)
python train.py --model yolo11n.pt --epochs 100 --batch 16

# YOLO26n (已有预训练权重)
python train.py --model yolo26n.pt --epochs 100 --batch 16
```

### 不同尺度模型对比

```bash
# nano / small / medium / large / xlarge
python train.py --model yolov8n.pt --name yolov8n_exp
python train.py --model yolov8s.pt --name yolov8s_exp
python train.py --model yolov8m.pt --name yolov8m_exp
```

---

## ⚙️ train.py 全部参数说明

### 基本参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--mode` | `train` | 运行模式: `train` / `val` / `predict` / `export` |
| `--model` | `yolov8n.pt` | 模型路径 (权重 `.pt` 或结构 `.yaml`) |
| `--data` | `yolo_dataset/data.yaml` | 数据集配置路径 |

### 训练超参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--epochs` | 100 | 训练轮数 |
| `--batch` | 16 | 批大小 |
| `--imgsz` | 640 | 输入图像尺寸 |
| `--patience` | 100 | 早停轮数 (连续无改善则停止) |
| `--device` | 自动 | 训练设备 (`0`, `0,1`, `cpu`) |
| `--freeze` | None | 冻结前 N 层 (迁移学习) |
| `--resume` | False | 恢复中断的训练 |
| `--cos-lr` | False | 余弦学习率调度 |
| `--close-mosaic` | 10 | 最后 N 轮关闭 mosaic 增强 |

### 优化器参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--optimizer` | `auto` | `SGD` / `Adam` / `AdamW` / `NAdam` / `RAdam` |
| `--lr0` | 0.01 | 初始学习率 |
| `--lrf` | 0.01 | 最终学习率比例 (`final_lr = lr0 × lrf`) |
| `--momentum` | 0.937 | SGD 动量 / Adam beta1 |
| `--weight-decay` | 0.0005 | 权重衰减 (L2 正则化) |
| `--warmup-epochs` | 3.0 | 预热轮数 |

### 损失权重

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--box` | 7.5 | 边界框回归损失权重 |
| `--cls` | 0.5 | 分类损失权重 |
| `--dfl` | 1.5 | Distribution Focal Loss 权重 |

### 数据增强

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--mosaic` | 1.0 | Mosaic 增强概率 |
| `--mixup` | 0.0 | MixUp 增强概率 |
| `--cutmix` | 0.0 | CutMix 增强概率 |
| `--scale` | 0.5 | 缩放增益 |
| `--fliplr` | 0.5 | 水平翻转概率 |
| `--hsv-h/s/v` | 0.015/0.7/0.4 | 色调/饱和度/亮度增强 |

---

## 🧪 常见实验配方

### 1. 基线对比实验

```bash
# 对比不同 YOLO 版本
python train.py --model yolov8n.pt  --epochs 100 --name baseline_v8n
python train.py --model yolo11n.pt  --epochs 100 --name baseline_11n
python train.py --model yolo26n.pt  --epochs 100 --name baseline_26n
```

### 2. 超参数调优

```bash
# 更大图像尺寸
python train.py --model yolov8n.pt --imgsz 1280 --batch 8 --name v8n_1280

# 不同学习率
python train.py --model yolov8n.pt --lr0 0.001 --optimizer AdamW --name v8n_adamw

# 增加数据增强
python train.py --model yolov8n.pt --mosaic 1.0 --mixup 0.3 --cutmix 0.3 --name v8n_aug

# 余弦学习率 + 更长训练
python train.py --model yolov8n.pt --epochs 300 --cos-lr --name v8n_long
```

### 3. 迁移学习 (冻结 backbone)

```bash
# 冻结前 10 层，只训练检测头
python train.py --model yolov8n.pt --freeze 10 --epochs 50 --name v8n_freeze10
```

### 4. 自定义模型结构训练

```bash
# 用自定义 YAML 描述新网络 + 加载预训练权重
python train.py --model ./my_yolo.yaml --pretrained yolov8n.pt --epochs 100 --name custom_exp
```

### 5. 验证与预测

```bash
# 验证最优模型
python train.py --mode val --model runs/detect/baseline_v8n/weights/best.pt

# 对测试图预测
python train.py --mode predict --model runs/detect/baseline_v8n/weights/best.pt --source ./test_images/ --conf 0.5

# 导出 ONNX
python train.py --mode export --model runs/detect/baseline_v8n/weights/best.pt --format onnx
```

---

## 🏗️ 修改模型网络结构指南

### 核心文件关系

```
模型 YAML 配置 ──→ nn/tasks.py (parse_model) ──→ nn/modules/ (具体模块实现)
```

修改网络结构通常涉及以下三步：

### Step 1: 创建自定义模块

在 `ultralytics/ultralytics/nn/modules/block.py` 中添加新模块：

```python
# 示例: 添加 SE (Squeeze-and-Excitation) 注意力模块
class SEBlock(nn.Module):
    """Squeeze-and-Excitation Block."""
    def __init__(self, c1, reduction=16):
        super().__init__()
        self.avg_pool = nn.AdaptiveAvgPool2d(1)
        self.fc = nn.Sequential(
            nn.Linear(c1, c1 // reduction, bias=False),
            nn.ReLU(inplace=True),
            nn.Linear(c1 // reduction, c1, bias=False),
            nn.Sigmoid(),
        )

    def forward(self, x):
        b, c, _, _ = x.size()
        y = self.avg_pool(x).view(b, c)
        y = self.fc(y).view(b, c, 1, 1)
        return x * y.expand_as(x)
```

### Step 2: 注册模块

需要在以下文件中注册你的新模块:

**① `ultralytics/ultralytics/nn/modules/__init__.py`**

```python
from .block import (..., SEBlock)    # 添加导入

__all__ = (..., "SEBlock")           # 添加到 __all__
```

**② `ultralytics/ultralytics/nn/tasks.py`**

在 `parse_model()` 函数中，找到模块解析逻辑并添加:

```python
# 在 parse_model 函数中找到类似这样的判断链:
if m in (...):
    # 添加你的模块名
```

> **提示**: 在 `tasks.py` 中搜索 `C2f` 或 `C3k2`，找到对应的 `if/elif` 分支，按照相同的参数处理方式添加你的新模块。

### Step 3: 编写模型 YAML

创建新的 YAML 文件，如 `ultralytics/ultralytics/cfg/models/v8/yolov8-se.yaml`:

```yaml
# YOLOv8 + SE Attention 示例
nc: 80
scales:
  n: [0.33, 0.25, 1024]

backbone:
  - [-1, 1, Conv, [64, 3, 2]]       # 0-P1/2
  - [-1, 1, Conv, [128, 3, 2]]      # 1-P2/4
  - [-1, 3, C2f, [128, True]]
  - [-1, 1, Conv, [256, 3, 2]]      # 3-P3/8
  - [-1, 6, C2f, [256, True]]
  - [-1, 1, SEBlock, [256]]          # ← 新增 SE 注意力
  - [-1, 1, Conv, [512, 3, 2]]      # 6-P4/16
  - [-1, 6, C2f, [512, True]]
  - [-1, 1, Conv, [1024, 3, 2]]     # 8-P5/32
  - [-1, 3, C2f, [1024, True]]
  - [-1, 1, SPPF, [1024, 5]]        # 10

head:
  # ... (FPN/PAN + Detect 与标准 YOLOv8 一致)
  # 注意: 添加新层后层索引会变化，需要更新 Concat 和 Detect 中的引用!
```

### YAML 格式说明

模型 YAML 中的每一行定义一个网络层:

```yaml
# [from, repeats, module, args]
- [-1, 1, Conv, [64, 3, 2]]
```

| 字段 | 说明 |
|------|------|
| `from` | 输入来源。`-1` 表示上一层；`[-1, 6]` 表示多输入 (用于 Concat) |
| `repeats` | 模块重复次数 (受 `depth` 缩放系数影响) |
| `module` | 模块类名 (必须在 `nn/modules/` 中定义并注册) |
| `args` | 模块初始化参数 (第一个通道数受 `width` 缩放系数影响) |

### 缩放系数 (scales)

```yaml
scales:
  # [depth_multiple, width_multiple, max_channels]
  n: [0.33, 0.25, 1024]   # nano:  深度×0.33  宽度×0.25
  s: [0.33, 0.50, 1024]   # small: 深度×0.33  宽度×0.50
  m: [0.67, 0.75, 768]    # medium
  l: [1.00, 1.00, 512]    # large
  x: [1.00, 1.25, 512]    # xlarge
```

- **depth_multiple**: 控制 `repeats`（层的重复次数）
- **width_multiple**: 控制通道数（宽度）
- **max_channels**: 通道数上限

使用时在模型名后加尺度后缀：`yolov8n.yaml` → scale `n`

---

## 📂 关键源码文件速查

| 文件 | 用途 | 何时需要修改 |
|------|------|-------------|
| `ultralytics/nn/modules/block.py` | 基础构建块 (C2f, C3k2, SPPF, C2PSA, Bottleneck 等) | **添加新模块** |
| `ultralytics/nn/modules/conv.py` | 卷积模块 (Conv, DWConv, GhostConv, CBAM 等) | 修改卷积方式 |
| `ultralytics/nn/modules/head.py` | 检测/分割头 (Detect, Segment, Pose 等) | 修改检测头 |
| `ultralytics/nn/modules/transformer.py` | Transformer 模块 (AIFI, TransformerBlock 等) | 添加注意力机制 |
| `ultralytics/nn/modules/__init__.py` | 模块注册 (导出列表) | **注册新模块** |
| `ultralytics/nn/tasks.py` | 模型构建逻辑 (`parse_model` 函数) | **注册新模块的参数解析** |
| `ultralytics/cfg/models/` | 模型架构 YAML 定义 | **创建自定义架构** |
| `ultralytics/cfg/default.yaml` | 默认训练超参数 | 修改全局默认值 |
| `ultralytics/engine/trainer.py` | 训练器基类 | 修改训练流程 |

---

## 🔍 已有模型架构对比

| 版本 | Backbone 核心模块 | Neck 特性 | 检测头 |
|------|-------------------|-----------|--------|
| **YOLOv8** | `C2f` + `SPPF` | FPN+PAN, C2f | `Detect` |
| **YOLO11** | `C3k2` + `SPPF` + `C2PSA` | FPN+PAN, C3k2 | `Detect` |
| **YOLO26** | `C3k2` + `SPPF(3,True)` + `C2PSA` | FPN+PAN, C3k2(True) | `Detect` (end2end) |

### 各版本可用配置

```
cfg/models/v8/   → yolov8.yaml, yolov8-seg.yaml, yolov8-pose.yaml, yolov8-p6.yaml ...
cfg/models/11/   → yolo11.yaml, yolo11-seg.yaml, yolo11-pose.yaml ...
cfg/models/26/   → yolo26.yaml, yolo26-seg.yaml, yolo26-pose.yaml, yolo26-p2.yaml ...
```

---

## 💡 实验建议

1. **先跑基线**: 用预训练权重在 Panda 数据集上分别跑 YOLOv8n、YOLO11n、YOLO26n 各 100 epochs
2. **对比指标**: 重点关注 `mAP50`、`mAP50-95`，以及各类别的检测效果
3. **改结构实验**: 在基线最好的版本上修改网络结构 (如添加注意力模块、修改 FPN 层数等)
4. **消融实验**: 每次只改一个变量，方便归因
5. **结果都在 `runs/` 目录下**: 每次实验用 `--name` 命名，方便对比

---

## 📊 当前实验结果

| 模型 | Epochs | mAP50 | mAP50-95 | feeds | Bamboo | Bamboo_leaves | shoot |
|------|--------|-------|----------|-------|--------|---------------|-------|
| YOLOv8n | 50 | 0.471 | 0.207 | 0.828 | 0.284 | 0.409 | 0.365 |
| YOLO11n | - | - | - | - | - | - | - |
| YOLO26n | - | - | - | - | - | - | - |
