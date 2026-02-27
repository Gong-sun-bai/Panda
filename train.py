#!/usr/bin/env python3
"""
Panda YOLO 主训练脚本
=====================
支持 YOLOv8 / YOLO11 / YOLO26 / YOLO-World 等多种 YOLO 变体的统一训练、验证、预测与导出。
可通过命令行参数灵活指定模型、数据集、各类超参数。

用法示例:
---------
# 使用预训练权重训练 YOLOv8n
python train.py --model yolov8n.pt --epochs 100 --batch 16

# 使用 YAML 从头训练 YOLO11s
python train.py --model yolo11s.yaml --epochs 200 --imgsz 1280

# 使用自定义 YAML 网络结构 + 预训练权重（迁移学习）
python train.py --model ./my_custom_yolo.yaml --pretrained yolov8n.pt --epochs 150

# 指定学习率、优化器等超参数
python train.py --model yolov8n.pt --lr0 0.001 --optimizer AdamW --weight-decay 0.01

# 恢复中断的训练
python train.py --resume --model runs/detect/train/weights/last.pt

# 验证模式
python train.py --mode val --model runs/detect/train/weights/best.pt

# 预测模式
python train.py --mode predict --model runs/detect/train/weights/best.pt --source ./test_images/

# 导出模式
python train.py --mode export --model runs/detect/train/weights/best.pt --format onnx

# YOLO-World 开放词汇检测 (使用 --world 标志)
python train.py --world --model yolov8s-worldv2.pt --epochs 100 --name world_v2s
python train.py --world --model yolov8l-worldv2.pt --epochs 50 --name world_v2l
"""

import argparse
import re
import sys
from pathlib import Path

# 确保 ultralytics 可被导入（本地开发安装模式优先）
ULTRALYTICS_ROOT = Path(__file__).resolve().parent / "ultralytics"
if ULTRALYTICS_ROOT.exists():
    sys.path.insert(0, str(ULTRALYTICS_ROOT))

from ultralytics import YOLO, YOLOWorld


# ──────────────────────────────────────────────────────────────────────────────
# 默认路径 (相对于本脚本所在目录)
# ──────────────────────────────────────────────────────────────────────────────
DEFAULT_DATA = str(Path(__file__).resolve().parent / "yolo_dataset" / "data.yaml")
DEFAULT_PROJECT = str(Path(__file__).resolve().parent / "runs")


