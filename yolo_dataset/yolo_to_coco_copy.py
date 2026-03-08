#!/usr/bin/env python3
"""YOLO -> COCO converter (copies images)."""

from __future__ import annotations

import argparse
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import yaml
from PIL import Image


IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}


@dataclass(frozen=True)
class SplitSpec:
    name: str
    yolo_images_dir: Path
    yolo_labels_dir: Path
    coco_images_dir: Path
    coco_instances_json: Path


def _iter_images(images_dir: Path) -> List[Path]:
    if not images_dir.exists():
        return []
    out: List[Path] = []
    for p in images_dir.iterdir():
        if p.is_file() and p.suffix.lower() in IMG_EXTS:
            out.append(p)
    out.sort(key=lambda x: x.name)
    return out


def _load_class_names(yolo_root: Path) -> List[str]:
    data_yaml = yolo_root / "data.yaml"
    if data_yaml.exists():
        with data_yaml.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        names = data.get("names")
        if isinstance(names, dict):
            pairs: List[Tuple[int, str]] = []
            for k, v in names.items():
                try:
                    idx = int(k)
                except Exception:
                    continue
                if isinstance(v, str):
                    pairs.append((idx, v))
            pairs.sort(key=lambda t: t[0])
            if (
                pairs
                and pairs[0][0] == 0
                and all(pairs[i][0] == i for i in range(len(pairs)))
            ):
                return [n for _, n in pairs]

        if isinstance(names, list) and all(isinstance(x, str) for x in names):
            return list(names)

    classes_txt = yolo_root / "classes.txt"
    if classes_txt.exists():
        lines = [
            ln.strip()
            for ln in classes_txt.read_text("utf-8", errors="replace").splitlines()
        ]
        return [ln for ln in lines if ln]

    raise FileNotFoundError(f"No class names found in {data_yaml} or {classes_txt}")


def _yolo_to_coco_bbox(
    xc_n: float,
    yc_n: float,
    w_n: float,
    h_n: float,
    img_w: int,
    img_h: int,
) -> Optional[Tuple[float, float, float, float]]:
    xc = xc_n * img_w
    yc = yc_n * img_h
    bw = w_n * img_w
    bh = h_n * img_h

    x0 = xc - bw / 2.0
    y0 = yc - bh / 2.0
    x1 = xc + bw / 2.0
    y1 = yc + bh / 2.0

    x0 = max(0.0, min(float(img_w), x0))
    y0 = max(0.0, min(float(img_h), y0))
    x1 = max(0.0, min(float(img_w), x1))
    y1 = max(0.0, min(float(img_h), y1))

    w = x1 - x0
    h = y1 - y0
    if w <= 0.0 or h <= 0.0:
        return None
    return (x0, y0, w, h)


def _parse_yolo_label_lines(
    label_path: Path,
) -> List[Tuple[int, float, float, float, float]]:
    if not label_path.exists():
        return []
    lines = label_path.read_text("utf-8", errors="replace").splitlines()
    out: List[Tuple[int, float, float, float, float]] = []
    for ln in lines:
        ln = ln.strip()
        if not ln:
            continue
        parts = ln.split()
        if len(parts) < 5:
            continue
        try:
            cls = int(parts[0])
            xc = float(parts[1])
            yc = float(parts[2])
            w = float(parts[3])
            h = float(parts[4])
        except Exception:
            continue
        out.append((cls, xc, yc, w, h))
    return out


def _write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    tmp.replace(path)


def _copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def convert_split(
    spec: SplitSpec,
    class_names: Sequence[str],
    image_id_start: int,
    ann_id_start: int,
    category_id_offset: int,
    copy_images: bool,
) -> Tuple[dict, int, int, Dict[int, int]]:
    images = []
    annotations = []
    per_class_counts: Dict[int, int] = {i: 0 for i in range(len(class_names))}

    image_id = image_id_start
    ann_id = ann_id_start

    img_paths = _iter_images(spec.yolo_images_dir)
    for img_path in img_paths:
        with Image.open(img_path) as im:
            w, h = im.size

        out_img_path = spec.coco_images_dir / img_path.name
        if copy_images:
            _copy_file(img_path, out_img_path)

        images.append(
            {
                "id": image_id,
                "file_name": img_path.name,
                "width": int(w),
                "height": int(h),
            }
        )

        label_path = spec.yolo_labels_dir / f"{img_path.stem}.txt"
        yolo_rows = _parse_yolo_label_lines(label_path)
        for cls, xc, yc, bw, bh in yolo_rows:
            if cls < 0 or cls >= len(class_names):
                continue
            bbox = _yolo_to_coco_bbox(xc, yc, bw, bh, int(w), int(h))
            if bbox is None:
                continue
            x0, y0, bw_px, bh_px = bbox
            annotations.append(
                {
                    "id": ann_id,
                    "image_id": image_id,
                    "category_id": int(cls) + category_id_offset,
                    "bbox": [x0, y0, bw_px, bh_px],
                    "area": float(bw_px * bh_px),
                    "iscrowd": 0,
                    "segmentation": [],
                }
            )
            per_class_counts[cls] += 1
            ann_id += 1

        image_id += 1

    categories = [
        {"id": i + category_id_offset, "name": name, "supercategory": ""}
        for i, name in enumerate(class_names)
    ]

    coco = {
        "info": {"description": f"Converted from YOLO: {spec.name}"},
        "licenses": [],
        "images": images,
        "annotations": annotations,
        "categories": categories,
    }

    return coco, image_id, ann_id, per_class_counts


