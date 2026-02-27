1. 克隆仓库
从 Ultralytics 官方 GitHub 克隆即可：
git clone https://github.com/ultralytics/ultralytics.git
cd ultralytics
pip install -e ".[dev]" -i https://pypi.tuna.tsinghua.edu.cn/simple
yolo checks
2. 训练
yolo detect train data=/home/bai/demo/Panda/yolo_dataset/data.yaml model=yolov8n.pt imgsz=640 epochs=50 batch=16

# 快速使用
python train.py --model yolov8n.pt --epochs 100 --batch 16
python train.py --model yolo11n.pt --epochs 100 --name yolo11_exp
python train.py --model yolo26n.pt --epochs 100 --name yolo26_exp
python train.py --model yolov13n.pt --epochs 100 --name yolo13_exp
# YOLO-World 微调对比实验 (数据集不需要额外处理，直接用现有的)
python train.py --world --model yolov8s-worldv2.pt --epochs 100 --name world_v2s
python train.py --world --model yolov8m-worldv2.pt --epochs 100 --name world_v2m --batch 64
python train.py --world --model yolov8l-worldv2.pt --epochs 100 --name world_v2l
# 其实写 --world 或不写都行，模型名包含 world 会自动识别:
python train.py --model yolov8s-worldv2.pt --epochs 10 --name world_test
