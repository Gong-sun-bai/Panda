<template>
  <div class="dashboard">
    <div class="page-header">
      <h2>🐼 仪表盘</h2>
      <p>今日熊猫进食概览与系统状态</p>
    </div>

    <!-- Stat Cards -->
    <el-row :gutter="20" class="stat-row">
      <el-col :span="6" v-for="stat in statCards" :key="stat.label">
        <div class="panda-card stat-card">
          <div class="stat-icon" :style="{ background: stat.bg }">
            <el-icon :size="28" :color="stat.color"><component :is="stat.icon" /></el-icon>
          </div>
          <div class="stat-info">
            <div class="stat-value" :style="{ color: stat.color }">{{ stat.value }}</div>
            <div class="stat-label">{{ stat.label }}</div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- Charts Row -->
    <el-row :gutter="20" style="margin-top: 20px;">
      <el-col :span="14">
        <div class="panda-card">
          <h3 style="margin-bottom: 16px; font-size: 16px;">今日进食时长分布</h3>
          <div ref="barChartRef" style="height: 320px;"></div>
        </div>
      </el-col>
      <el-col :span="10">
        <div class="panda-card">
          <h3 style="margin-bottom: 16px; font-size: 16px;">食物种类占比</h3>
          <div ref="pieChartRef" style="height: 320px;"></div>
        </div>
      </el-col>
    </el-row>

    <!-- Recent Sessions -->
    <div class="panda-card" style="margin-top: 20px;">
      <h3 style="margin-bottom: 16px; font-size: 16px;">最近进食记录</h3>
      <el-table :data="recentSessions" stripe style="width: 100%" empty-text="暂无进食记录">
        <el-table-column prop="food_class" label="食物种类" width="150">
          <template #default="{ row }">
            <el-tag :type="foodTagType(row.food_class)" size="small">{{ foodLabel(row.food_class) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="start_time" label="开始时间" width="200">
          <template #default="{ row }">{{ formatTime(row.start_time) }}</template>
        </el-table-column>
        <el-table-column prop="end_time" label="结束时间" width="200">
          <template #default="{ row }">{{ formatTime(row.end_time) }}</template>
        </el-table-column>
        <el-table-column prop="duration_seconds" label="持续时长" width="120">
          <template #default="{ row }">{{ formatDuration(row.duration_seconds) }}</template>
        </el-table-column>
        <el-table-column prop="source_type" label="来源" width="100">
          <template #default="{ row }">
            <el-tag :type="row.source_type === 'realtime' ? 'success' : 'info'" size="small">
              {{ row.source_type === 'realtime' ? '实时' : '上传' }}
            </el-tag>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onBeforeUnmount, computed } from 'vue'
import * as echarts from 'echarts'
import { getTodaySummary, getHistory } from '../api/analysis'

const FOOD_LABELS = { feeds: '饲料', Bamboo: '竹子', Bamboo_leaves: '竹叶', shoot: '竹笋' }
const FOOD_COLORS = { feeds: '#409eff', Bamboo: '#67c23a', Bamboo_leaves: '#e6a23c', shoot: '#f56c6c' }

const barChartRef = ref(null)
const pieChartRef = ref(null)
let barChart = null
let pieChart = null

const todaySummary = ref([])
const recentSessions = ref([])

const statCards = computed(() => {
  const total = todaySummary.value.reduce((s, i) => s + i.total_seconds, 0)
  const types = todaySummary.value.length
  const sessions = todaySummary.value.reduce((s, i) => s + i.session_count, 0)
  return [
    { label: '今日总进食时长', value: formatDuration(total), icon: 'Timer', color: '#409eff', bg: 'rgba(64,158,255,0.1)' },
    { label: '进食食物种类', value: `${types} 种`, icon: 'Dish', color: '#67c23a', bg: 'rgba(103,194,58,0.1)' },
    { label: '进食次数', value: `${sessions} 次`, icon: 'TrendCharts', color: '#e6a23c', bg: 'rgba(230,162,60,0.1)' },
    { label: '系统状态', value: '运行中', icon: 'CircleCheck', color: '#67c23a', bg: 'rgba(103,194,58,0.1)' },
  ]
})

function foodLabel(cls) { return FOOD_LABELS[cls] || cls }
function foodTagType(cls) {
  const map = { feeds: '', Bamboo: 'success', Bamboo_leaves: 'warning', shoot: 'danger' }
  return map[cls] || 'info'
}
function formatDuration(sec) {
  if (!sec || sec <= 0) return '0秒'
  const hours = Math.floor(sec / 3600)
  const minutes = Math.floor((sec % 3600) / 60)
  const seconds = Math.round(sec % 60)
  const parts = []
  if (hours > 0) parts.push(`${hours}时`)
  if (minutes > 0) parts.push(`${minutes}分`)
  if (seconds > 0 || parts.length === 0) parts.push(`${seconds}秒`)
  return parts.join('')
}
function formatTime(t) {
  if (!t) return '-'
  return new Date(t).toLocaleString('zh-CN', { hour12: false })
}

function pickChartUnit(maxSeconds) {
  if (maxSeconds >= 3600) {
    return { key: 'hour', name: '小时', divisor: 3600 }
  }
  if (maxSeconds >= 60) {
    return { key: 'minute', name: '分钟', divisor: 60 }
  }
  return { key: 'second', name: '秒', divisor: 1 }
}

function convertSeconds(value, unit) {
  if (!value) return 0
  const converted = value / unit.divisor
  return Number((unit.divisor === 1 ? converted : converted.toFixed(1)))
}

function formatAxisValue(value, unit) {
  if (unit.divisor === 1) return `${Math.round(value)}`
  if (Number.isInteger(value)) return `${value}`
  return value.toFixed(1)
}

function initCharts() {
  const maxSeconds = Math.max(...todaySummary.value.map(i => i.total_seconds || 0), 0)
  const chartUnit = pickChartUnit(maxSeconds)

  // Bar chart
  barChart = echarts.init(barChartRef.value)
  barChart.setOption({
    tooltip: {
      trigger: 'axis',
      formatter(params) {
        if (!params.length) return ''
        const item = todaySummary.value[params[0].dataIndex]
        return `${item ? foodLabel(item.food_class) : params[0].axisValue}<br>${formatDuration(item?.total_seconds || 0)}`
      },
    },
    xAxis: {
      type: 'category',
      data: todaySummary.value.map(i => foodLabel(i.food_class)),
      axisLabel: { fontSize: 13 },
    },
    yAxis: {
      type: 'value',
      name: chartUnit.name,
      axisLabel: {
        fontSize: 12,
        formatter: (value) => formatAxisValue(value, chartUnit),
      },
    },
    series: [{
      type: 'bar',
      data: todaySummary.value.map(i => ({
        value: convertSeconds(i.total_seconds, chartUnit),
        itemStyle: { color: FOOD_COLORS[i.food_class] || '#409eff', borderRadius: [6, 6, 0, 0] },
      })),
      barWidth: '40%',
    }],
    grid: { left: 50, right: 20, top: 30, bottom: 30 },
  })

  // Pie chart
  pieChart = echarts.init(pieChartRef.value)
  const pieData = todaySummary.value.map(i => ({
    name: foodLabel(i.food_class),
    value: Math.round(i.total_seconds || 0),
    itemStyle: { color: FOOD_COLORS[i.food_class] },
  }))
  pieChart.setOption({
    tooltip: {
      trigger: 'item',
      formatter(params) {
        return `${params.name}: ${formatDuration(params.value)} (${params.percent}%)`
      },
    },
    legend: { bottom: 0, textStyle: { fontSize: 12 } },
    series: [{
      type: 'pie',
      radius: ['40%', '70%'],
      avoidLabelOverlap: true,
      padAngle: 3,
      itemStyle: { borderRadius: 6 },
      label: {
        show: true,
        formatter(params) {
          return `${params.name}\n${formatDuration(params.value)}`
        },
        fontSize: 12,
      },
      data: pieData.length > 0 ? pieData : [{ name: '暂无数据', value: 1, itemStyle: { color: '#e4e7ed' } }],
    }],
  })
}

onMounted(async () => {
  try {
    const [summaryRes, historyRes] = await Promise.all([
      getTodaySummary(),
      getHistory({ page: 1, page_size: 10 }),
    ])
    todaySummary.value = summaryRes.data
    recentSessions.value = historyRes.data
  } catch { /* ignore */ }
  initCharts()
  window.addEventListener('resize', handleResize)
})

function handleResize() {
  barChart?.resize()
  pieChart?.resize()
}

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  barChart?.dispose()
  pieChart?.dispose()
})
</script>

<style scoped>
.stat-row { margin-bottom: 4px; }
.stat-card {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 20px 24px;
}
.stat-icon {
  width: 56px;
  height: 56px;
  border-radius: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.stat-info { flex: 1; }
.stat-value {
  font-size: 26px;
  font-weight: 700;
  line-height: 1.2;
}
.stat-label {
  font-size: 13px;
  color: var(--panda-text-secondary);
  margin-top: 4px;
}
</style>
