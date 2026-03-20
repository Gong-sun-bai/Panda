#!/usr/bin/env python3
"""
使用 OpenCV 裁切多个视频片段并拼接成一个测试视频。

这个脚本用于替代原先依赖 moviepy 的实现，不需要额外安装重型视频编辑包。

支持两种用法：
1. 不传参数，直接使用脚本底部的默认示例配置。
2. 通过命令行多次传入 --clip，自定义要裁切的片段。

示例：
    python scripts/video_cut.py

    python scripts/video_cut.py \
      --clip "/home/troy/workspace/Panda/video/bamboo_day.mp4:15:20" \
      --clip "/home/troy/workspace/Panda/video/shoot_day_out.mp4:0:20" \
      --output /home/troy/workspace/Panda/video/custom_cut.mp4
"""

import argparse
import sys
from pathlib import Path

VIDEO_WRITER_FORMATS = [
    {"fourcc": "avc1", "suffix": ".mp4"},
    {"fourcc": "mp4v", "suffix": ".mp4"},
    {"fourcc": "VP80", "suffix": ".webm"},
]

DEFAULT_VIDEO_CONFIGS = [
    {"path": "/home/troy/workspace/Panda/video/bamboo_day.mp4", "start": 15, "duration": 20},
    {"path": "/home/troy/workspace/Panda/video/carot_day_out.mp4", "start": 0, "duration": 20},
    {"path": "/home/troy/workspace/Panda/video/shoot_day_out.mp4", "start": 0, "duration": 20},
    {"path": "/home/troy/workspace/Panda/video/leaves_day_out2.mp4", "start": 30, "duration": 20},
    {"path": "/home/troy/workspace/Panda/video/bamboo_night.mp4", "start": 35, "duration": 20},
    {"path": "/home/troy/workspace/Panda/video/leaves_night2.mp4", "start": 10, "duration": 20},
]


def parse_args():
    parser = argparse.ArgumentParser(description="裁切并拼接多个测试视频片段")
    parser.add_argument(
        "--clip",
        action="append",
        default=[],
        help=(
            "单个片段配置，格式为 视频路径:开始秒数:持续秒数。"
            '示例：--clip "/path/demo.mp4:10:5"'
        ),
    )
    parser.add_argument(
        "--output",
        default="all_food_cut1.mp4",
        help="输出视频路径，默认 all_food_cut.mp4",
    )
    parser.add_argument(
        "--fps",
        type=float,
        default=0,
        help="输出帧率，默认沿用第一个有效片段的视频帧率",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=0,
        help="输出宽度，默认沿用第一个有效片段的视频宽度",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=0,
        help="输出高度，默认沿用第一个有效片段的视频高度",
    )
    return parser.parse_args()


def parse_clip_rule(rule: str) -> dict:
    parts = rule.rsplit(":", 2)
    if len(parts) != 3:
        raise RuntimeError(f"片段格式错误: {rule}")

    raw_path, raw_start, raw_duration = parts
    try:
        start = float(raw_start)
        duration = float(raw_duration)
    except ValueError as exc:
        raise RuntimeError(f"开始时间或持续时间不是数字: {rule}") from exc

    if start < 0 or duration <= 0:
        raise RuntimeError(f"开始时间必须 >= 0 且持续时间必须 > 0: {rule}")

    return {
        "path": str(Path(raw_path).expanduser().resolve()),
        "start": start,
        "duration": duration,
    }


def build_video_configs(args) -> list:
    if args.clip:
        return [parse_clip_rule(rule) for rule in args.clip]
    return list(DEFAULT_VIDEO_CONFIGS)


