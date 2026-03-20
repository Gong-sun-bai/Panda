# Panda_food_sort_system (v0.3.0)

Panda_food_sort_system 是一个面向熊猫饲喂场景的食物检测、进食时长统计和实时监控系统。  
从 `v0.3.0` 开始，项目统一采用 **Docker + GitHub** 工作流：

- 代码由 GitHub 仓库管理
- 运行环境由 Docker 镜像管理
- 日常启动、调试、维护都围绕容器进行
- 不再维护“宿主机 conda 开发环境”这条路径

如果你是第一次接手这个项目，优先按本文档从上往下操作，不需要先翻其他历史文档。

## 1. 当前版本的工作方式

当前版本只有一套推荐工作方式：

1. clone 仓库
2. 准备 Docker
3. 登录 ACR
4. 复制 `deploy/.env.example` 为 `deploy/.env`
5. 用 `deploy/up.sh` 或 `deploy/up.ps1` 拉起系统
6. 改代码时，直接改宿主机仓库里的文件
7. 需要环境变化时，改 Dockerfile / 镜像，再重建和推送

一句话概括：

- **改代码**：改仓库里的文件
- **改环境**：改 Docker 文件和镜像
- **启动系统**：靠 `deploy/`
- **如果要使用 USB 摄像头或虚拟摄像头，优先用 `deploy/up.sh` 启动**
- **不要进入容器后手工改代码**
- **容器内不使用 conda，统一使用 `python` / `pip` / `bash`**

## 2. 代码架构

### 2.1 后端

- `backend/main.py`
  - FastAPI 入口
  - 路由挂载
  - 健康检查
  - 前端静态资源托管
- `backend/config.py`
  - 配置中心
  - 数据库、模型路径、运行模式等环境变量入口
- `backend/models/`
  - 数据库 ORM 模型
- `backend/routers/`
  - API 路由
- `backend/services/`
  - 业务逻辑
  - YOLO 推理
  - 视频处理
  - 实时监控
  - 统计分析
  - 预警

### 2.2 前端

- `frontend/src/views/`
  - 页面视图
- `frontend/src/api/`
  - 前端接口调用
- `frontend/src/router/`
  - 路由配置

### 2.3 算法与资产

- `ultralytics/`
  - vendored YOLO 框架
- `train.py`
  - 训练入口
- `infer.py`
  - 命令行推理入口
- `video/`
  - 仓库内视频文件
- `runs/`
  - 默认权重和训练结果
- `yolo_dataset/`
  - 数据集配置

## 3. 环境架构

### 3.1 容器角色

项目启动后默认有两个容器：

- `panda-app`
  - 负责后端 API
  - 托管前端静态资源
  - 运行推理、监控、分析逻辑
- `panda-mysql`
  - 负责数据库

### 3.2 镜像角色

- `panda-runtime:v0.3.0-cpu`
  - CPU 运行环境
- `panda-runtime:v0.3.0-gpu-cu128`
  - GPU 运行环境
- `panda-mysql:8.0.45`
  - MySQL 运行环境

### 3.3 挂载路径

这是最容易绕晕的地方，当前版本固定如下：

- 宿主机仓库目录：
  - 例如 `/path/to/Panda`
- 容器内仓库挂载目录：
  - `/workspace/Panda`
- 镜像内自带视频目录：
  - `/opt/panda-assets/video`
- 镜像内自带权重和训练结果目录：
  - `/opt/panda-assets/runs`

你要记住两件事：

1. **改代码时改的是宿主机仓库**
   - 因为它被挂载进了容器
2. **镜像自带的视频和权重不在仓库挂载目录里**
   - 它们在 `/opt/panda-assets/`

### 3.4 容器内怎么理解路径

容器内常见路径对应关系如下：

- 仓库里的 `backend/`
  - 容器内是 `/workspace/Panda/backend`
- 仓库里的 `frontend/`
  - 容器内是 `/workspace/Panda/frontend`
- 仓库里的 `video/`
  - 容器内是 `/workspace/Panda/video`
