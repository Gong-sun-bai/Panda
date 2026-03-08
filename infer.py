#!/usr/bin/env python3
"""
Panda YOLO 推理脚本
====================
模仿 train.py 的参数风格，支持：
1) 单张图片推理
2) 单个视频推理
3) 文件夹批量推理（可包含图片与视频）
4) 实时检测（视频/摄像头弹窗显示，叠加 FPS）

用法示例:
---------
# 单图推理（输出到默认目录）
python infer.py --model yolo26n.pt --source ./demo.jpg

# 视频推理并指定输出文件
python infer.py --model yolo26n.pt --source ./demo.mp4 --output ./out/demo_pred.mp4

# 文件夹批量推理（包含图片/视频）
python infer.py --model /home/bai/demo/Panda/runs/yolo26n_exp/weights/best.pt --source ./video --output ./out_video --recursive

# 实时检测（读取视频并弹窗显示 FPS，按 q 退出）
python infer.py --model /home/bai/demo/Panda/runs/yolo26n_exp/weights/best.pt --source /home/bai/demo/Panda/video/飞书20260306-204437.mp4 --mode realtime

# 摄像头实时检测（source 为摄像头编号）
python infer.py --model yolo26n.pt --source 0 --mode realtime

# YOLO-World 模型
python infer.py --world --model yolov8s-worldv2.pt --source ./demo.jpg
"""

import argparse
import re
import sys
import time
from pathlib import Path
from typing import List

import cv2

# 确保 ultralytics 可被导入（本地开发安装模式优先）
ULTRALYTICS_ROOT = Path(__file__).resolve().parent / "ultralytics"
if ULTRALYTICS_ROOT.exists():
    sys.path.insert(0, str(ULTRALYTICS_ROOT))

from ultralytics import YOLO, YOLOWorld


# ──────────────────────────────────────────────────────────────────────────────
# 默认路径 (相对于本脚本所在目录)
# ──────────────────────────────────────────────────────────────────────────────
DEFAULT_SOURCE = str(Path(__file__).resolve().parent / "yolo_dataset" / "test")
DEFAULT_OUTPUT = str(Path(__file__).resolve().parent / "runs" / "infer")

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
VIDEO_SUFFIXES = {".mp4", ".avi", ".mov", ".mkv", ".wmv", ".flv", ".m4v", ".ts"}


def parse_args():
    p = argparse.ArgumentParser(
        description="Panda YOLO 统一推理脚本（图片/视频/文件夹/实时检测）",
        formatter_class=argparse.RawTextHelpFormatter,
    )

    # ── 基本参数 ─────────────────────────────────────────────────────────────
    p.add_argument(
        "--mode",
        type=str,
        default="infer",
        choices=["infer", "realtime"],
        help="运行模式 (默认: infer)\n"
        "  infer    - 离线推理，输出图片/视频/文件夹\n"
        "  realtime - 实时检测弹窗，显示 FPS",
    )
    p.add_argument(
        "--model",
        type=str,
        default="yolov8n.pt",
        help="模型路径，可以是:\n"
        "  预训练权重: yolov8n.pt, yolo11n.pt, yolo26n.pt\n"
        "  模型 YAML: yolov8.yaml, yolo11.yaml, yolo26.yaml\n"
        "  自定义 YAML: ./my_model.yaml\n"
        "  checkpoint: runs/.../weights/best.pt",
    )
    p.add_argument(
        "--source",
        type=str,
        default=DEFAULT_SOURCE,
        help="输入源：图片路径 / 视频路径 / 文件夹路径 / 摄像头编号（realtime）",
    )
    p.add_argument(
        "--output",
        type=str,
        default=DEFAULT_OUTPUT,
        help=f"输出路径（文件或文件夹，默认: {DEFAULT_OUTPUT}）",
    )
    p.add_argument(
        "--world",
        action="store_true",
        help="使用 YOLO-World 开放词汇检测模型",
    )

    # ── 推理参数 ─────────────────────────────────────────────────────────────
    infer_g = p.add_argument_group("推理参数")
    infer_g.add_argument("--imgsz", type=int, default=640, help="输入图像尺寸 (默认: 640)")
    infer_g.add_argument("--conf", type=float, default=0.25, help="置信度阈值 (默认: 0.25)")
    infer_g.add_argument("--iou", type=float, default=0.7, help="NMS IoU 阈值 (默认: 0.7)")
    infer_g.add_argument("--max-det", type=int, default=300, help="每张图最大检测数 (默认: 300)")
    infer_g.add_argument("--device", type=str, default=None, help="推理设备: 0, 0,1, cpu")
    infer_g.add_argument("--half", action="store_true", help="使用 FP16 半精度")
    infer_g.add_argument("--line-width", type=int, default=2, help="可视化框线宽 (默认: 2)")
    infer_g.add_argument("--recursive", action="store_true", help="文件夹输入时递归扫描子目录")

    # ── 实时参数 ─────────────────────────────────────────────────────────────
    rt_g = p.add_argument_group("实时检测参数")
    rt_g.add_argument(
        "--window-name",
        type=str,
        default="Panda YOLO Realtime",
        help="实时检测窗口名称",
    )
    rt_g.add_argument(
        "--save-realtime",
        action="store_true",
        help="实时检测时保存渲染后视频到 --output",
    )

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


