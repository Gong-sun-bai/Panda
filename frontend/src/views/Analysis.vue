<template>
  <div class="analysis-page">
    <div class="page-header">
      <h2>📊 数据分析</h2>
      <p>进食种类与时长统计分析，支持日报/周报/月报导出</p>
    </div>

    <!-- Filter Bar -->
    <div class="panda-card" style="margin-bottom: 20px;">
      <el-form :inline="true">
        <el-form-item label="日期范围">
          <el-date-picker v-model="dateRange" type="daterange" range-separator="至"
            start-placeholder="开始日期" end-placeholder="结束日期" value-format="YYYY-MM-DD"
            style="width: 280px;" />
        </el-form-item>
        <el-form-item label="食物种类">
          <el-select v-model="foodFilter" placeholder="全部" clearable style="width: 140px;">
            <el-option v-for="(label, key) in FOOD_LABELS" :key="key" :label="label" :value="key" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="loadData" :icon="Search">查询</el-button>
        </el-form-item>
        <el-form-item>
          <el-radio-group v-model="reportType" @change="loadReport">
            <el-radio-button value="weekly">周报</el-radio-button>
            <el-radio-button value="monthly">月报</el-radio-button>
          </el-radio-group>
        </el-form-item>
      </el-form>
    </div>

    <!-- Charts -->
    <el-row :gutter="20">
      <el-col :span="16">
        <div class="panda-card">
          <h4 style="margin-bottom: 12px; font-size: 15px; font-weight: 600;">进食时长趋势</h4>
          <div ref="trendChartRef" style="height: 360px;"></div>
        </div>
      </el-col>
      <el-col :span="8">
        <div class="panda-card">
          <h4 style="margin-bottom: 12px; font-size: 15px; font-weight: 600;">食物占比</h4>
          <div ref="pieChartRef" style="height: 360px;"></div>
        </div>
      </el-col>
    </el-row>

    <!-- Data Table -->
    <div class="panda-card" style="margin-top: 20px;">
      <h4 style="margin-bottom: 12px; font-size: 15px; font-weight: 600;">进食记录明细</h4>
      <el-table :data="sessions" stripe style="width: 100%" empty-text="暂无数据" v-loading="loading">
        <el-table-column prop="food_class" label="食物种类" width="140">
          <template #default="{ row }">
            <el-tag :type="foodTagType(row.food_class)" size="small">{{ foodLabel(row.food_class) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="start_time" label="开始时间" width="180">
          <template #default="{ row }">{{ formatTime(row.start_time) }}</template>
        </el-table-column>
        <el-table-column prop="end_time" label="结束时间" width="180">
          <template #default="{ row }">{{ formatTime(row.end_time) }}</template>
        </el-table-column>
        <el-table-column prop="duration_seconds" label="持续时长" width="120">
          <template #default="{ row }">{{ formatDuration(row.duration_seconds) }}</template>
        </el-table-column>
        <el-table-column prop="source_type" label="数据来源" width="100">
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
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { Search } from '@element-plus/icons-vue'
import * as echarts from 'echarts'
import { getHistory, getReport } from '../api/analysis'

const FOOD_LABELS = { feeds: '饲料', Bamboo: '竹子', Bamboo_leaves: '竹叶', shoot: '竹笋' }
const FOOD_COLORS = { feeds: '#409eff', Bamboo: '#67c23a', Bamboo_leaves: '#e6a23c', shoot: '#f56c6c' }

const dateRange = ref([])
const foodFilter = ref('')
const reportType = ref('weekly')
const sessions = ref([])
const loading = ref(false)
const reportData = ref([])

const trendChartRef = ref(null)
const pieChartRef = ref(null)
let trendChart = null
let pieChart = null

function foodLabel(cls) { return FOOD_LABELS[cls] || cls }
function foodTagType(cls) {
  return { feeds: '', Bamboo: 'success', Bamboo_leaves: 'warning', shoot: 'danger' }[cls] || 'info'
}
function formatDuration(sec) {
  if (!sec || sec <= 0) return '0秒'
  const m = Math.floor(sec / 60)
  const s = Math.round(sec % 60)
  return m > 0 ? `${m}分${s}秒` : `${s}秒`
}
function formatTime(t) {
  if (!t) return '-'
  return new Date(t).toLocaleString('zh-CN', { hour12: false })
}

async function loadData() {
  loading.value = true
  try {
    const params = { page: 1, page_size: 100 }
    if (dateRange.value && dateRange.value.length === 2) {
      params.start_date = dateRange.value[0]
      params.end_date = dateRange.value[1]
    }
    if (foodFilter.value) params.food_class = foodFilter.value
    const res = await getHistory(params)
    sessions.value = res.data
  } catch { /* ignore */ }
  loading.value = false
}

async function loadReport() {
  try {
    const res = await getReport(reportType.value)
    reportData.value = res.data.data || []
    updateCharts()
  } catch { /* ignore */ }
}

function updateCharts() {
  // Group by date
  const dateMap = {}
  for (const item of reportData.value) {
    if (!dateMap[item.date]) dateMap[item.date] = {}
    dateMap[item.date][item.food_class] = item.total_seconds
  }
  const dates = Object.keys(dateMap).sort()
  const foods = Object.keys(FOOD_LABELS)

  // Trend chart
  if (trendChart) {
    trendChart.setOption({
      tooltip: { trigger: 'axis' },
      legend: { data: foods.map(f => foodLabel(f)), bottom: 0, textStyle: { fontSize: 12 } },
      xAxis: { type: 'category', data: dates, axisLabel: { fontSize: 11 } },
      yAxis: { type: 'value', name: '秒', axisLabel: { fontSize: 11 } },
      grid: { left: 50, right: 20, top: 20, bottom: 50 },
      series: foods.map(f => ({
        name: foodLabel(f),
        type: 'bar',
        stack: 'total',
        itemStyle: { color: FOOD_COLORS[f], borderRadius: [2, 2, 0, 0] },
        data: dates.map(d => Math.round((dateMap[d] || {})[f] || 0)),
      })),
    }, true)
  }

  // Pie chart
  if (pieChart) {
    const totals = {}
    for (const item of reportData.value) {
      totals[item.food_class] = (totals[item.food_class] || 0) + item.total_seconds
    }
    const pieData = Object.entries(totals).map(([k, v]) => ({
      name: foodLabel(k), value: Math.round(v), itemStyle: { color: FOOD_COLORS[k] },
    }))
    pieChart.setOption({
      tooltip: { trigger: 'item', formatter: '{b}: {c}秒 ({d}%)' },
      series: [{
        type: 'pie', radius: ['35%', '65%'],
        padAngle: 3, itemStyle: { borderRadius: 6 },
        label: { show: true, formatter: '{b}\n{d}%', fontSize: 12 },
        data: pieData.length > 0 ? pieData : [{ name: '暂无数据', value: 1, itemStyle: { color: '#e4e7ed' } }],
      }],
    }, true)
  }
}

function handleResize() { trendChart?.resize(); pieChart?.resize() }

onMounted(() => {
  trendChart = echarts.init(trendChartRef.value)
  pieChart = echarts.init(pieChartRef.value)
  loadData()
  loadReport()
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  trendChart?.dispose()
  pieChart?.dispose()
})
</script>