- 镜像打包进去的视频
  - 容器内是 `/opt/panda-assets/video`
- 镜像打包进去的默认权重
  - 容器内是 `/opt/panda-assets/runs/yolo26n_exp/weights/best.pt`

## 4. 仓库里每个目录和文档做什么

### 4.1 代码目录

- `backend/`
  - 后端全部源码
- `frontend/`
  - 前端全部源码
- `deploy/`
  - 启动系统、拉镜像、自检、查看状态的入口
- `docker/`
  - 运行环境和数据库镜像定义
- `scripts/`
  - 项目脚本
  - 包括 `fake_usb_camera.py`
- `docs/`
  - 当前版本说明、版本记录和专题文档
- `video/`
  - 仓库里手工放入的视频
- `runs/`
  - 仓库里已有的权重和训练输出

### 4.2 主要文档

- `README.md`
  - 当前版本总入口
  - 新手先读这个
- `docs/v0.3.0-镜像交付与复现说明.md`
  - Docker 工作流详细手册
  - 包括启动、验收、改代码、重建镜像、路径说明
- `docs/产品更新版本记录.md`
  - 版本历史和演进记录
- `docs/核心代码文件与调试方法.md`
  - 关键代码位置和调试入口
- `docs/预警系统阈值维护说明.md`
  - 预警阈值维护
- `docs/main_plan.md`
  - 最初的功能规划

## 5. 克隆仓库后，如何配置环境并启动系统

### 5.1 前置条件

宿主机需要提前满足：

- 已安装 Docker
- 已安装 `docker compose`
- 如果要用 GPU，宿主机已具备 NVIDIA 驱动和 Docker GPU 运行能力

### 5.2 第一次部署环境

Linux / Ubuntu：

```bash
docker login --username=aliyun9028173777 crpi-c5hu64is1vl52z9l.cn-shenzhen.personal.cr.aliyuncs.com

git clone <你的仓库地址>
cd Panda

cp deploy/.env.example deploy/.env
bash deploy/preflight.sh
bash deploy/up.sh deploy auto
```

Windows PowerShell：

```powershell
docker login --username=aliyun9028173777 crpi-c5hu64is1vl52z9l.cn-shenzhen.personal.cr.aliyuncs.com

git clone <你的仓库地址>
cd Panda

Copy-Item deploy\.env.example deploy\.env
.\deploy\preflight.ps1
.\deploy\up.ps1 deploy auto
```

这里的关键区别是：

- `deploy`
  - 表示先从 ACR 拉镜像，再启动
- `up`
  - 表示直接使用本地已有镜像启动

补充：

- Linux 下 `deploy/up.sh` 会自动检测宿主机已有的 `/dev/video*`
- 如果检测到摄像头设备，会自动把它们映射进 `panda-app` 容器
- 所以要用 USB 摄像头或虚拟摄像头时，推荐通过 `deploy/up.sh` 启动，不要直接手写裸 `docker compose up -d`

### 5.3 如果端口被占用

先改 `deploy/.env`：

```bash
PANDA_APP_PORT=18001
PANDA_DB_HOST_PORT=13307
```

然后再启动。

## 6. 启动后去哪里看系统

启动成功后，终端会直接打印这些提示：

- 系统地址
- 健康检查地址
- 默认账号密码
- 查看状态的方法
- 查看日志的方法
- 进入容器的方法

默认访问地址：

- 系统首页：`http://127.0.0.1:18000`
- 健康检查：`http://127.0.0.1:18000/api/health`
- Swagger：`http://127.0.0.1:18000/docs`

默认账号：

- 用户名：`admin`
- 密码：`panda2026`

## 7. 启动后标准验收流程

容器显示 `Started` 以后，不要立刻认为系统已经完全可用。请按这个顺序验收：

### 7.1 看容器状态

```bash
bash deploy/up.sh ps auto
```

你应该看到：

- `panda-app` 是 `healthy`
- `panda-mysql` 是 `healthy`