def parse_args():
    p = argparse.ArgumentParser(
        description="Panda YOLO 统一训练/验证/预测/导出 脚本",
        formatter_class=argparse.RawTextHelpFormatter,
    )

    # ── 基本参数 ─────────────────────────────────────────────────────────────
    p.add_argument(
        "--mode",
        type=str,
        default="train",
        choices=["train", "val", "predict", "export"],
        help="运行模式 (默认: train)\n"
        "  train   - 训练模型\n"
        "  val     - 在验证集上评估\n"
        "  predict - 对图片/视频进行推理\n"
        "  export  - 导出模型 (ONNX, TensorRT 等)",
    )
    p.add_argument(
        "--model",
        type=str,
        default="yolov8n.pt",
        help="模型路径，可以是:\n"
        "  预训练权重: yolov8n.pt, yolo11n.pt, yolo26n.pt\n"
        "  模型 YAML: yolov8.yaml, yolo11.yaml, yolo26.yaml\n"
        "  自定义 YAML: ./my_model.yaml\n"
        "  checkpoint: runs/detect/train/weights/best.pt",
    )
    p.add_argument(
        "--data",
        type=str,
        default=DEFAULT_DATA,
        help=f"数据集配置文件路径 (默认: {DEFAULT_DATA})",
    )
    p.add_argument(
        "--world",
        action="store_true",
        help="使用 YOLO-World 开放词汇检测模型\n"
        "  需配合 world 系列权重: yolov8s-worldv2.pt 等\n"
        "  数据集格式与标准 YOLO 相同，无需额外处理",
    )

    # ── 训练超参数 ─────────────────────────────────────────────────────────
    train_g = p.add_argument_group("训练超参数")
    train_g.add_argument("--epochs", type=int, default=100, help="训练轮数 (默认: 100)")
    train_g.add_argument("--batch", type=int, default=64, help="批大小 (默认: 16)")
    train_g.add_argument(
        "--imgsz", type=int, default=640, help="输入图像尺寸 (默认: 640)"
    )
    train_g.add_argument(
        "--patience", type=int, default=30, help="早停轮数，无改善则停止 (默认: 30)"
    )
    train_g.add_argument(
        "--save-period",
        type=int,
        default=-1,
        help="每 N 轮保存一次 checkpoint (默认: -1 不启用)",
    )
    train_g.add_argument(
        "--device",
        type=str,
        default=None,
        help="训练设备: 0, 0,1, cpu (默认: 自动检测)",
    )
    train_g.add_argument(
        "--workers", type=int, default=8, help="DataLoader 线程数 (默认: 8)"
    )
    train_g.add_argument(
        "--fraction",
        type=float,
        default=1.0,
        help="训练数据使用比例 (0-1)，用于快速 smoke test (默认: 1.0)",
    )
    train_g.add_argument(
        "--pretrained",
        type=str,
        default=None,
        help="预训练权重路径（迁移学习时配合 YAML 模型使用）",
    )
    train_g.add_argument("--resume", action="store_true", help="恢复上一次中断的训练")
    train_g.add_argument(
        "--cache",
        type=str,
        default="False",
        help="缓存图像: True/ram/disk/False (默认: False)",
    )
    train_g.add_argument(
        "--amp", action="store_true", default=True, help="使用混合精度训练 (默认启用)"
    )
    train_g.add_argument(
        "--no-amp", dest="amp", action="store_false", help="关闭混合精度训练"
    )
    train_g.add_argument(
        "--freeze", type=int, default=None, help="冻结前 N 层 (默认: None 不冻结)"
    )
    train_g.add_argument(
        "--single-cls", action="store_true", help="将所有类别作为单一分类"
    )
    train_g.add_argument("--rect", action="store_true", help="矩形训练 (减少 padding)")
    train_g.add_argument("--cos-lr", action="store_true", help="余弦学习率调度")
    train_g.add_argument(
        "--close-mosaic",
        type=int,
        default=10,
        help="最后 N 轮关闭 mosaic 增强 (默认: 10)",
    )
    train_g.add_argument(
        "--multi-scale", type=float, default=0.0, help="多尺度训练范围 (默认: 0.0)"
    )

    # ── 优化器参数 ─────────────────────────────────────────────────────────
    opt_g = p.add_argument_group("优化器参数")
    opt_g.add_argument(
        "--optimizer",
        type=str,
        default="auto",
        help="优化器: SGD, Adam, AdamW, NAdam, RAdam, RMSProp, auto (默认: auto)",
    )
    opt_g.add_argument(
        "--lr0", type=float, default=0.01, help="初始学习率 (默认: 0.01)"
    )
    opt_g.add_argument(
        "--lrf",
        type=float,
        default=0.01,
        help="最终学习率系数 final_lr = lr0 * lrf (默认: 0.01)",
    )
    opt_g.add_argument(
        "--momentum",
        type=float,
        default=0.937,
        help="SGD 动量 / Adam beta1 (默认: 0.937)",
    )
    opt_g.add_argument(
        "--weight-decay", type=float, default=0.0005, help="权重衰减 (默认: 0.0005)"
    )
    opt_g.add_argument(
        "--warmup-epochs", type=float, default=3.0, help="预热轮数 (默认: 3.0)"
    )
    opt_g.add_argument(
        "--warmup-momentum",
        type=float,
        default=0.8,
        help="预热阶段初始动量 (默认: 0.8)",
    )
    opt_g.add_argument(
        "--warmup-bias-lr",
        type=float,
        default=0.1,
        help="预热阶段 bias 学习率 (默认: 0.1)",
    )
    opt_g.add_argument(
        "--nbs", type=int, default=64, help="名义批大小 (用于 loss 归一化) (默认: 64)"
    )

    # ── 损失权重 ─────────────────────────────────────────────────────────
    loss_g = p.add_argument_group("损失权重")
    loss_g.add_argument(
        "--box", type=float, default=7.5, help="box loss 权重 (默认: 7.5)"
    )
    loss_g.add_argument(
        "--cls", type=float, default=0.5, help="cls loss 权重 (默认: 0.5)"
    )
    loss_g.add_argument(
        "--dfl", type=float, default=1.5, help="dfl loss 权重 (默认: 1.5)"
    )

    # ── 数据增强 ─────────────────────────────────────────────────────────
    aug_g = p.add_argument_group("数据增强")
    aug_g.add_argument(
        "--hsv-h", type=float, default=0.015, help="HSV 色调增强 (默认: 0.015)"
    )
    aug_g.add_argument(
        "--hsv-s", type=float, default=0.7, help="HSV 饱和度增强 (默认: 0.7)"
    )
    aug_g.add_argument(
        "--hsv-v", type=float, default=0.4, help="HSV 亮度增强 (默认: 0.4)"
    )
    aug_g.add_argument(
        "--degrees", type=float, default=0.0, help="旋转角度 (默认: 0.0)"
    )
    aug_g.add_argument(
        "--translate", type=float, default=0.1, help="平移比例 (默认: 0.1)"
    )
    aug_g.add_argument("--scale", type=float, default=0.5, help="缩放增益 (默认: 0.5)")
    aug_g.add_argument("--shear", type=float, default=0.0, help="剪切角度 (默认: 0.0)")
    aug_g.add_argument(
        "--flipud", type=float, default=0.0, help="垂直翻转概率 (默认: 0.0)"
    )
    aug_g.add_argument(
        "--fliplr", type=float, default=0.5, help="水平翻转概率 (默认: 0.5)"
    )
    aug_g.add_argument(
        "--mosaic", type=float, default=1.0, help="Mosaic 增强概率 (默认: 1.0)"
    )
    aug_g.add_argument(
        "--mixup", type=float, default=0.0, help="MixUp 增强概率 (默认: 0.0)"
    )
    aug_g.add_argument(
        "--cutmix", type=float, default=0.0, help="CutMix 增强概率 (默认: 0.0)"
    )
    aug_g.add_argument(
        "--copy-paste", type=float, default=0.0, help="Copy-Paste 增强概率 (默认: 0.0)"
    )
    aug_g.add_argument(
        "--erasing", type=float, default=0.4, help="随机擦除概率 (默认: 0.4)"
    )

    # ── 项目管理 ─────────────────────────────────────────────────────────
    proj_g = p.add_argument_group("项目管理")
    proj_g.add_argument(
        "--project",
        type=str,
        default=DEFAULT_PROJECT,
        help=f"结果保存目录 (默认: {DEFAULT_PROJECT})",
    )
    proj_g.add_argument(
        "--name", type=str, default=None, help="实验名称 (默认: 自动编号)"
    )
    proj_g.add_argument("--exist-ok", action="store_true", help="允许覆盖已有实验目录")
    proj_g.add_argument("--seed", type=int, default=0, help="随机种子 (默认: 0)")
    proj_g.add_argument("--verbose", action="store_true", default=True, help="详细输出")

    # ── 验证 / 预测 / 导出 参数 ──────────────────────────────────────────
    other_g = p.add_argument_group("验证 / 预测 / 导出")
    other_g.add_argument(
        "--source",
        type=str,
        default=None,
        help="[predict] 推理源：图片/文件夹/视频路径",
    )
    other_g.add_argument(
        "--conf",
        type=float,
        default=None,
        help="置信度阈值 (默认: predict=0.25, val=0.001)",
    )
    other_g.add_argument(
        "--iou", type=float, default=0.7, help="NMS IoU 阈值 (默认: 0.7)"
    )
    other_g.add_argument(
        "--max-det", type=int, default=300, help="每张图最大检测数 (默认: 300)"
    )
    other_g.add_argument(
        "--format",
        type=str,
        default="torchscript",
        help="[export] 导出格式: onnx, torchscript, engine 等 (默认: torchscript)",
    )
    other_g.add_argument("--half", action="store_true", help="使用 FP16 半精度")

    return p.parse_args()


