<template>
  <div class="monitor-page">
    <div class="page-header">
      <h2>📹 实时监控</h2>
      <p>实时检测熊猫进食行为，WebSocket 推送检测结果</p>
    </div>

    <!-- Control Bar -->
    <div class="panda-card control-bar">
      <el-form :inline="true" class="control-form">
        <el-form-item label="视频源">
          <el-select v-model="sourceType" style="width: 140px;" @change="handleSourceTypeChange">
            <el-option label="本地视频" value="file" />
            <el-option label="USB 摄像头" value="camera" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="sourceType === 'file'" label="视频文件">
          <el-input v-model="videoPath" placeholder="输入视频文件路径" style="width: 360px;" clearable />
        </el-form-item>
        <el-form-item v-else label="摄像头编号">
          <el-input-number v-model="cameraId" :min="0" :max="10" style="width: 120px;" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="startMonitor" :disabled="isConnected" :icon="VideoPlay">
            开始检测
          </el-button>
          <el-button type="danger" @click="stopMonitor" :disabled="!isConnected" :icon="VideoPause">
            停止
          </el-button>
        </el-form-item>
      </el-form>
      <div v-if="sourceType === 'camera'" class="camera-tip">
        说明：摄像头模式下，后台检测会持续运行；切换页面或关闭网页只会断开查看，不会停止后台检测。
      </div>
    </div>

    <!-- Main Content -->
    <el-row :gutter="20" style="margin-top: 16px;">
      <!-- Video Panel -->
      <el-col :span="17">
        <div class="panda-card video-panel">
          <div class="video-container">
            <img v-if="currentFrame" :src="currentFrame" class="video-frame" alt="detection" />
            <div v-else class="video-placeholder">
              <el-icon :size="64" color="#c0c4cc"><Monitor /></el-icon>
              <p>等待连接视频源...</p>
            </div>
            <!-- FPS overlay -->
            <div v-if="isConnected" class="fps-overlay">
              <span class="fps-badge">FPS: {{ currentFps }}</span>
              <span class="status-badge connected">● 已连接</span>
            </div>
          </div>
        </div>
      </el-col>

      <!-- Info Panel -->
      <el-col :span="7">
        <!-- Connection Status -->
        <div class="panda-card" style="margin-bottom: 16px;">
          <h4 class="panel-title">连接状态</h4>
          <div class="status-grid">
            <div class="status-item">
              <span class="status-dot" :class="isConnected ? 'active' : 'inactive'"></span>
              <span>{{ isConnected ? '已连接' : '未连接' }}</span>
            </div>
            <div class="status-item" v-if="videoInfo.video_fps">
              <span style="color: #909399;">源帧率:</span>
              <span>{{ videoInfo.video_fps }} fps</span>
            </div>
            <div class="status-item" v-if="frameIndex > 0">
              <span style="color: #909399;">已处理帧:</span>
              <span>{{ frameIndex }}</span>
            </div>
          </div>
        </div>

        <!-- Feeding Status -->
        <div class="panda-card" style="margin-bottom: 16px;">
          <h4 class="panel-title">进食状态</h4>
          <div v-if="feedingStatus.state === 'EATING'" class="eating-active">
            <div class="eating-food">
              <el-tag type="success" size="large" effect="dark">
                正在进食: {{ foodLabel(feedingStatus.current_food) }}
              </el-tag>
            </div>
            <div class="eating-duration">
              已持续: <strong>{{ formatDuration(feedingStatus.duration_so_far) }}</strong>
            </div>
          </div>
          <div v-else-if="feedingStatus.state === 'CONFIRMING'" class="eating-confirming">
            <el-tag type="warning" size="default">确认中...</el-tag>
          </div>
          <div v-else class="eating-idle">
            <el-tag type="info" size="default">未进食</el-tag>
          </div>
        </div>

        <!-- Today Summary -->
        <div class="panda-card">
          <h4 class="panel-title">今日进食汇总</h4>
          <div v-if="feedingStatus.today_summary && feedingStatus.today_summary.length > 0" class="summary-list">
            <div v-for="item in feedingStatus.today_summary" :key="item.food" class="summary-item">
              <el-tag :type="foodTagType(item.food)" size="small">{{ foodLabel(item.food) }}</el-tag>
              <span class="summary-duration">{{ formatDuration(item.total_seconds) }}</span>
            </div>
          </div>
          <el-empty v-else description="暂无记录" :image-size="60" />
        </div>

        <!-- Current Detections -->
        <div class="panda-card" style="margin-top: 16px;">
          <h4 class="panel-title">当前帧检测结果</h4>
          <div v-if="detections.length > 0" class="detection-list">
            <div v-for="(det, idx) in detections" :key="idx" class="detection-item">
              <el-tag :type="foodTagType(det.class)" size="small">{{ foodLabel(det.class) }}</el-tag>
              <el-progress :percentage="Math.round(det.confidence * 100)" :stroke-width="8"
                :color="det.confidence > 0.7 ? '#67c23a' : '#e6a23c'" style="flex: 1; margin-left: 12px;" />
            </div>
          </div>
          <el-empty v-else description="未检测到目标" :image-size="50" />
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, reactive, onBeforeUnmount, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { VideoPlay, VideoPause } from '@element-plus/icons-vue'
import { getMonitorStatus } from '../api/monitor'

const FOOD_LABELS = { feeds: '饲料', Bamboo: '竹子', Bamboo_leaves: '竹叶', shoot: '竹笋' }

const sourceType = ref('file')
const videoPath = ref('')
const cameraId = ref(1)

