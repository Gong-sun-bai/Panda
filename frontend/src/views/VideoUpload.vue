<template>
  <div class="upload-page">
    <div class="page-header">
      <h2>📤 视频检测</h2>
      <p>上传视频文件进行离线检测，补充缺失时段的进食记录</p>
    </div>

    <el-row :gutter="20">
      <!-- Upload Area -->
      <el-col :span="10">
        <div class="panda-card upload-area">
          <h4 style="margin-bottom: 16px; font-size: 15px; font-weight: 600;">上传视频</h4>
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

          <el-form label-width="90px" style="margin-top: 20px;" size="default">
            <el-form-item label="补充日期">
              <el-date-picker v-model="targetDate" type="date" placeholder="选择日期" value-format="YYYY-MM-DD"
                style="width: 100%;" />
            </el-form-item>
            <el-form-item label="时段开始">
              <el-time-picker v-model="timeStart" placeholder="开始时间" value-format="HH:mm:ss" style="width: 100%;" />
            </el-form-item>
            <el-form-item label="时段结束">
              <el-time-picker v-model="timeEnd" placeholder="结束时间" value-format="HH:mm:ss" style="width: 100%;" />
            </el-form-item>
          </el-form>

          <el-button type="primary" size="large" @click="submitUpload" :loading="uploading"
            :disabled="!selectedFile" style="width: 100%; margin-top: 8px; border-radius: 8px;">
            {{ uploading ? '上传中...' : '开始上传检测' }}
          </el-button>
        </div>
      </el-col>

      <!-- Task List -->
      <el-col :span="14">
        <div class="panda-card">
          <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px;">
            <h4 style="font-size: 15px; font-weight: 600;">检测任务列表</h4>
            <el-button size="small" @click="loadTasks" :icon="Refresh">刷新</el-button>
          </div>

          <el-table :data="tasks" stripe style="width: 100%" empty-text="暂无任务" v-loading="loadingTasks">
            <el-table-column prop="filename" label="文件名" min-width="150" show-overflow-tooltip />
            <el-table-column prop="file_size_mb" label="大小" width="80">
              <template #default="{ row }">{{ row.file_size_mb ? row.file_size_mb.toFixed(1) + 'MB' : '-' }}</template>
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
                <span v-else-if="row.status === 'done'" style="color: #67c23a;">✓ 完成</span>
                <span v-else-if="row.status === 'failed'" style="color: #f56c6c;">✗ 失败</span>
                <span v-else style="color: #909399;">等待中</span>
              </template>
            </el-table-column>
            <el-table-column prop="created_at" label="创建时间" width="160">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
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

    <!-- Result Video Dialog -->
    <el-dialog v-model="showResultDialog" title="检测结果视频" width="70%" destroy-on-close>
      <video v-if="resultVideoUrl" :src="resultVideoUrl" controls style="width: 100%; border-radius: 8px;" />
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, UploadFilled } from '@element-plus/icons-vue'
import { uploadVideo, getTaskList, getTaskStatus, deleteTask } from '../api/video'

const uploadRef = ref(null)
const selectedFile = ref(null)
const uploading = ref(false)
const targetDate = ref('')
const timeStart = ref('')
const timeEnd = ref('')

const tasks = ref([])
const loadingTasks = ref(false)
const showResultDialog = ref(false)
const resultVideoUrl = ref('')

let pollTimer = null

function statusType(s) {
  return { pending: 'info', processing: 'warning', done: 'success', failed: 'danger' }[s] || 'info'
}
function statusLabel(s) {
  return { pending: '等待中', processing: '处理中', done: '已完成', failed: '失败' }[s] || s
}
function formatTime(t) {
  if (!t) return '-'
  return new Date(t).toLocaleString('zh-CN', { hour12: false })
}

function handleFileChange(file) { selectedFile.value = file.raw }
function handleFileRemove() { selectedFile.value = null }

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
  } catch { /* ignore */ }
  loadingTasks.value = false
}

async function pollProcessingTasks() {
  const processingIds = tasks.value.filter(t => t.status === 'processing').map(t => t.id)
  for (const id of processingIds) {
    try {
      const res = await getTaskStatus(id)
      const idx = tasks.value.findIndex(t => t.id === id)
      if (idx >= 0) {
        tasks.value[idx].progress = res.data.progress
        tasks.value[idx].status = res.data.status
        tasks.value[idx].processed_frames = res.data.processed_frames
        tasks.value[idx].total_frames = res.data.total_frames
      }
    } catch { /* ignore */ }
  }
  // Also check if pending tasks became processing
  const pendingIds = tasks.value.filter(t => t.status === 'pending').map(t => t.id)
  if (pendingIds.length > 0) loadTasks()
}

function viewResult(task) {
  resultVideoUrl.value = `/api/video/tasks/${task.id}/result-video`
  showResultDialog.value = true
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
.upload-area { min-height: 500px; }
.upload-dragger :deep(.el-upload-dragger) {
  border-radius: 12px;
  border: 2px dashed #dcdfe6;
  padding: 40px 20px;
  transition: border-color 0.3s;
}
.upload-dragger :deep(.el-upload-dragger:hover) {
  border-color: #409eff;
}
</style>
