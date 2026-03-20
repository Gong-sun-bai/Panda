#!/usr/bin/env python3
"""
Loop a local video source into a virtual USB camera device.

Supported input sources:
  1. Single video file: loop forever.
  2. Directory of videos: play one clip at a time until the end, then pick the
     next clip sequentially or randomly until the script is stopped.

Usage:
    # 先创建虚拟摄像头设备（只需执行一次，重启后失效）：
    sudo modprobe -r v4l2loopback
    sudo modprobe v4l2loopback video_nr=1 card_label='Panda Virtual Camera'

    # 单视频循环
    python3 scripts/fake_usb_camera.py ./video/bamboo_day.mp4

    # 文件夹顺序轮播
    python3 scripts/fake_usb_camera.py ./video --playlist-mode sequential

    # 文件夹随机轮播，给部分视频指定更高概率
    python3 scripts/fake_usb_camera.py ./video --playlist-mode random \
      --weights "sit1.mp4=30,sit2.mp4=30,sit3.mp4=30" 
"""

import argparse
import random
import signal
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List

VIDEO_SUFFIXES = {".mp4", ".avi", ".mov", ".mkv", ".wmv", ".flv", ".m4v", ".webm"}


def default_modprobe_command():
    return "sudo modprobe v4l2loopback video_nr=1 card_label='Panda Virtual Camera'"


def reload_modprobe_commands():
    return (
        "sudo modprobe -r v4l2loopback\n"
        f"{default_modprobe_command()}"
    )


@dataclass
class Playlist:
    files: List[Path]
    mode: str
    weights: List[float]
    rng: random.Random
    index: int = 0

    def next_video(self) -> Path:
        if len(self.files) == 1:
            return self.files[0]
        if self.mode == "random":
            return self.rng.choices(self.files, weights=self.weights, k=1)[0]

        video = self.files[self.index]
        self.index = (self.index + 1) % len(self.files)
        return video


def parse_args():
    parser = argparse.ArgumentParser(description="将视频源循环推送到虚拟 USB 摄像头")
    parser.add_argument("source_path", help="输入源路径，可为单个视频文件或视频文件夹")
    parser.add_argument(
        "--device",
        default="/dev/video1",
        help="虚拟摄像头设备，默认 /dev/video1",
    )
    parser.add_argument(
        "--playlist-mode",
        choices=["sequential", "random"],
        default="sequential",
        help="输入源为文件夹时的视频选取方式，默认 sequential",
    )
    parser.add_argument(
        "--weights",
        default="",
        help=(
            "随机模式下为部分视频指定权重或百分比，格式示例："
            '"bamboo_day.mp4=60,shoot_day_out.mp4=25"'
        ),
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="随机模式随机种子，默认不固定",
    )
    parser.add_argument(
        "--fps",
        type=float,
        default=0,
        help="输出帧率，默认跟随首个成功打开的视频，读不到时回退到 25",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=0,
        help="输出宽度，默认跟随首个成功打开的视频",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=0,
        help="输出高度，默认跟随首个成功打开的视频",
    )
    return parser.parse_args()


def is_video_file(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in VIDEO_SUFFIXES


def collect_video_files(source_path: Path) -> List[Path]:
    if source_path.is_file():
        if not is_video_file(source_path):
            raise RuntimeError(f"输入文件不是支持的视频格式: {source_path}")
        return [source_path]

    if source_path.is_dir():
        files = sorted([path for path in source_path.iterdir() if is_video_file(path)])
        if not files:
            raise RuntimeError(f"文件夹中未找到可播放视频: {source_path}")
        return files

    raise FileNotFoundError(f"输入源不存在: {source_path}")


def parse_weight_map(weight_text: str, video_files: List[Path]) -> List[float]:
    if not weight_text:
        return [1.0] * len(video_files)

    name_to_index = {}
    for idx, path in enumerate(video_files):
        name_to_index[path.name] = idx
        name_to_index[path.stem] = idx
        name_to_index[str(path)] = idx

    weights = [None] * len(video_files)
    specified_total = 0.0

    for item in weight_text.split(","):
        rule = item.strip()
        if not rule:
            continue
        if "=" not in rule:
            raise RuntimeError(f"权重规则格式错误: {rule}")

        raw_name, raw_weight = rule.split("=", 1)
        name = raw_name.strip()
        try:
            weight = float(raw_weight.strip())
        except ValueError as exc:
            raise RuntimeError(f"权重不是数字: {rule}") from exc

        if weight < 0:
            raise RuntimeError(f"权重不能为负数: {rule}")
        if name not in name_to_index:
            raise RuntimeError(f"权重规则中的视频不存在: {name}")

        index = name_to_index[name]
        if weights[index] is not None:
            raise RuntimeError(f"重复指定了视频权重: {name}")

        weights[index] = weight
        specified_total += weight

    unspecified_indexes = [idx for idx, weight in enumerate(weights) if weight is None]
    if unspecified_indexes:
        if specified_total > 100:
            raise RuntimeError("当只给部分视频指定百分比时，已分配概率总和不能超过 100")
        remaining = max(100.0 - specified_total, 0.0)
        fill_weight = remaining / len(unspecified_indexes) if unspecified_indexes else 0.0
        for idx in unspecified_indexes:
            weights[idx] = fill_weight if fill_weight > 0 else 1.0
    elif specified_total <= 0:
        raise RuntimeError("随机权重总和必须大于 0")

    return [float(weight) for weight in weights]


def build_playlist(source_path: Path, mode: str, weight_text: str, seed=None) -> Playlist:
    files = collect_video_files(source_path)
    weights = parse_weight_map(weight_text, files) if mode == "random" else [1.0] * len(files)
    return Playlist(
        files=files,
        mode=mode,
        weights=weights,
        rng=random.Random(seed),
    )


def ensure_runtime(source_path: Path, device_path: Path):
    collect_video_files(source_path)
    if not device_path.exists():
        raise RuntimeError(
            f"未找到虚拟摄像头设备: {device_path}\n"
            "请先在另一个终端执行：\n"
            f"{default_modprobe_command()}"
        )

    try:
        import cv2  # noqa: F401
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "当前 Python 环境缺少 cv2，请先安装：\n"
            "python3 -m pip install --user opencv-python\n"
            "然后重新执行：\n"
            "python3 scripts/fake_usb_camera.py <输入源路径>"
        ) from exc

    try:
        import pyvirtualcam  # noqa: F401
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "当前 Python 环境缺少 pyvirtualcam，请先安装：\n"
            "python3 -m pip install --user pyvirtualcam"
        ) from exc


