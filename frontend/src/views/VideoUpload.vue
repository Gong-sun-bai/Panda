<template>
  <div class="upload-page">
    <div class="page-header">
      <h2>📤 视频检测</h2>
      <p>上传视频文件进行离线检测，补充缺失时段的进食记录</p>
    </div>

    <el-row :gutter="20">
      <el-col :span="10">
        <div class="panda-card upload-area">
          <h4 class="section-title">上传视频</h4>
          <el-upload
            ref="uploadRef"
            drag
            :auto-upload="false"
            :limit="1"
            :on-change="handleFileChange"
            :on-remove="handleFileRemove"
            accept=".mp4,.avi,.mov,.mkv,.wmv,.flv,.m4v"
            class="upload-dragger"
          >
            <el-icon :size="48" color="#c0c4cc"><UploadFilled /></el-icon>
            <div class="el-upload__text">拖拽视频文件到此处，或 <em>点击选择</em></div>
            <template #tip>
              <div class="el-upload__tip">支持 mp4/avi/mov/mkv 等格式</div>
            </template>
          </el-upload>

          <el-form label-width="90px" class="upload-form" size="default">
            <el-form-item label="补充日期">
              <el-date-picker
                v-model="targetDate"
                type="date"
                placeholder="选择日期"
                value-format="YYYY-MM-DD"
                style="width: 100%;"
              />
            </el-form-item>
            <el-form-item label="时段开始">
              <el-time-picker
                v-model="timeStart"
                placeholder="开始时间"
                value-format="HH:mm:ss"
                style="width: 100%;"
              />
            </el-form-item>
            <el-form-item label="时段结束">
              <el-time-picker
                v-model="timeEnd"
                placeholder="结束时间"
                value-format="HH:mm:ss"
                style="width: 100%;"
              />
            </el-form-item>
          </el-form>

          <el-button
            type="primary"
            size="large"
            @click="submitUpload"
            :loading="uploading"
            :disabled="!selectedFile"
            class="submit-btn"
          >
            {{ uploading ? '上传中...' : '开始上传检测' }}
          </el-button>
        </div>
      </el-col>

      <el-col :span="14">
        <div class="panda-card">
          <div class="task-header">
            <h4 class="section-title">检测任务列表</h4>
            <el-button size="small" @click="loadTasks" :icon="Refresh">刷新</el-button>
          </div>

          <el-table :data="tasks" stripe style="width: 100%" empty-text="暂无任务" v-loading="loadingTasks">
            <el-table-column prop="filename" label="文件名" min-width="150" show-overflow-tooltip />
            <el-table-column prop="file_size_mb" label="大小" width="80">
              <template #default="{ row }">
                {{ row.file_size_mb ? row.file_size_mb.toFixed(1) + 'MB' : '-' }}
              </template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="100">
              <template #default="{ row }">
                <el-tag :type="statusType(row.status)" size="small" effect="light">
                  {{ statusLabel(row.status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="progress" label="进度" width="140">
              <template #default="{ row }">
                <el-progress
                  v-if="row.status === 'processing'"
                  :percentage="row.progress"
                  :stroke-width="8"
                  :color="'#409eff'"
                  style="width: 100%;"
                />
                <span v-else-if="row.status === 'done'" class="progress-ok">✓ 完成</span>
                <span v-else-if="row.status === 'failed'" class="progress-failed">✗ 失败</span>
                <span v-else class="progress-pending">等待中</span>
              </template>
            </el-table-column>
            <el-table-column prop="created_at" label="创建时间" width="160">
              <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <el-button v-if="row.status === 'done'" type="primary" size="small" text @click="viewResult(row)">
                  查看结果
                </el-button>
                <el-popconfirm title="确定删除此任务？" @confirm="handleDelete(row.id)">
                  <template #reference>
                    <el-button type="danger" size="small" text>删除</el-button>
                  </template>
                </el-popconfirm>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </el-col>
    </el-row>

    <el-dialog
      v-model="showResultDialog"
      title="检测结果"
      width="78%"
      destroy-on-close
      @closed="resetResultState"
    >
      <div class="result-dialog" v-loading="resultLoading">
        <el-row :gutter="20">
          <el-col :xs="24" :lg="15">
            <div class="result-panel">
              <div class="result-panel-header">
                <div>
                  <h4>结果视频</h4>
                  <p>{{ resultMeta.filename || '正在加载任务结果...' }}</p>
                </div>
                <span class="result-hint">支持拖动与倍速查看</span>
              </div>

              <div class="video-shell" v-loading="resultVideoLoading">
                <video
                  v-if="resultVideoUrl && !resultError"
                  :key="resultVideoUrl"
                  controls
                  preload="metadata"
                  class="result-video"
                  @loadeddata="handleVideoLoaded"
                  @error="handleVideoError"
                >
                  <source :src="resultVideoUrl" :type="resultVideoMimeType" />
                </video>
                <el-empty v-else :description="resultError || '暂无结果视频'" />
              </div>
            </div>
          </el-col>

          <el-col :xs="24" :lg="9">
            <div class="result-panel summary-panel">
              <div class="result-panel-header">
                <div>
                  <h4>检测摘要</h4>
                  <p>展示本次提交视频中识别到的食物和对应进食时长</p>
                </div>
              </div>

              <div class="result-stat-grid">
                <div class="result-stat-card">
                  <span class="result-stat-label">食物种类</span>
                  <strong>{{ resultMeta.total_food_types }}</strong>
                </div>
                <div class="result-stat-card">
                  <span class="result-stat-label">进食次数</span>
                  <strong>{{ resultMeta.total_sessions }}</strong>
                </div>
                <div class="result-stat-card result-stat-card-wide">
                  <span class="result-stat-label">总进食时长</span>
                  <strong>{{ formatDuration(resultMeta.total_seconds) }}</strong>
                </div>
              </div>

              <el-table
                :data="resultSummary"
                size="small"
                stripe
                max-height="420"
                empty-text="未检测到稳定进食时段"
              >
                <el-table-column prop="food_label" label="食物" min-width="110">
                  <template #default="{ row }">
                    <el-tag :type="foodTagType(row.food_class)" size="small">
                      {{ row.food_label || foodLabel(row.food_class) }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column prop="total_seconds" label="时长" width="110">
                  <template #default="{ row }">{{ formatDuration(row.total_seconds) }}</template>
                </el-table-column>
                <el-table-column prop="session_count" label="次数" width="70" />
                <el-table-column label="时间范围" min-width="180">
                  <template #default="{ row }">
                    <div class="summary-time-range">
                      <span>{{ formatDateTime(row.first_start_time) }}</span>
                      <span>{{ formatDateTime(row.last_end_time) }}</span>
                    </div>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </el-col>
        </el-row>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, UploadFilled } from '@element-plus/icons-vue'
import { uploadVideo, getTaskList, getTaskStatus, getTaskResult, deleteTask } from '../api/video'

const FOOD_LABELS = {
  feeds: '饲料',
  Bamboo: '竹子',
  Bamboo_leaves: '竹叶',
  shoot: '竹笋',
}

const uploadRef = ref(null)
const selectedFile = ref(null)
const uploading = ref(false)
const targetDate = ref('')
const timeStart = ref('')
const timeEnd = ref('')

const tasks = ref([])
const loadingTasks = ref(false)
const showResultDialog = ref(false)
const resultLoading = ref(false)
const resultVideoLoading = ref(false)
const resultVideoUrl = ref('')
const resultVideoMimeType = ref('video/webm')
const resultError = ref('')
const resultSummary = ref([])
const resultMeta = ref({
  filename: '',
  total_food_types: 0,
  total_sessions: 0,
  total_seconds: 0,
})

let pollTimer = null

function statusType(status) {
  return {
    pending: 'info',
    processing: 'warning',
    done: 'success',
    failed: 'danger',
  }[status] || 'info'
}

function statusLabel(status) {
  return {
    pending: '等待中',
    processing: '处理中',
    done: '已完成',
    failed: '失败',
  }[status] || status
}

function foodLabel(foodClass) {
  return FOOD_LABELS[foodClass] || foodClass
}

function foodTagType(foodClass) {
  return {
    feeds: '',
    Bamboo: 'success',
    Bamboo_leaves: 'warning',
    shoot: 'danger',
  }[foodClass] || 'info'
}

function formatDateTime(value) {
  if (!value) return '-'
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

function formatDuration(seconds) {
  if (!seconds || seconds <= 0) return '0秒'

  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const remainSeconds = Math.round(seconds % 60)
  const parts = []

  if (hours > 0) parts.push(`${hours}时`)
  if (minutes > 0) parts.push(`${minutes}分`)
  if (remainSeconds > 0 || parts.length === 0) parts.push(`${remainSeconds}秒`)

  return parts.join('')
}

function handleFileChange(file) {
  selectedFile.value = file.raw
}

function handleFileRemove() {
  selectedFile.value = null
}

function resetResultState() {
  resultLoading.value = false
  resultVideoLoading.value = false
  resultVideoUrl.value = ''
  resultVideoMimeType.value = 'video/webm'
  resultError.value = ''
  resultSummary.value = []
  resultMeta.value = {
    filename: '',
    total_food_types: 0,
    total_sessions: 0,
    total_seconds: 0,
  }
}

async function submitUpload() {
  if (!selectedFile.value) return

  uploading.value = true
  try {
    const formData = new FormData()
    formData.append('file', selectedFile.value)
    if (targetDate.value) formData.append('target_date', targetDate.value)
    if (timeStart.value) formData.append('time_range_start', timeStart.value)
    if (timeEnd.value) formData.append('time_range_end', timeEnd.value)

    await uploadVideo(formData)
    ElMessage.success('上传成功，任务已加入处理队列')
    uploadRef.value?.clearFiles()
    selectedFile.value = null
    loadTasks()
  } catch (err) {
    ElMessage.error('上传失败: ' + (err.response?.data?.detail || err.message))
  } finally {
    uploading.value = false
  }
}

async function loadTasks() {
  loadingTasks.value = true
  try {
    const res = await getTaskList()
    tasks.value = res.data
  } catch {
    ElMessage.error('任务列表加载失败')
  } finally {
    loadingTasks.value = false
  }
}

async function pollProcessingTasks() {
  const processingIds = tasks.value
    .filter((task) => task.status === 'processing')
    .map((task) => task.id)

  for (const id of processingIds) {
    try {
      const res = await getTaskStatus(id)
      const index = tasks.value.findIndex((task) => task.id === id)
      if (index >= 0) {
        tasks.value[index].progress = res.data.progress
        tasks.value[index].status = res.data.status
        tasks.value[index].processed_frames = res.data.processed_frames
        tasks.value[index].total_frames = res.data.total_frames
        tasks.value[index].error_message = res.data.error_message
        if (res.data.status === 'failed' && res.data.error_message) {
          ElMessage.error(`任务失败: ${res.data.error_message}`)
        }
      }
    } catch {
      // ignore polling errors
    }
  }

  const pendingIds = tasks.value
    .filter((task) => task.status === 'pending')
    .map((task) => task.id)

  if (pendingIds.length > 0) loadTasks()
}

async function viewResult(task) {
  resetResultState()
  showResultDialog.value = true
  resultLoading.value = true
  resultMeta.value.filename = task.filename

  try {
    const res = await getTaskResult(task.id)
    const data = res.data

    resultMeta.value = {
      filename: data.filename,
      total_food_types: data.total_food_types || 0,
      total_sessions: data.total_sessions || 0,
      total_seconds: data.total_seconds || 0,
    }
    resultSummary.value = data.food_summary || []
    resultVideoMimeType.value = data.result_video_mime_type || 'video/webm'

    if (data.result_video_url) {
      resultVideoUrl.value = `${data.result_video_url}?t=${Date.now()}`
      resultVideoLoading.value = true
    } else {
      resultError.value = '结果视频文件不存在'
    }
  } catch (err) {
    resultError.value = err.response?.data?.detail || '结果加载失败'
  } finally {
    resultLoading.value = false
  }
}

function handleVideoLoaded() {
  resultVideoLoading.value = false
}

function handleVideoError() {
  resultVideoLoading.value = false
  resultError.value = '结果视频暂时无法播放，请稍后重试或重新执行该任务'
}

async function handleDelete(id) {
  try {
    await deleteTask(id)
    ElMessage.success('已删除')
    loadTasks()
  } catch {
    ElMessage.error('删除失败')
  }
}

onMounted(() => {
  loadTasks()
  pollTimer = setInterval(pollProcessingTasks, 3000)
})

onBeforeUnmount(() => {
  if (pollTimer) clearInterval(pollTimer)
})
</script>

<style scoped>
.upload-area {
  min-height: 500px;
}

.section-title {
  margin-bottom: 16px;
  font-size: 15px;
  font-weight: 600;
}

.upload-form {
  margin-top: 20px;
}

.submit-btn {
  width: 100%;
  margin-top: 8px;
  border-radius: 8px;
}

.task-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.upload-dragger :deep(.el-upload-dragger) {
  border-radius: 12px;
  border: 2px dashed #dcdfe6;
  padding: 40px 20px;
  transition: border-color 0.3s;
}

.upload-dragger :deep(.el-upload-dragger:hover) {
  border-color: #409eff;
}

.progress-ok {
  color: #67c23a;
}

.progress-failed {
  color: #f56c6c;
}

.progress-pending {
  color: #909399;
}

.result-dialog {
  min-height: 320px;
}

.result-panel {
  background: #f7f9fc;
  border: 1px solid #ebeef5;
  border-radius: 16px;
  padding: 18px;
}

.result-panel-header {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}

.result-panel-header h4 {
  margin: 0 0 6px;
  font-size: 16px;
  color: #303133;
}

.result-panel-header p {
  margin: 0;
  color: #909399;
  font-size: 13px;
}

.result-hint {
  color: #909399;
  font-size: 12px;
  white-space: nowrap;
}

.video-shell {
  background: #0f172a;
  border-radius: 14px;
  min-height: 380px;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.result-video {
  width: 100%;
  max-height: 520px;
  border-radius: 12px;
  background: #000;
}

.summary-panel {
  height: 100%;
}

.result-stat-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.result-stat-card {
  background: #fff;
  border-radius: 12px;
  padding: 14px 16px;
  border: 1px solid #ebeef5;
}

.result-stat-card strong {
  display: block;
  margin-top: 6px;
  font-size: 22px;
  color: #303133;
}

.result-stat-card-wide {
  grid-column: 1 / -1;
}

.result-stat-label {
  color: #909399;
  font-size: 12px;
}

.summary-time-range {
  display: flex;
  flex-direction: column;
  gap: 4px;
  color: #606266;
  line-height: 1.4;
}

@media (max-width: 1200px) {
  .video-shell {
    min-height: 300px;
  }
}
</style>
