<template>
  <div class="alerts-page">
    <div class="page-header">
      <h2>🔔 预警中心</h2>
      <p>系统预警消息，包括进食异常、库存不足等提醒</p>
    </div>

    <!-- Filter -->
    <div class="panda-card" style="margin-bottom: 20px;">
      <el-form :inline="true">
        <el-form-item label="状态">
          <el-select v-model="readFilter" placeholder="全部" clearable style="width: 120px;" @change="loadAlerts">
            <el-option label="未读" :value="false" />
            <el-option label="已读" :value="true" />
          </el-select>
        </el-form-item>
        <el-form-item label="类型">
          <el-select v-model="typeFilter" placeholder="全部" clearable style="width: 180px;" @change="loadAlerts">
            <el-option v-for="(label, key) in ALERT_LABELS" :key="key" :label="label" :value="key" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button @click="loadAlerts" :icon="Refresh">刷新</el-button>
        </el-form-item>
      </el-form>
    </div>

    <!-- Alert List -->
    <div class="panda-card">
      <el-table :data="alerts" stripe style="width: 100%" empty-text="暂无预警" v-loading="loading">
        <el-table-column width="50">
          <template #default="{ row }">
            <span v-if="!row.is_read" class="unread-dot"></span>
          </template>
        </el-table-column>
        <el-table-column prop="alert_type" label="类型" width="160">
          <template #default="{ row }">
            <el-tag :type="alertTagType(row.alert_type)" size="small">
              {{ alertLabel(row.alert_type) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="message" label="内容" min-width="300" show-overflow-tooltip />
        <el-table-column prop="triggered_at" label="触发时间" width="180">
          <template #default="{ row }">{{ formatTime(row.triggered_at) }}</template>
        </el-table-column>
        <el-table-column prop="is_read" label="状态" width="80">
          <template #default="{ row }">
            <el-tag :type="row.is_read ? 'info' : 'danger'" size="small">
              {{ row.is_read ? '已读' : '未读' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button v-if="!row.is_read" type="primary" size="small" text @click="handleAck(row.id)">
              标记已读
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { getAlerts, acknowledgeAlert } from '../api/alerts'

const ALERT_LABELS = {
  no_eating_long: '长期未进食',
  eating_duration_abnormal: '进食时长异常',
  waste_too_much: '废弃量过多',
  stock_low: '库存不足',
  video_gap: '视频缺失',
  feeding_reminder: '喂养提醒',
}

const alerts = ref([])
const loading = ref(false)
const readFilter = ref(null)
const typeFilter = ref('')

function alertLabel(type) { return ALERT_LABELS[type] || type }
function alertTagType(type) {
  const map = { no_eating_long: 'danger', eating_duration_abnormal: 'warning', waste_too_much: 'warning', stock_low: 'danger', video_gap: 'info', feeding_reminder: '' }
  return map[type] || 'info'
}
function formatTime(t) {
  if (!t) return '-'
  return new Date(t).toLocaleString('zh-CN', { hour12: false })
}

async function loadAlerts() {
  loading.value = true
  try {
    const params = {}
    if (readFilter.value !== null && readFilter.value !== '') params.is_read = readFilter.value
    if (typeFilter.value) params.alert_type = typeFilter.value
    const res = await getAlerts(params)
    alerts.value = res.data
  } catch { /* ignore */ }
  loading.value = false
}

async function handleAck(id) {
  try {
    await acknowledgeAlert(id)
    ElMessage.success('已确认')
    loadAlerts()
  } catch { ElMessage.error('操作失败') }
}

onMounted(() => { loadAlerts() })
</script>

<style scoped>
.unread-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #f56c6c;
  box-shadow: 0 0 6px rgba(245, 108, 108, 0.5);
}
</style>