def create_writer(cv2, output_path: Path, fps: float, width: int, height: int):
    if output_path.suffix.lower() == ".webm":
        candidates = [item for item in VIDEO_WRITER_FORMATS if item["suffix"] == ".webm"]
    elif output_path.suffix.lower() == ".mp4":
        candidates = [item for item in VIDEO_WRITER_FORMATS if item["suffix"] == ".mp4"]
    else:
        candidates = VIDEO_WRITER_FORMATS

    for item in candidates:
        actual_output = output_path.with_suffix(item["suffix"])
        writer = cv2.VideoWriter(
            str(actual_output),
            cv2.VideoWriter_fourcc(*item["fourcc"]),
            fps,
            (width, height),
        )
        if writer.isOpened():
            return writer, actual_output
        writer.release()
        if actual_output.exists():
            actual_output.unlink()

    raise RuntimeError("无法创建输出视频，请检查 OpenCV 编码支持")


def probe_video_segment(cv2, config: dict) -> dict:
    video_path = Path(config["path"]).expanduser().resolve()
    if not video_path.exists():
        raise FileNotFoundError(f"视频不存在: {video_path}")

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"无法打开视频: {video_path}")

    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        if fps <= 1e-3:
            fps = 25.0

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if width <= 0 or height <= 0 or total_frames <= 0:
            raise RuntimeError(f"无法读取视频信息: {video_path}")

        start_frame = max(int(round(config["start"] * fps)), 0)
        end_frame = min(int(round((config["start"] + config["duration"]) * fps)), total_frames)
        if end_frame <= start_frame:
            raise RuntimeError(
                f"裁切区间无有效帧: {video_path} start={config['start']} duration={config['duration']}"
            )

        return {
            "path": video_path,
            "fps": fps,
            "width": width,
            "height": height,
            "start_frame": start_frame,
            "end_frame": end_frame,
            "frame_count": end_frame - start_frame,
            "start": config["start"],
            "duration": config["duration"],
        }
    finally:
        cap.release()


def write_segment(cv2, writer, segment: dict, output_size: tuple):
    cap = cv2.VideoCapture(str(segment["path"]))
    if not cap.isOpened():
        raise RuntimeError(f"无法重新打开视频: {segment['path']}")

    written_frames = 0
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, segment["start_frame"])
        target_width, target_height = output_size

        for _ in range(segment["start_frame"], segment["end_frame"]):
            ok, frame = cap.read()
            if not ok:
                break

            if frame.shape[1] != target_width or frame.shape[0] != target_height:
                frame = cv2.resize(frame, (target_width, target_height))

            writer.write(frame)
            written_frames += 1
    finally:
        cap.release()

    return written_frames


def create_concatenated_video(
    video_configs,
    output_filename="output_video.mp4",
    output_fps=0,
    output_width=0,
    output_height=0,
):
    import cv2

    if not video_configs:
        raise RuntimeError("没有可处理的视频配置")

    segments = [probe_video_segment(cv2, config) for config in video_configs]
    first = segments[0]

    fps = output_fps if output_fps > 0 else first["fps"]
    width = output_width if output_width > 0 else first["width"]
    height = output_height if output_height > 0 else first["height"]

    output_path = Path(output_filename).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    writer, actual_output = create_writer(cv2, output_path, fps, width, height)
    total_written = 0

    try:
        print("开始生成测试视频...")
        print(f"输出路径: {actual_output}")
        print(f"输出分辨率: {width}x{height}")
        print(f"输出帧率: {fps:.2f}")

        for index, segment in enumerate(segments, start=1):
            print(
                f"[{index}/{len(segments)}] 裁切片段: {segment['path'].name} "
                f"start={segment['start']}s duration={segment['duration']}s"
            )
            written = write_segment(cv2, writer, segment, (width, height))
            total_written += written
            print(f"  已写入 {written} 帧")
    finally:
        writer.release()

    print(f"成功！合成后的视频已保存为: {actual_output}")
    print(f"总写入帧数: {total_written}")
    return str(actual_output)


def main():
    args = parse_args()
    try:
        configs = build_video_configs(args)
        create_concatenated_video(
            video_configs=configs,
            output_filename=args.output,
            output_fps=args.fps,
            output_width=args.width,
            output_height=args.height,
        )
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