### 7.2 看健康检查

```bash
curl http://127.0.0.1:18000/api/health
```

重点看：

- `status` 是否为 `ok`
- `database.reachable` 是否为 `true`
- `frontend_dist_ready` 是否为 `true`
- `default_model_exists` 是否为 `true`
- `resolved_yolo_device` 是否符合预期

### 7.3 看日志

```bash
bash deploy/up.sh logs auto
```

重点关注：

- 是否成功等待 MySQL
- 是否成功初始化数据库
- 是否成功启动 Uvicorn
- 是否成功构建或跳过前端静态资源
- 如果系统刚重启过，未完成的视频任务会被自动回收为失败，避免一直卡在“处理中”

### 7.4 打开系统

浏览器访问：

- `http://127.0.0.1:18000`

## 8. 如何进入容器并执行命令

### 8.1 进入 app 容器

CPU 模式：

```bash
docker compose --env-file deploy/.env -f deploy/compose.yml exec app bash
```

GPU 模式：

```bash
docker compose --env-file deploy/.env -f deploy/compose.yml -f deploy/compose.gpu.yml exec app bash
```

### 8.2 容器里没有 conda

`v0.3.0` 的容器里不再使用 conda。  
进入容器后，统一直接用：

- `python`
- `pip`
- `bash`

例如：

```bash
python --version
pip show torch
python scripts/init_db.py
```

## 9. 如何调用 `infer.py` 测试视频

### 9.1 用镜像内自带视频测试

```bash
docker compose --env-file deploy/.env -f deploy/compose.yml -f deploy/compose.gpu.yml exec app \
  python infer.py \
  --model /opt/panda-assets/runs/yolo26n_exp/weights/best.pt \
  --source /opt/panda-assets/video
```

### 9.2 用仓库里的 `video/` 测试

如果你把视频放在宿主机仓库的 `video/` 目录，比如：

- 宿主机：`/path/to/Panda/video/test.mp4`

那么容器里路径就是：

- `/workspace/Panda/video/test.mp4`

调用方式：

```bash
docker compose --env-file deploy/.env -f deploy/compose.yml -f deploy/compose.gpu.yml exec app \
  python infer.py \
  --model /opt/panda-assets/runs/yolo26n_exp/weights/best.pt \
  --source /workspace/Panda/video/test.mp4
```

### 9.3 用镜像外的任意视频目录

如果视频不在仓库里，而在宿主机其他目录，例如：

- 宿主机：`/data/my-videos`

那容器默认是看不到的。需要先在 `deploy/compose.yml` 里给 `app` 增加一个额外挂载，例如：

```yaml
    volumes:
      - ..:/workspace/Panda
      - /data/my-videos:/workspace/external-video
```

然后容器里就能用：

- `/workspace/external-video`

### 9.4 如果任务失败

- 任务列表会显示 `failed`
- 前端会弹出后台返回的具体错误
- 如果失败发生在服务重启之后，常见提示是“服务重启导致任务中断，请重新提交”

## 10. 镜像内的 `video/` 和 `runs/` 在哪里找

镜像内固定路径如下：

- 视频：`/opt/panda-assets/video`
- 权重和训练结果：`/opt/panda-assets/runs`

默认模型路径：

- `/opt/panda-assets/runs/yolo26n_exp/weights/best.pt`

## 11. 如何调用 `fake_usb_camera.py` 验证实时监控

这里要特别说明：

- Panda 的业务系统运行在 Docker 里
- 但虚拟摄像头本身依赖宿主机的 Linux 内核设备 `/dev/video1`
- 所以 **创建虚拟摄像头设备** 这一步必须在宿主机执行

### 11.1 先在宿主机创建虚拟摄像头设备

```bash
sudo modprobe -r v4l2loopback
sudo modprobe v4l2loopback video_nr=1 card_label='Panda Virtual Camera'
```

### 11.2 再在宿主机运行 `fake_usb_camera.py`

