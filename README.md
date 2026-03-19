# Panda_food_sort_system(v0.2.0)

Panda_food_sort_system 是一个面向熊猫饲喂场景的食物分类检测与进食时长统计系统。项目最早从 YOLO 算法实验起步，随后按照 `docs/main_plan.md` 逐步扩展成前后端分离的业务系统，目前主开发线位于 `system_update_troy`，重点放在 Troy 本机部署、功能完善和长期运行稳定性优化上。系统默认仍以标准 `yolo26n` 方案作为检测模型，算法改进历史保留在 `docs/Algorithm_improve/` 目录中。

## 当前已经实现的能力

- 账号登录与基础仪表盘。
- 实时监控检测，支持本地视频与 USB 摄像头输入，摄像头模式下后台检测可持续运行，不受页面关闭影响。
- 视频上传检测，支持任务进度轮询、结果视频预览和结果摘要展示。
- 进食历史查询、周报和月报统计，以及 PDF 预览与导出。
- 进料记录、库存联动、按日期检索和基础预警。
- 系统初始化与恢复初始状态。
- 虚拟摄像头测试脚本，可把本地视频循环推到 `/dev/video1` 做实时监控回归测试。

## 技术架构

- 算法层：基于 vendored `ultralytics/` 运行 YOLO 系列模型，训练入口是 `train.py`，命令行推理入口是 `infer.py`。
- 后端：FastAPI + SQLAlchemy + MySQL，按 `routers + services + models` 分层组织，核心逻辑集中在 `backend/services/`。
- 前端：Vue 3 + Vite + Element Plus，页面在 `frontend/src/views/`，接口封装在 `frontend/src/api/`。
- 数据层：MySQL 保存视频任务、检测记录、进食会话、进料记录、库存和预警信息。

## 当前默认模型与算法策略

系统默认模型路径是 `runs/yolo26n_exp/weights/best.pt`。算法研发阶段做过 P2 分支、CBAM 注意力和定向调参等尝试，但当前系统版本仍优先使用标准 `yolo26n`，原因是它在复现成本、稳定性和系统落地之间更平衡。实时监控与视频上传检测都会先做 YOLO 原始检测，再由 `backend/services/feeding_tracker.py` 用滑窗稳定进食状态，因此当前展示给用户的“正在吃什么”和“已经吃了多久”并不是单帧结果，而是时间窗口内的稳定判断。

## 目录结构

```text
Panda/
├── backend/                      # FastAPI 后端
│   ├── main.py                   # 应用入口、生命周期、路由挂载
│   ├── config.py                 # 配置中心
│   ├── database.py               # SQLAlchemy 引擎与会话
│   ├── models/                   # ORM 模型
│   ├── routers/                  # API 路由
│   └── services/                 # 业务逻辑与算法封装
├── frontend/                     # Vue 3 前端
│   └── src/
│       ├── api/                  # 接口封装
│       ├── router/               # 路由配置
│       └── views/                # 页面视图
├── scripts/                      # 初始化、启动、测试脚本
├── docs/                         # 设计、版本、部署与调试文档
├── runs/                         # 训练结果与默认权重
├── ultralytics/                  # vendored YOLO 框架
├── yolo_dataset/                 # 数据集配置与索引
├── train.py                      # 统一训练入口
└── infer.py                      # 统一推理入口
```

## 快速启动

### 1. 环境准备

建议使用 Python 3.10 和 MySQL 8。本地复现细节可参考 `docs/本地复现记录-2026-03-17.md`。如果要在 Troy 机器上对齐环境，可以参考仓库里的 `environment_yolo.yml`，但注意其中保留了旧机器的 `prefix`，不能直接原样复用。

典型安装方式如下：

```bash
conda create -n yolo python=3.10 -y
conda activate yolo

cd ultralytics
pip install -e ".[dev]"
cd ..

pip install -r backend/requirements.txt

cd frontend
npm install
cd ..
```

### 2. 数据库初始化

```bash
conda run -n yolo python scripts/init_db.py
```

如果要清空当前数据并回到初始状态，可以执行：

```bash
conda run -n yolo python scripts/init_db.py --reset --clean-artifacts
```

默认数据库配置在 `backend/config.py`，可通过环境变量覆盖：

```bash
export DB_HOST=127.0.0.1
export DB_PORT=3306
export DB_USER=panda
export DB_PASSWORD=panda123
export DB_NAME=panda_detection
```

### 3. 启动系统

一键启动：

```bash
bash scripts/start_all.sh
```

分开启动：

```bash
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

```bash
cd frontend
npm run dev -- --host 0.0.0.0
```

默认访问地址：

- 前端：`http://localhost:5173`
- 后端：`http://localhost:8000`
- Swagger：`http://localhost:8000/docs`

默认登录账号：

- 用户名：`admin`
- 密码：`panda2026`

## 常用命令

训练模型：

```bash
python train.py --model yolo26n.pt --epochs 100 --batch 64 --imgsz 640
```

验证已有权重：

```bash
python train.py --mode val --model runs/yolo26n_exp/weights/best.pt
```

命令行推理：

```bash
python infer.py --model runs/yolo26n_exp/weights/best.pt --source ./video
```

虚拟摄像头测试：

```bash
sudo modprobe v4l2loopback video_nr=1 card_label='Panda Virtual Camera'
conda run -n yolo python scripts/fake_usb_camera.py /path/to/video.mp4
```

## 当前系统中的主要页面与模块

- `frontend/src/views/Monitor.vue`：实时监控页面，对接 WebSocket 和后台摄像头 worker。
- `frontend/src/views/VideoUpload.vue`：视频上传、任务列表和结果弹窗。
- `frontend/src/views/Analysis.vue`：历史统计、图表与 PDF 导出。
- `frontend/src/views/FeedSupply.vue`：进料记录、库存联动与日期检索。
- `frontend/src/views/Alerts.vue`：预警查看与处理。

对应后端核心服务：

- `backend/services/detection_service.py`：YOLO 单例与单帧检测。
- `backend/services/feeding_tracker.py`：进食状态与时长滑窗稳定。
- `backend/services/video_processor.py`：上传视频子进程处理。
- `backend/services/realtime_monitor_service.py`：后台持续摄像头检测。
- `backend/services/analysis_service.py`：报表与 PDF 生成。
- `backend/services/alert_service.py`：库存与废弃量预警。

## 文档入口

- `docs/main_plan.md`：最初的系统功能设计与目标。
- `docs/产品更新版本记录.md`：从算法阶段到当前版本的完整开发记录。
- `docs/本地复现记录-2026-03-17.md`：Troy 本机部署与复现过程。
- `docs/预警系统阈值维护说明.md`：预警阈值修改入口。
- `docs/核心代码文件与调试方法.md`：重要代码文件职责和调试建议。

## 当前版本状态

当前主开发线仍属于 `v0.2.0` 阶段，也就是 Troy 本机部署与系统可用性完善阶段。最近几轮工作主要集中在系统初始化、结果视频兼容、进食计时稳定性、PDF 导出、库存与预警联动、后台持续实时检测、虚拟摄像头测试和相关热修上。如果需要快速理解项目演进，优先阅读 `docs/产品更新版本记录.md`；如果需要直接开始排查问题，优先阅读 `docs/核心代码文件与调试方法.md`。
