#!/usr/bin/env python3
"""
Loop a local video file into a virtual USB camera device.

Usage:
    # 先创建虚拟摄像头设备（只需执行一次，重启后失效）：
    sudo modprobe -r v4l2loopback
    sudo modprobe v4l2loopback video_nr=1 card_label='Panda Virtual Camera'
    # 再运行本脚本推送视频（可多次执行，参数可调）：
    conda run -n yolo python /home/troy/workspace/Panda/scripts/fake_usb_camera.py /home/troy/workspace/Panda/video/leaves_day_out2.mp4

Prerequisites:
  - v4l2loopback has created /dev/video1
  - pyvirtualcam and opencv-python are installed in the Python environment
"""

import argparse
import signal
import sys
from pathlib import Path


def default_modprobe_command():
    return "sudo modprobe v4l2loopback video_nr=1 card_label='Panda Virtual Camera'"


def reload_modprobe_commands():
    return (
        "sudo modprobe -r v4l2loopback\n"
        f"{default_modprobe_command()}"
    )


def parse_args():
    parser = argparse.ArgumentParser(description="将视频循环推送到虚拟 USB 摄像头")
    parser.add_argument("video_path", help="输入视频路径")
    parser.add_argument(
        "--device",
        default="/dev/video1",
        help="虚拟摄像头设备，默认 /dev/video1",
    )
    parser.add_argument(
        "--fps",
        type=float,
        default=0,
        help="输出帧率，默认跟随输入视频，读不到时回退到 25",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=0,
        help="输出宽度，默认跟随输入视频",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=0,
        help="输出高度，默认跟随输入视频",
    )
    return parser.parse_args()


def ensure_runtime(video_path: Path, device_path: Path):
    if not video_path.exists():
        raise FileNotFoundError(f"视频文件不存在: {video_path}")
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
            "当前 Python 环境缺少 cv2，请使用 yolo 环境运行：\n"
            "conda run -n yolo python scripts/fake_usb_camera.py <视频路径>"
        ) from exc

    try:
        import pyvirtualcam  # noqa: F401
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "当前 Python 环境缺少 pyvirtualcam，请先安装：\n"
            "conda run -n yolo pip install pyvirtualcam"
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


def reset_video(cap):
    import cv2

    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)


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


def main():
    args = parse_args()
    video_path = Path(args.video_path).expanduser().resolve()
    device_path = Path(args.device)

    try:
        ensure_runtime(video_path, device_path)
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1

    import cv2
    import pyvirtualcam

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        print(f"ERROR: 无法打开输入视频: {video_path}")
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
            print(f"  输入视频: {video_path}")
            print(f"  输出设备: {device_path}")
            print(f"  输出分辨率: {width}x{height}")
            print(f"  输出帧率: {fps:.2f}")
            print("  OpenCV 摄像头编号应为: 1")
            print("  停止方式: Ctrl+C")

            while not stop_flag["value"]:
                ok, frame = cap.read()
                if not ok:
                    reset_video(cap)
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