const isConnected = ref(false)
const currentFrame = ref('')
const currentFps = ref(0)
const frameIndex = ref(0)
const detections = ref([])
const feedingStatus = reactive({ state: 'IDLE', current_food: null, duration_so_far: 0, today_summary: [] })
const videoInfo = reactive({ video_fps: 0, total_frames: 0, is_live: false })

let ws = null

function foodLabel(cls) { return FOOD_LABELS[cls] || cls }
function foodTagType(cls) {
  const map = { feeds: '', Bamboo: 'success', Bamboo_leaves: 'warning', shoot: 'danger' }
  return map[cls] || 'info'
}
function formatDuration(sec) {
  if (!sec || sec <= 0) return '0秒'
  const m = Math.floor(sec / 60)
  const s = Math.round(sec % 60)
  return m > 0 ? `${m}分${s}秒` : `${s}秒`
}

function handleSourceTypeChange() {
  videoPath.value = ''
  cameraId.value = sourceType.value === 'camera' ? 1 : 0
}

function startMonitor(options = {}) {
  const { silent = false, reconnecting = false } = options
  const source = sourceType.value === 'file' ? videoPath.value : String(cameraId.value)
  let announcedReady = false
  let announcedError = false
  if (!source) {
    ElMessage.warning('请输入视频源')
    return
  }

  const wsHost = window.location.host
  const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const wsUrl = `${wsProtocol}//${wsHost}/api/monitor/ws?source=${encodeURIComponent(source)}`
  ws = new WebSocket(wsUrl)

  const successMessage = reconnecting
    ? `已重新连接后台摄像头 ${source} 检测画面`
    : sourceType.value === 'camera'
      ? '已连接到后台摄像头检测'
      : '已连接到检测服务'

  const announceReady = () => {
    if (announcedReady) return
    announcedReady = true
    if (!silent) {
      ElMessage.success(successMessage)
    }
  }

  ws.onopen = () => {
    isConnected.value = true
  }

  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data)
      if (data.type === 'frame') {
        announceReady()
        currentFrame.value = data.image
        currentFps.value = data.fps
        frameIndex.value = data.frame_index
        detections.value = data.detections || []
        Object.assign(feedingStatus, data.feeding_status || {})
      } else if (data.type === 'info') {
        announceReady()
        Object.assign(videoInfo, data)
      } else if (data.type === 'ended') {
        ElMessage.info(data.message || '视频播放结束')
        if (data.feeding_summary) Object.assign(feedingStatus, data.feeding_summary)
        cleanup()
      } else if (data.type === 'error') {
        if (!announcedError) {
          announcedError = true
          ElMessage.error(data.message)
        }
        cleanup()
      }
    } catch { /* ignore parse errors */ }
  }

  ws.onclose = () => { cleanup() }
  ws.onerror = () => {
    if (!announcedError) {
      announcedError = true
      ElMessage.error('WebSocket 连接异常')
    }
    cleanup()
  }
}

function stopMonitor() {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: 'control', action: 'stop' }))
    return
  }
  cleanup()
}

function cleanup() {
  if (ws) {
    ws.close()
    ws = null
  }
  isConnected.value = false
}

async function restoreBackgroundMonitor() {
  try {
    const res = await getMonitorStatus()
    const sources = res.data?.sources || []
    if (!sources.length || isConnected.value) return

    sourceType.value = 'camera'
    cameraId.value = Number(sources[0])
    startMonitor({ reconnecting: true })
  } catch {
    // ignore background restore errors
  }
}

onMounted(() => { restoreBackgroundMonitor() })
onBeforeUnmount(() => { cleanup() })
</script>

<style scoped>
.control-bar { padding: 12px 20px; }
.control-form :deep(.el-form-item) { margin-bottom: 0; }
.camera-tip { margin-top: 10px; color: #909399; font-size: 13px; }

.video-panel { padding: 0; overflow: hidden; }
.video-container { position: relative; background: #0a0a0a; min-height: 480px; display: flex; align-items: center; justify-content: center; border-radius: var(--panda-radius); overflow: hidden; }
.video-frame { width: 100%; height: auto; display: block; }
.video-placeholder { text-align: center; color: #606266; }
.video-placeholder p { margin-top: 12px; font-size: 14px; }

.fps-overlay { position: absolute; top: 12px; left: 12px; display: flex; gap: 8px; }
.fps-badge { background: rgba(0,0,0,0.6); color: #67c23a; padding: 4px 12px; border-radius: 6px; font-size: 13px; font-weight: 600; font-family: monospace; }
.status-badge { padding: 4px 12px; border-radius: 6px; font-size: 12px; }
.status-badge.connected { background: rgba(103,194,58,0.2); color: #67c23a; }

.panel-title { font-size: 15px; font-weight: 600; margin-bottom: 12px; color: #303133; }
.status-grid { display: flex; flex-direction: column; gap: 8px; }
.status-item { display: flex; align-items: center; gap: 8px; font-size: 13px; }
.status-dot { width: 8px; height: 8px; border-radius: 50%; }
.status-dot.active { background: #67c23a; box-shadow: 0 0 6px rgba(103,194,58,0.5); }
.status-dot.inactive { background: #c0c4cc; }

.eating-active { text-align: center; }
.eating-food { margin-bottom: 8px; }
.eating-duration { font-size: 14px; color: #606266; margin-top: 8px; }
.eating-confirming, .eating-idle { text-align: center; padding: 8px 0; }

.summary-list { display: flex; flex-direction: column; gap: 8px; }
.summary-item { display: flex; align-items: center; justify-content: space-between; }
.summary-duration { font-size: 14px; font-weight: 600; color: #303133; }

.detection-list { display: flex; flex-direction: column; gap: 10px; }
.detection-item { display: flex; align-items: center; }
</style>