def resolve_video_properties(cap, args):
    import cv2

    src_fps = cap.get(cv2.CAP_PROP_FPS)
    src_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    src_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

    fps = args.fps if args.fps > 0 else (src_fps if src_fps > 1e-3 else 25.0)
    width = args.width if args.width > 0 else src_width
    height = args.height if args.height > 0 else src_height

    if width <= 0 or height <= 0:
        raise RuntimeError("无法读取输入视频分辨率，请手动传入 --width 和 --height")

    return width, height, fps


def open_virtual_camera(pyvirtualcam, width: int, height: int, fps: float, device_path: Path):
    try:
        return pyvirtualcam.Camera(
            width=width,
            height=height,
            fps=fps,
            fmt=pyvirtualcam.PixelFormat.BGR,
            device=str(device_path),
        )
    except RuntimeError as exc:
        message = str(exc)
        if "not a video output device" in message:
            raise RuntimeError(
                f"{device_path} 当前不是可写的视频输出设备。\n"
                "通常是因为 v4l2loopback 被用 exclusive_caps=1 加载过，"
                "或者设备还停留在采集模式。\n"
                "本项目的后端读取链路不需要 exclusive_caps=1，请在另一个终端执行：\n"
                f"{reload_modprobe_commands()}\n"
                "然后重新运行本脚本。"
            ) from exc
        raise


def open_next_capture(cv2, playlist: Playlist):
    attempts = max(len(playlist.files), 1)
    failures = []
    for _ in range(attempts):
        video_path = playlist.next_video()
        cap = cv2.VideoCapture(str(video_path))
        if cap.isOpened():
            return video_path, cap
        cap.release()
        failures.append(video_path.name)
        print(f"WARN: 无法打开视频，已跳过: {video_path}")

    raise RuntimeError(
        "没有可用的视频文件可播放，最近尝试失败的文件为: "
        + ", ".join(failures)
    )


def describe_source(source_path: Path, playlist: Playlist):
    if source_path.is_file():
        return f"单视频循环: {source_path}"
    if playlist.mode == "random":
        return f"文件夹随机轮播: {source_path}"
    return f"文件夹顺序轮播: {source_path}"


def print_playlist_header(source_path: Path, playlist: Playlist):
    print(f"  输入源: {describe_source(source_path, playlist)}")
    if source_path.is_dir():
        print(f"  视频数量: {len(playlist.files)}")
        if playlist.mode == "random":
            weight_text = ", ".join(
                f"{path.name}={weight:g}"
                for path, weight in zip(playlist.files, playlist.weights)
            )
            print(f"  随机权重: {weight_text}")


def main():
    args = parse_args()
    source_path = Path(args.source_path).expanduser().resolve()
    device_path = Path(args.device)

    try:
        ensure_runtime(source_path, device_path)
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1

    import cv2
    import pyvirtualcam

    try:
        playlist = build_playlist(
            source_path=source_path,
            mode=args.playlist_mode,
            weight_text=args.weights,
            seed=args.seed,
        )
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1

    try:
        current_video, cap = open_next_capture(cv2, playlist)
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1

    try:
        width, height, fps = resolve_video_properties(cap, args)
    except Exception as exc:
        cap.release()
        print(f"ERROR: {exc}")
        return 1

    stop_flag = {"value": False}

    def handle_signal(signum, frame):
        del signum, frame
        stop_flag["value"] = True

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    camera = None
    try:
        camera = open_virtual_camera(pyvirtualcam, width, height, fps, device_path)
        with camera:
            print("虚拟 USB 视频信号已启动")
            print_playlist_header(source_path, playlist)
            print(f"  输出设备: {device_path}")
            print(f"  输出分辨率: {width}x{height}")
            print(f"  输出帧率: {fps:.2f}")
            print("  OpenCV 摄像头编号应为: 1")
            print("  停止方式: Ctrl+C")
            print(f"  当前片段: {current_video.name}")

            while not stop_flag["value"]:
                ok, frame = cap.read()
                if not ok:
                    cap.release()
                    if stop_flag["value"]:
                        break
                    current_video, cap = open_next_capture(cv2, playlist)
                    print(f"  切换片段: {current_video.name}")
                    continue

                if frame.shape[1] != width or frame.shape[0] != height:
                    frame = cv2.resize(frame, (width, height))

                camera.send(frame)
                camera.sleep_until_next_frame()
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1
    finally:
        cap.release()
        if camera is not None:
            print("\n虚拟 USB 视频信号已停止")

    return 0


if __name__ == "__main__":
    sys.exit(main())