当前版本这个脚本仍然是宿主机侧辅助工具，不是容器内命令。  
它的作用是把一个本地视频不断写到 `/dev/video1`，让系统实时监控页面把它当成摄像头输入。

如果宿主机还没有这个脚本需要的 Python 包，先执行：

```bash
python3 -m pip install --user pyvirtualcam opencv-python
```

然后运行：

```bash
python3 scripts/fake_usb_camera.py ./video
```

或者指定单个视频：

```bash
python3 scripts/fake_usb_camera.py ./video/bamboo_night.mp4
```

### 11.3 在系统里验证实时监控

1. 保持 Docker 里的 Panda 系统已经启动
2. 保持宿主机 `fake_usb_camera.py` 正在向 `/dev/video1` 推视频
3. 打开系统的实时监控页面
4. 选择摄像头源 `1` 或 `/dev/video1` 对应的输入源

说明：

- 这一步本质上是“宿主机设备准备 + Docker 里的系统读取”
- 它不属于“宿主机开发环境”，而属于 Linux 摄像头设备准备
- 要让容器正确读取 `/dev/video1`，请优先使用：

```bash
bash deploy/up.sh restart auto
```

这样 `deploy/up.sh` 会自动把当前宿主机存在的 `/dev/video*` 映射进容器。

## 12. 以后改代码、改环境、加文件，应该去哪里改

### 12.1 改代码

统一直接改宿主机仓库里的文件：

- 改后端：`backend/`
- 改前端：`frontend/src/`
- 改脚本：`scripts/`
- 改部署：`deploy/`
- 改镜像构建：`docker/`

### 12.2 改环境

改运行环境不要去容器里临时装包，而是改：

- `docker/Dockerfile.runtime`
- `docker/requirements.runtime.txt`
- `docker/constraints.cpu.txt`
- `docker/constraints.gpu-cu128.txt`
- `docker/Dockerfile.mysql`

改完后重建镜像、推送 ACR、重新部署。

### 12.3 改镜像内资产

如果你要换默认视频、默认权重、默认训练结果，改：

- `video/`
- `runs/`

这类改动不会因为重启容器自动生效，必须重建 `panda-runtime` 镜像。

## 13. 改完之后怎么让修改生效

### 13.1 只改后端代码

```bash
bash deploy/up.sh restart auto
```

### 13.2 只改前端代码

因为前端静态资源默认不会每次重建，所以前端改完后建议：

```bash
rm -rf frontend/dist
bash deploy/up.sh restart auto
```

或者把 `deploy/.env` 里的：

```bash
PANDA_FORCE_FRONTEND_BUILD=1
```

然后：

```bash
bash deploy/up.sh restart auto
```

### 13.3 改了 `.env`

```bash
bash deploy/up.sh down auto
bash deploy/up.sh up auto
```

### 13.4 改了 Dockerfile、依赖、`video/`、`runs/`

需要完整走发布链路：

1. 重建镜像
2. 推送 ACR
3. 在机器上执行：

```bash
bash deploy/up.sh deploy auto
```

## 14. 常用命令

首次部署：

```bash
bash deploy/up.sh deploy auto
```

本地已有镜像直接启动：

```bash
bash deploy/up.sh up auto
```

查看状态：

```bash
bash deploy/up.sh ps auto
```

看日志：

```bash
bash deploy/up.sh logs auto
```

重启：

```bash
bash deploy/up.sh restart auto
```

停止：

```bash
bash deploy/up.sh down auto
```

## 15. 还应该看哪份文档

- [docs/v0.3.0-镜像交付与复现说明.md](/home/troy/workspace/Panda/docs/v0.3.0-镜像交付与复现说明.md)
  - 当前 Docker 工作流详细说明
- [docs/产品更新版本记录.md](/home/troy/workspace/Panda/docs/产品更新版本记录.md)
  - 项目演进历史
- [docs/核心代码文件与调试方法.md](/home/troy/workspace/Panda/docs/核心代码文件与调试方法.md)
  - 关键代码位置和排查入口