def _load_diffdet_template(path: Path) -> str:
    return path.read_text("utf-8", errors="replace")


def _write_diffdet_dataset_yaml(
    template_text: str,
    out_path: Path,
    train_name: str,
    val_name: str,
    num_classes: int,
) -> None:
    lines = template_text.splitlines(True)
    out_lines: List[str] = []
    for ln in lines:
        stripped = ln.lstrip()
        if stripped.startswith("NUM_CLASSES:"):
            indent = ln[: len(ln) - len(stripped)]
            out_lines.append(f"{indent}NUM_CLASSES: {num_classes}\n")
            continue

        if stripped.startswith("TRAIN:") and "DATASETS" in "".join(out_lines[-3:]):
            indent = ln[: len(ln) - len(stripped)]
            out_lines.append(f'{indent}TRAIN: ("{train_name}",)\n')
            continue

        if stripped.startswith("TEST:") and "DATASETS" in "".join(out_lines[-3:]):
            indent = ln[: len(ln) - len(stripped)]
            out_lines.append(f'{indent}TEST: ("{val_name}",)\n')
            continue

        out_lines.append(ln)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("".join(out_lines), encoding="utf-8")


def build_split_specs(yolo_root: Path, out_root: Path) -> List[SplitSpec]:
    ann_dir = out_root / "annotations"
    return [
        SplitSpec(
            name="train",
            yolo_images_dir=yolo_root / "train" / "images",
            yolo_labels_dir=yolo_root / "train" / "labels",
            coco_images_dir=out_root / "train2017",
            coco_instances_json=ann_dir / "instances_train2017.json",
        ),
        SplitSpec(
            name="val",
            yolo_images_dir=yolo_root / "val" / "images",
            yolo_labels_dir=yolo_root / "val" / "labels",
            coco_images_dir=out_root / "val2017",
            coco_instances_json=ann_dir / "instances_val2017.json",
        ),
        SplitSpec(
            name="test",
            yolo_images_dir=yolo_root / "test" / "images",
            yolo_labels_dir=yolo_root / "test" / "labels",
            coco_images_dir=out_root / "test2017",
            coco_instances_json=ann_dir / "instances_test2017.json",
        ),
    ]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--yolo-root", type=str, default=str(Path.cwd()), help="YOLO dataset root"
    )
    ap.add_argument(
        "--out-root",
        type=str,
        default="",
        help="Output COCO dataset root (default: sibling '<yolo-root>_coco')",
    )
    ap.add_argument(
        "--copy-images", action="store_true", help="Copy images into COCO folders"
    )
    ap.add_argument(
        "--category-id-offset",
        type=int,
        default=1,
        help="COCO category_id offset (default: 1 => COCO 1-based ids)",
    )
    ap.add_argument(
        "--diffdet-template",
        type=str,
        default="/home/bai/demo/DiffusionDet/configs/diffdet.SAR_coco.res50.yaml",
        help="DiffusionDet config template YAML",
    )
    ap.add_argument(
        "--diffdet-out-yaml",
        type=str,
        default="",
        help="Write a dataset config YAML (default: <out-root>/data.yaml)",
    )
    ap.add_argument(
        "--train-dataset-name",
        type=str,
        default="panda_yolo_train",
        help="DatasetCatalog name for training",
    )
    ap.add_argument(
        "--val-dataset-name",
        type=str,
        default="panda_yolo_val",
        help="DatasetCatalog name for validation",
    )

    args = ap.parse_args()

    yolo_root = Path(args.yolo_root).resolve()
    out_root = (
        Path(args.out_root).resolve()
        if args.out_root
        else Path(str(yolo_root) + "_coco")
    )

    class_names = _load_class_names(yolo_root)
    specs = build_split_specs(yolo_root, out_root)

    image_id = 1
    ann_id = 1
    overall_per_class = {i: 0 for i in range(len(class_names))}
    for spec in specs:
        coco, image_id, ann_id, per_class = convert_split(
            spec=spec,
            class_names=class_names,
            image_id_start=image_id,
            ann_id_start=ann_id,
            category_id_offset=int(args.category_id_offset),
            copy_images=bool(args.copy_images),
        )
        _write_json(spec.coco_instances_json, coco)
        for k, v in per_class.items():
            overall_per_class[k] += v

    template_path = Path(args.diffdet_template)
    if template_path.exists():
        template_text = _load_diffdet_template(template_path)
        out_yaml = (
            Path(args.diffdet_out_yaml)
            if args.diffdet_out_yaml
            else (out_root / "data.yaml")
        )
        _write_diffdet_dataset_yaml(
            template_text=template_text,
            out_path=out_yaml,
            train_name=str(args.train_dataset_name),
            val_name=str(args.val_dataset_name),
            num_classes=len(class_names),
        )

    print(f"YOLO root: {yolo_root}")
    print(f"COCO out:  {out_root}")
    print(f"Classes ({len(class_names)}): {class_names}")
    total_anns = sum(overall_per_class.values())
    print(f"Total annotations: {total_anns}")
    for i, name in enumerate(class_names):
        print(f"  - {i}: {name}: {overall_per_class[i]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