def resolve_model_path(model_str: str) -> str:
    """尝试在常见位置查找模型文件/YAML"""
    p = Path(model_str)
    if p.exists():
        return str(p)

    # 在 ultralytics 目录下寻找权重文件
    weight_path = ULTRALYTICS_ROOT / model_str
    if weight_path.exists():
        return str(weight_path)

    # 在 cfg/models 下递归查找 YAML
    cfg_dir = ULTRALYTICS_ROOT / "ultralytics" / "cfg" / "models"
    if cfg_dir.exists():
        candidates = list(cfg_dir.rglob(model_str))
        if candidates:
            return str(candidates[0])

        # 支持 scale 后缀 YAML，例如 yolov13n.yaml -> yolov13.yaml
        if model_str.endswith(".yaml"):
            name = Path(model_str).name
            unified = re.sub(r"(\d+)([nslmx])(.+)?$", r"\1\3", name)
            if unified != name:
                unified_candidates = list(cfg_dir.rglob(unified))
                if unified_candidates:
                    return str(unified_candidates[0])

    # 原样返回，让 ultralytics 框架自己处理（会自动下载预训练权重）
    return model_str


def is_world_model(args) -> bool:
    """判断是否使用 YOLO-World 模型"""
    if getattr(args, "world", False):
        return True
    # 自动检测: 模型名包含 'world' 关键字
    model_name = args.model.lower()
    return "world" in model_name


