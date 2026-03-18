#!/usr/bin/env python3
"""
初始化数据库：创建所有表 + 插入默认库存数据
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from services.system_service import initialize_system


def parse_args():
    parser = argparse.ArgumentParser(description="初始化 Panda 项目数据库")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="删除现有表并恢复到初始状态",
    )
    parser.add_argument(
        "--clean-artifacts",
        action="store_true",
        help="同时清空 backend/uploads 和 backend/results 目录",
    )
    return parser.parse_args()


def init(reset=False, clean_artifacts=False):
    action = "重置数据库并恢复初始状态" if reset else "初始化数据库"
    print(f"🐼 {action}...")

    result = initialize_system(
        reset=reset,
        clean_artifacts=clean_artifacts,
    )

    if reset:
        print("✅ 数据表已重建")
    else:
        print("✅ 数据表创建完成")

    print(f"✅ 默认库存初始化完成，共写入 {result['inventory_seeded']} 条默认库存")

    if clean_artifacts:
        print(
            "✅ 已清理生成文件："
            f"uploads={result['uploads_removed']} 项，"
            f"results={result['results_removed']} 项"
        )


if __name__ == "__main__":
    args = parse_args()
    init(reset=args.reset, clean_artifacts=args.clean_artifacts)
