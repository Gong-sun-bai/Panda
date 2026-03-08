# 🐼 熊猫食物检测系统 — 部署指南

## 一、环境要求

| 组件 | 版本要求 | 用途 |
|------|---------|------|
| Ubuntu | 22.04+ | 操作系统 |
| Python | 3.10+ | 后端运行 |
| Anaconda/Miniconda | 最新版 | Python 环境管理 |
| Node.js | 20.x | 前端构建 |
| Docker | 20.x+ | 运行 MySQL 容器 |
| NVIDIA GPU + CUDA | RTX 系列 + CUDA 12.x | YOLO 模型推理加速 |

## 二、从零部署步骤

### 2.1 安装基础环境

```bash
# 1. 安装 Anaconda（如果未安装）
wget https://repo.anaconda.com/archive/Anaconda3-2024.10-1-Linux-x86_64.sh
bash Anaconda3-2024.10-1-Linux-x86_64.sh
source ~/.bashrc

# 2. 安装 Docker（如果未安装）
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
# 重新登录以生效

# 3. 安装 NVIDIA 驱动和 CUDA（如果未安装）
# 参考 https://developer.nvidia.com/cuda-downloads
```

### 2.2 创建 Python 环境

```bash
# 创建 conda 环境
conda create -n yolo python=3.10 -y
conda activate yolo

# 安装 Node.js（通过 conda）
conda install -c conda-forge nodejs=20 -y

# 安装 PyTorch（根据你的 CUDA 版本选择）
# CUDA 12.x:
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121

# 验证
python -c "import torch; print(f'PyTorch {torch.__version__}, CUDA: {torch.cuda.is_available()}')"
```

### 2.3 克隆项目并安装依赖

```bash
# 假设项目已在 /home/bai/demo/Panda 目录
cd /home/bai/demo/Panda

# 安装 Ultralytics（开发模式）
cd ultralytics
pip install -e ".[dev]" -i https://pypi.tuna.tsinghua.edu.cn/simple
cd ..

# 安装后端依赖
pip install -r backend/requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 安装前端依赖
cd frontend
npm install
cd ..
```

### 2.4 启动 MySQL

```bash
# 使用 Docker 启动 MySQL 8.0
docker run -d --name panda-mysql \
    -e MYSQL_ROOT_PASSWORD=panda123 \
    -e MYSQL_DATABASE=panda_detection \
    -p 3306:3306 \
    --restart unless-stopped \
    mysql:8.0

# 等待 MySQL 完全启动（约 15 秒）
sleep 15

# 验证
docker exec panda-mysql mysql -uroot -ppanda123 -e "SHOW DATABASES"
```

### 2.5 初始化数据库

```bash
conda activate yolo
python scripts/init_db.py
```

预期输出：
```
🐼 初始化数据库...
✅ 数据表创建完成
  📦 初始化库存: feeds = 100 kg
  📦 初始化库存: Bamboo = 100 kg
  📦 初始化库存: Bamboo_leaves = 100 kg
  📦 初始化库存: shoot = 100 kg
✅ 默认数据初始化完成
```

### 2.6 启动系统

**方式一：一键启动**
```bash
bash scripts/start_all.sh
```

**方式二：分别启动（推荐开发调试时使用）**