def load_model(model_path: str, world: bool = False):
    """根据模型类型加载 YOLO 或 YOLOWorld"""
    if world:
        print(f"🌍 使用 YOLO-World 模式加载: {model_path}")
        return YOLOWorld(model_path)
    return YOLO(model_path)


def run_train(args):
    """执行训练"""
    model_path = resolve_model_path(args.model)
    world = is_world_model(args)

    # 如果是 YAML 文件且指定了预训练权重，先加载 YAML 结构再加载权重
    if model_path.endswith(".yaml") and args.pretrained:
        model = load_model(model_path, world=world)
        pretrained_path = resolve_model_path(args.pretrained)
        print(f"📐 模型结构: {model_path}")
        print(f"📦 预训练权重: {pretrained_path}")
        train_kwargs = {"pretrained": pretrained_path}
    else:
        model = load_model(model_path, world=world)
        train_kwargs = {}

    # 构建训练参数
    train_kwargs.update(
        {
            "data": args.data,
            "epochs": args.epochs,
            "batch": args.batch,
            "imgsz": args.imgsz,
            "fraction": args.fraction,
            "patience": args.patience,
            "save_period": args.save_period,
            "workers": args.workers,
            "project": args.project,
            "exist_ok": args.exist_ok,
            "seed": args.seed,
            "verbose": args.verbose,
            "resume": args.resume,
            "amp": args.amp,
            "single_cls": args.single_cls,
            "rect": args.rect,
            "cos_lr": args.cos_lr,
            "close_mosaic": args.close_mosaic,
            "multi_scale": args.multi_scale,
            # 优化器
            "optimizer": args.optimizer,
            "lr0": args.lr0,
            "lrf": args.lrf,
            "momentum": args.momentum,
            "weight_decay": args.weight_decay,
            "warmup_epochs": args.warmup_epochs,
            "warmup_momentum": args.warmup_momentum,
            "warmup_bias_lr": args.warmup_bias_lr,
            "nbs": args.nbs,
            # 损失
            "box": args.box,
            "cls": args.cls,
            "dfl": args.dfl,
            # 增强
            "hsv_h": args.hsv_h,
            "hsv_s": args.hsv_s,
            "hsv_v": args.hsv_v,
            "degrees": args.degrees,
            "translate": args.translate,
            "scale": args.scale,
            "shear": args.shear,
            "flipud": args.flipud,
            "fliplr": args.fliplr,
            "mosaic": args.mosaic,
            "mixup": args.mixup,
            "cutmix": args.cutmix,
            "copy_paste": args.copy_paste,
            "erasing": args.erasing,
        }
    )

    # 条件参数
    if args.device is not None:
        train_kwargs["device"] = args.device
    if args.name is not None:
        train_kwargs["name"] = args.name
    if args.freeze is not None:
        train_kwargs["freeze"] = args.freeze

    cache_val = args.cache.lower()
    if cache_val in ("true", "ram"):
        train_kwargs["cache"] = True
    elif cache_val == "disk":
        train_kwargs["cache"] = "disk"
    else:
        train_kwargs["cache"] = False

    model_type = "YOLO-World 🌍" if world else "YOLO"
    print("=" * 60)
    print(f"🐼 Panda {model_type} 训练启动")
    print("=" * 60)
    print(f"  模型类型:   {model_type}")
    print(f"  模型:       {model_path}")
    print(f"  数据集:     {args.data}")
    print(f"  Epochs:     {args.epochs}")
    print(f"  Batch:      {args.batch}")
    print(f"  ImgSz:      {args.imgsz}")
    print(f"  优化器:     {args.optimizer}")
    print(f"  学习率:     {args.lr0} → {args.lr0 * args.lrf}")
    print(f"  设备:       {args.device or '自动'}")
    print("=" * 60)

    results = model.train(**train_kwargs)
    return results


