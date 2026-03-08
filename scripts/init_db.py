#!/usr/bin/env python3
"""
初始化数据库：创建所有表 + 插入默认库存数据
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from database import engine, Base, SessionLocal
import models  # noqa
from models.inventory import Inventory
from config import FOOD_CLASSES


def init():
    print("🐼 初始化数据库...")
    Base.metadata.create_all(bind=engine)
    print("✅ 数据表创建完成")

    # 插入默认库存
    db = SessionLocal()
    try:
        for food in FOOD_CLASSES:
            existing = db.query(Inventory).filter(Inventory.food_class == food).first()
            if not existing:
                db.add(
                    Inventory(
                        food_class=food, current_stock_kg=100, low_threshold_kg=20
                    )
                )
                print(f"  📦 初始化库存: {food} = 100 kg")
        db.commit()
        print("✅ 默认数据初始化完成")
    finally:
        db.close()


if __name__ == "__main__":
    init()