def is_world_model(model_name: str, world_flag: bool) -> bool:
    """判断是否使用 YOLO-World 模型"""
    if world_flag:
        return True
    return "world" in model_name.lower()


def load_model(model_path: str, world: bool = False):
    """根据模型类型加载 YOLO 或 YOLOWorld"""
    if world:
        print(f"🌍 使用 YOLO-World 模式加载: {model_path}")
        return YOLOWorld(model_path)
    return YOLO(model_path)


def is_image(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_SUFFIXES


def is_video(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_SUFFIXES


def collect_media_files(src_dir: Path, recursive: bool = False) -> List[Path]:
    pattern = "**/*" if recursive else "*"
    files: List[Path] = []
    for p in src_dir.glob(pattern):
        if p.is_file() and (is_image(p) or is_video(p)):
            files.append(p)
    return sorted(files)


def infer_image(model, src_path: Path, out_path: Path, args):
    out_path.parent.mkdir(parents=True, exist_ok=True)

    frame = cv2.imread(str(src_path))
    if frame is None:
        raise RuntimeError(f"读取图片失败: {src_path}")

    results = model.predict(
        source=frame,
        imgsz=args.imgsz,
        conf=args.conf,
        iou=args.iou,
        max_det=args.max_det,
        device=args.device,
        half=args.half,
        verbose=False,
    )
    vis = results[0].plot(line_width=args.line_width)

    ok = cv2.imwrite(str(out_path), vis)
    if not ok:
        raise RuntimeError(f"写入图片失败: {out_path}")

    print(f"🖼️  图片完成: {src_path} -> {out_path}")


def infer_video(model, src_path: Path, out_path: Path, args):
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(src_path))
    if not cap.isOpened():
        raise RuntimeError(f"打开视频失败: {src_path}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 1e-3:
        fps = 25.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    # 统一输出 mp4 编码，避免部分容器/编码组合兼容问题
    if out_path.suffix.lower() != ".mp4":
        out_path = out_path.with_suffix(".mp4")

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(out_path), fourcc, fps, (width, height))
    if not writer.isOpened():
        cap.release()
        raise RuntimeError(f"创建视频写入器失败: {out_path}")

    frame_count = 0
    t0 = time.perf_counter()

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            results = model.predict(
                source=frame,
                imgsz=args.imgsz,
                conf=args.conf,
                iou=args.iou,
                max_det=args.max_det,
                device=args.device,
                half=args.half,
                verbose=False,
            )
            vis = results[0].plot(line_width=args.line_width)
            writer.write(vis)
            frame_count += 1
    finally:
        cap.release()
        writer.release()

    dt = time.perf_counter() - t0
    speed_fps = frame_count / dt if dt > 0 else 0.0
    print(f"🎬 视频完成: {src_path} -> {out_path}  ({frame_count} 帧, {speed_fps:.2f} FPS)")


def realtime_detect(model, args):
    """实时检测：读取视频/摄像头，弹窗显示检测结果与 FPS"""
    src_raw = args.source
    if src_raw.isdigit():
        source = int(src_raw)
    else:
        source = src_raw

    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        raise RuntimeError(f"无法打开实时输入源: {args.source}")

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps_in = cap.get(cv2.CAP_PROP_FPS)
    if fps_in <= 1e-3:
        fps_in = 25.0

    writer = None
    out_path = None
    if args.save_realtime:
        out = Path(args.output)
        if out.suffix.lower() in VIDEO_SUFFIXES:
            out_path = out
        else:
            out.mkdir(parents=True, exist_ok=True)
            stem = Path(str(args.source)).stem if not str(args.source).isdigit() else "camera"
            out_path = out / f"{stem}_realtime.mp4"
        if out_path.suffix.lower() != ".mp4":
            out_path = out_path.with_suffix(".mp4")

        out_path.parent.mkdir(parents=True, exist_ok=True)
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(out_path), fourcc, fps_in, (width, height))
        if not writer.isOpened():
            cap.release()
            raise RuntimeError(f"创建实时输出视频失败: {out_path}")

    print("▶️  实时检测开始，按 q 或 ESC 退出")

    fps_show = 0.0
    last_t = time.perf_counter()

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            results = model.predict(
                source=frame,
                imgsz=args.imgsz,
                conf=args.conf,
                iou=args.iou,
                max_det=args.max_det,
                device=args.device,
                half=args.half,
                verbose=False,
            )
            vis = results[0].plot(line_width=args.line_width)

            now = time.perf_counter()
            dt = now - last_t
            last_t = now
            inst_fps = 1.0 / dt if dt > 0 else 0.0
            fps_show = inst_fps if fps_show == 0 else (0.9 * fps_show + 0.1 * inst_fps)

            cv2.putText(
                vis,
                f"FPS: {fps_show:.2f}",
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.0,
                (0, 255, 0),
                2,
                cv2.LINE_AA,
            )

            cv2.imshow(args.window_name, vis)
            if writer is not None:
                writer.write(vis)

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q") or key == 27:
                break
    finally:
        cap.release()
        if writer is not None:
            writer.release()
        cv2.destroyAllWindows()

    if out_path is not None:
        print(f"💾 实时检测视频已保存: {out_path}")
    print("✅ 实时检测结束")