def run_val(args):
    """执行验证"""
    model_path = resolve_model_path(args.model)
    model = load_model(model_path, world=is_world_model(args))
    val_kwargs = {
        "data": args.data,
        "imgsz": args.imgsz,
        "batch": args.batch,
        "iou": args.iou,
        "max_det": args.max_det,
        "half": args.half,
        "project": args.project,
        "verbose": args.verbose,
    }
    if args.conf is not None:
        val_kwargs["conf"] = args.conf
    if args.device is not None:
        val_kwargs["device"] = args.device
    if args.name is not None:
        val_kwargs["name"] = args.name

    print(f"🔍 验证模型: {model_path}")
    results = model.val(**val_kwargs)
    return results


def run_predict(args):
    """执行预测"""
    model_path = resolve_model_path(args.model)
    model = load_model(model_path, world=is_world_model(args))

    source = args.source
    if source is None:
        source = str(
            Path(__file__).resolve().parent / "yolo_dataset" / "test" / "images"
        )
        print(f"⚠️  未指定 --source，使用测试集: {source}")

    pred_kwargs = {
        "source": source,
        "imgsz": args.imgsz,
        "iou": args.iou,
        "max_det": args.max_det,
        "half": args.half,
        "save": True,
        "project": args.project,
        "verbose": args.verbose,
    }
    if args.conf is not None:
        pred_kwargs["conf"] = args.conf
    if args.device is not None:
        pred_kwargs["device"] = args.device
    if args.name is not None:
        pred_kwargs["name"] = args.name

    print(f"🔮 预测: model={model_path}  source={source}")
    results = model.predict(**pred_kwargs)
    return results


def run_export(args):
    """执行导出"""
    model_path = resolve_model_path(args.model)
    model = load_model(model_path, world=is_world_model(args))

    export_kwargs = {
        "format": args.format,
        "imgsz": args.imgsz,
        "half": args.half,
    }
    if args.device is not None:
        export_kwargs["device"] = args.device

    print(f"📦 导出模型: {model_path} → {args.format}")
    path = model.export(**export_kwargs)
    print(f"✅ 导出完成: {path}")
    return path


def main():
    args = parse_args()

    if args.mode == "train":
        run_train(args)
    elif args.mode == "val":
        run_val(args)
    elif args.mode == "predict":
        run_predict(args)
    elif args.mode == "export":
        run_export(args)
    else:
        print(f"❌ 未知模式: {args.mode}")
        sys.exit(1)


if __name__ == "__main__":
    main()