终端 1 — 后端：
```bash
conda activate yolo
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

终端 2 — 前端：
```bash
conda activate yolo
cd frontend
npm run dev -- --host 0.0.0.0
```

### 2.7 访问系统

| 服务 | 地址 |
|------|------|
| 前端页面 | http://localhost:5173 |
| 后端 API | http://localhost:8000 |
| API 文档 (Swagger) | http://localhost:8000/docs |
| API 文档 (ReDoc) | http://localhost:8000/redoc |

**登录信息：**
- 用户名：`admin`
- 密码：`panda2026`

---

## 三、项目目录结构

```
Panda/
├── backend/                          # FastAPI 后端
│   ├── main.py                       # 入口 + CORS + 生命周期
│   ├── config.py                     # 配置（DB、模型路径等）
│   ├── database.py                   # SQLAlchemy 引擎
│   ├── models/                       # ORM 模型（6 张表）
│   ├── routers/                      # API 路由（6 个模块）
│   │   ├── auth.py                   # 登录认证
│   │   ├── monitor.py                # WebSocket 实时检测
│   │   ├── video.py                  # 视频上传 + 任务管理
│   │   ├── analysis.py               # 数据统计分析
│   │   ├── feed_supply.py            # 进料管理
│   │   └── alerts.py                 # 预警中心
│   ├── services/                     # 业务逻辑
│   │   ├── detection_service.py      # YOLO 模型单例 + 推理
│   │   ├── feeding_tracker.py        # 进食时长状态机
│   │   └── video_processor.py        # 子进程视频处理
│   ├── uploads/                      # 上传的视频文件
│   ├── results/                      # 处理后的视频文件
│   └── requirements.txt              # Python 依赖
├── frontend/                         # Vue 3 前端
│   ├── src/
│   │   ├── views/                    # 7 个页面
│   │   ├── api/                      # API 调用封装
│   │   ├── router/                   # 路由配置
│   │   └── ...
│   └── package.json
├── scripts/                          # 运维脚本
│   ├── init_db.py                    # 数据库初始化
│   ├── start_backend.sh              # 启动后端
│   ├── start_frontend.sh             # 启动前端
│   └── start_all.sh                  # 一键启动
├── runs/                             # 模型权重
│   └── yolo26n_exp/weights/best.pt   # 默认使用的模型
├── ultralytics/                      # YOLO 框架源码
├── yolo_dataset/                     # 数据集
├── infer.py                          # 命令行推理脚本
└── train.py                          # 模型训练脚本
```

---

## 四、配置说明

所有配置集中在 `backend/config.py`，关键配置项：

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `DB_HOST` | `127.0.0.1` | MySQL 地址 |
| `DB_PORT` | `3306` | MySQL 端口 |
| `DB_USER` | `root` | MySQL 用户 |
| `DB_PASSWORD` | `panda123` | MySQL 密码 |
| `DB_NAME` | `panda_detection` | 数据库名 |
| `DEFAULT_MODEL_PATH` | `runs/yolo26n_exp/weights/best.pt` | YOLO 模型路径 |
| `FIXED_USERNAME` | `admin` | 登录用户名 |
| `FIXED_PASSWORD` | `panda2026` | 登录密码 |
| `WS_TARGET_FPS` | `15` | WebSocket 推送帧率 |
| `WS_JPEG_QUALITY` | `70` | 推送图像质量 |
| `MAX_VIDEO_WORKERS` | `2` | 视频处理并发数 |
| `FEEDING_CONFIRM_SECONDS` | `3.0` | 进食确认窗口 |
| `FEEDING_ABSENT_SECONDS` | `3.0` | 进食结束窗口 |
| `FEEDING_MIN_DURATION` | `5.0` | 最小进食时长 |

所有配置支持环境变量覆盖，例如：
```bash
export DB_PASSWORD=mypassword
export DB_HOST=192.168.1.100
```

---

## 五、数据库表结构

系统使用 6 张表：

| 表名 | 用途 |
|------|------|
| `video_tasks` | 视频检测任务（上传、进度、状态） |
| `detection_records` | 检测记录（聚合后的连续检测段） |
| `feeding_sessions` | 进食汇总（从检测记录聚合的进食事件） |
| `feed_supply` | 进料记录（投喂食物种类、数量） |
| `inventory` | 食物库存 |
| `alerts` | 预警记录 |

表会在后端启动时自动创建（SQLAlchemy `create_all`）。

---

## 六、核心功能使用说明

### 6.1 实时监控

1. 进入「实时监控」页面
2. 选择视频源类型：
   - **本地视频**：输入视频文件的完整路径，如 `/home/bai/demo/Panda/video/test.mp4`
   - **USB 摄像头**：选择摄像头编号（默认 `0`）
3. 点击「开始检测」，系统通过 WebSocket 实时推送：
   - 标注后的视频画面
   - 当前帧检测到的食物种类和置信度
   - 进食状态（未进食 / 确认中 / 正在进食）
   - 当日进食汇总

### 6.2 视频上传检测

1. 进入「视频检测」页面
2. 拖拽或点击上传视频文件
3. 可选填写：补充日期、时段范围
4. 点击「开始上传检测」
5. 右侧任务列表显示处理进度（3 秒轮询）
6. 完成后可点击「查看结果」预览标注后视频

### 6.3 数据分析

- 查看当日/历史进食记录
- 支持按日期范围和食物种类筛选
- 支持周报/月报统计图表

### 6.4 进料管理

- 记录每日投喂的食物种类和数量
- 记录废弃量
- 查看食物库存

### 6.5 预警中心

- 查看系统产生的预警消息
- 标记已读

---

## 七、常见问题

### Q: 后端启动报 `ModuleNotFoundError: No module named 'ultralytics'`
```bash
cd /home/bai/demo/Panda/ultralytics
pip install -e "."
```

### Q: MySQL 连接失败
```bash
# 检查容器状态
docker ps | grep panda-mysql
# 如果未运行
docker start panda-mysql
# 等待 10 秒后重试
```

### Q: 前端页面空白
```bash
# 检查前端是否正常构建
cd frontend && npm run build
# 检查 Vite 开发服务器是否运行
npm run dev
```

### Q: WebSocket 连接失败
确保后端运行在 8000 端口，且 Vite 代理配置正确。检查 `frontend/vite.config.js` 中的 proxy 配置。

### Q: 视频处理任务一直 pending
检查后端日志是否有 CUDA/GPU 错误。确保 PyTorch 能正常使用 GPU：
```python
python -c "import torch; print(torch.cuda.is_available())"
```

---

## 八、技术栈总结

| 层级 | 技术 |
|------|------|
| 前端框架 | Vue 3 + Vite |
| UI 组件库 | Element Plus |
| 图表 | ECharts |
| 状态管理 | Pinia |
| HTTP 客户端 | Axios |
| 后端框架 | FastAPI (Python) |
| 数据库 ORM | SQLAlchemy 2.0 |
| 数据库 | MySQL 8.0 (Docker) |
| 实时通信 | WebSocket |
| 视频处理 | OpenCV |
| 目标检测 | YOLO (Ultralytics) |
| 进程管理 | ProcessPoolExecutor |
| 认证 | JWT (python-jose) |