def run_infer(model, args):
    src = Path(args.source)
    out = Path(args.output)

    if src.is_file():
        if is_image(src):
            if out.suffix.lower() in IMAGE_SUFFIXES:
                out_path = out
            else:
                out.mkdir(parents=True, exist_ok=True)
                out_path = out / src.name
            infer_image(model, src, out_path, args)
            return

        if is_video(src):
            if out.suffix.lower() in VIDEO_SUFFIXES:
                out_path = out
            else:
                out.mkdir(parents=True, exist_ok=True)
                out_path = out / f"{src.stem}_pred.mp4"
            infer_video(model, src, out_path, args)
            return

        raise ValueError(f"不支持的文件类型: {src}")

    if src.is_dir():
        files = collect_media_files(src, recursive=args.recursive)
        if not files:
            raise ValueError(f"目录中未找到图片或视频: {src}")

        out.mkdir(parents=True, exist_ok=True)
        print(f"📁 批量推理文件数: {len(files)}")

        for i, p in enumerate(files, 1):
            rel = p.relative_to(src)
            if is_image(p):
                out_path = out / rel
                infer_image(model, p, out_path, args)
            else:
                out_path = (out / rel).with_suffix(".mp4")
                infer_video(model, p, out_path, args)
            print(f"  进度: {i}/{len(files)}")
        return

    # realtime 模式可支持摄像头编号（如 "0"）或不存在路径时给出明确报错
    if args.mode == "realtime" and args.source.isdigit():
        return

    raise FileNotFoundError(f"输入源不存在: {args.source}")


def main():
    args = parse_args()

    model_path = resolve_model_path(args.model)
    world = is_world_model(args.model, args.world)
    model = load_model(model_path, world=world)

    model_type = "YOLO-World 🌍" if world else "YOLO"
    print("=" * 60)
    print(f"🐼 Panda {model_type} 推理启动")
    print("=" * 60)
    print(f"  模型类型:   {model_type}")
    print(f"  模型:       {model_path}")
    print(f"  模式:       {args.mode}")
    print(f"  输入源:     {args.source}")
    print(f"  输出:       {args.output}")
    print(f"  Conf/IoU:   {args.conf}/{args.iou}")
    print(f"  设备:       {args.device or '自动'}")
    print("=" * 60)

    if args.mode == "infer":
        run_infer(model, args)
    elif args.mode == "realtime":
        realtime_detect(model, args)
    else:
        print(f"❌ 未知模式: {args.mode}")
        sys.exit(1)


if __name__ == "__main__":
    main()
