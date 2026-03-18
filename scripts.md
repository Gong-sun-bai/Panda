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

## 过程一

• 本地部署已经跑通。当前我已经完成了环境补齐、启动脚本适配和实际联调，核心改动在 backend/config.py、scripts/start_backend.sh、scripts/start_frontend.sh 和 scripts/install_system_deps_sudo.sh。

  验证结果是实跑通过的，不是只做静态检查：

- scripts/init_db.py 成功初始化 MySQL 和默认库存。
- 后端已通过 http://127.0.0.1:8000/api/health 和登录接口验证，账号仍是 admin / panda2026。
- 前端已通过 http://127.0.0.1:5173 启动，并验证了 Vite 代理转发 /api/health。
- 我上传了一个本地 smoke test 视频走完整检测链路，任务 id=1 已完成，120/120 帧处理成功，结果文件在 task_1_result.mp4。
- 前端 npm run build 也已成功，只有 Vite 的大包体告警，不影响运行。

  现在这套环境默认走本机 MySQL，数据库用户默认改成了 panda / panda123。如果你现在自己重启服务，直接运行：
- bash /home/troy/workspace/Panda/scripts/start_backend.sh
- bash /home/troy/workspace/Panda/scripts/start_frontend.sh

  补充一点：当前装的是 CPU 版 PyTorch，所以项目能完整跑通，但推理不是 CUDA 加速。如果你下一步要切到 GPU/CUDA，我可以继续把这套环境升级成 GPU 版。

## 过程二

• 1. 不是“所有东西都在 conda 里”，但应用层已经按目标跑通了。
     数据库是系统级 MySQL，不在 conda 里；前端、后端和算法运行都走 yolo 环境。已验证的内容包括：后端
     健康检查、登录接口、前端 Vite 代理、上传检测任务、结果视频下载、前端 build。对应启动脚本是
     start_backend.sh 和 start_frontend.sh。严格说，浏览器里“实时监控页面”的人工点击我没有单独做一
     轮，但算法服务链路和上传检测链路已经实跑通过。
  2. 是，算法现在是在 yolo conda 环境里正常调用 GPU 推理。
     我实测过 torch 2.9.1+cu128、torch.cuda.is_available() == True，设备是 NVIDIA GeForce RTX 2080
     Ti。另外后端算法设备解析现在返回 cuda:0，并且上传检测任务 id=2 已成功完成，结果文件在
     task_2_result.mp4。
  3. 动到源码了，但改动面不大，不是“零改动复现”。
     我改过这些文件：
     config.py
     detection_service.py
     video_processor.py
     start_backend.sh
     start_frontend.sh

  我新增了这些文件：
  install_system_deps_sudo.sh
  本地复现记录-2026-03-17.md

  所以如果后面要做 Git 版本对齐，需要先决定两件事：

- 保留这些部署改动，作为一组本地部署提交
- 还是继续压缩改动，把一部分逻辑再挪回环境变量/外部脚本

  结论很直接：现在“能跑”是成立的，但“完全没动源码”不成立。
  如果你要，我下一步可以继续帮你做一件事：把这些改动再收敛一轮，尽量压到“只保留最必要改动”，然后给你
  一个适合提交 Git 的最终变更集。

## 过程三

• 已继续修复这两个算法问题。

  修复

- 进食计时逻辑已改成“按帧号计时、按视频时间戳落库”，不再在收尾时混入 datetime.now()，核心改动在 feeding_tracker.py。现在用 5 秒滑窗做稳定判定，短时误检和短时漏检不会立刻打断进食状态。
- 检测与分类状态已拆开：YOLO 只负责出原始检测，进食食物类别由滑窗稳定状态决定。绘制逻辑改在 detection_service.py、video_processor.py、monitor.py。
- 现在一帧里如果有多个框，只保留最高置信度那个框；框边不再显示类别文字，右上角统一显示稳定状态文本，例如 eating Bamboo / tracking Bamboo / idle。
- 阈值参数也换成了滑窗方案，放在 config.py：FEEDING_HISTORY_SECONDS、FEEDING_START_RATIO、FEEDING_SWITCH_RATIO、FEEDING_STOP_RATIO 等。

  验证

- python3 -m py_compile backend/config.py backend/services/feeding_tracker.py backend/services/detection_service.py backend/services/video_processor.py backend/routers/monitor.py 通过。
- 合成序列测试：
  - 60 秒单一食物输出 60.0s
  - 中间 2 秒丢失检测仍输出 60.0s
  - 3 秒误检噪声仍保持单一食物 60.0s
  - 30 秒竹子 + 30 秒竹笋能稳定切成 30.0s / 30.0s
- 真实样例视频验证：
  - video/bamboo_day.mp4 输出 61.0s
  - video/shoot_day_out.mp4 输出 60.0s
- conda run -n yolo 后端导入检查通过，monitor、feeding_tracker、detection_service、video_processor 均可正常加载。

  注意：这次修复只会作用于后续重新处理的视频。数据库里已经用旧逻辑生成过的异常进食记录不会自动回算；如果要把现有脏数据一起清掉，直接用你上个需求里加的“恢复初始状态”入口，或删掉旧任务后重新上传。



"""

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
