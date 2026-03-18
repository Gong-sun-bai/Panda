<template>
  <div class="analysis-page">
    <div class="page-header">
      <h2>📊 数据分析</h2>
      <p>进食种类与时长统计分析，支持周报、月报 PDF 预览与导出</p>
    </div>

    <div class="panda-card filter-card">
      <el-form :inline="true">
        <el-form-item label="日期范围">
          <el-date-picker
            v-model="dateRange"
            type="daterange"
            range-separator="至"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            value-format="YYYY-MM-DD"
            @change="loadAll"
            style="width: 280px;"
          />
        </el-form-item>
        <el-form-item label="食物种类">
          <el-select v-model="foodFilter" placeholder="全部" clearable style="width: 140px;" @change="loadAll">
            <el-option v-for="(label, key) in FOOD_LABELS" :key="key" :label="label" :value="key" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="loadAll" :icon="Search">查询</el-button>
          <el-button @click="resetFilters" :icon="RefreshRight">重置</el-button>
        </el-form-item>
        <el-form-item label="报表类型">
          <el-radio-group v-model="reportType" @change="loadReport">
            <el-radio-button label="weekly">周报</el-radio-button>
            <el-radio-button label="monthly">月报</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item>
          <el-button @click="previewPdf" :icon="View">
            查看 PDF
          </el-button>
          <el-button type="success" @click="downloadPdf" :icon="Download">
            导出 PDF
          </el-button>
        </el-form-item>
      </el-form>
    </div>

    <el-row :gutter="20" class="summary-row">
      <el-col :span="8">
        <div class="panda-card summary-card">
          <span class="summary-label">报表区间</span>
          <strong>{{ reportMeta.start_date }} 至 {{ reportMeta.end_date }}</strong>
        </div>
      </el-col>
      <el-col :span="8">
        <div class="panda-card summary-card">
          <span class="summary-label">总进食时长</span>
          <strong>{{ formatDuration(reportMeta.total_seconds) }}</strong>
        </div>
      </el-col>
      <el-col :span="8">
        <div class="panda-card summary-card">
          <span class="summary-label">总进食次数</span>
          <strong>{{ reportMeta.total_sessions }}</strong>
        </div>
      </el-col>
    </el-row>

    <el-row :gutter="20">
      <el-col :span="16">
        <div class="panda-card">
          <h4 class="section-title">进食时长趋势</h4>
          <div ref="trendChartRef" style="height: 360px;"></div>
        </div>
      </el-col>
      <el-col :span="8">
        <div class="panda-card">
          <h4 class="section-title">食物占比</h4>
          <div ref="pieChartRef" style="height: 360px;"></div>
        </div>
      </el-col>
    </el-row>

    <div class="panda-card" style="margin-top: 20px;">
      <h4 class="section-title">进食记录明细</h4>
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
import { ref, reactive, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { Download, RefreshRight, Search, View } from '@element-plus/icons-vue'
import * as echarts from 'echarts'
import { getHistory, getReport, getReportPdf } from '../api/analysis'

const FOOD_LABELS = {
  feeds: '饲料',
  Bamboo: '竹子',
  Bamboo_leaves: '竹叶',
  shoot: '竹笋',
}

const FOOD_COLORS = {
  feeds: '#409eff',
  Bamboo: '#67c23a',
  Bamboo_leaves: '#e6a23c',
  shoot: '#f56c6c',
}

const dateRange = ref([])
const foodFilter = ref('')
const reportType = ref('weekly')
const sessions = ref([])
const loading = ref(false)
const reportData = ref([])
const reportMeta = reactive({
  start_date: '-',
  end_date: '-',
  total_seconds: 0,
  total_sessions: 0,
  food_totals: [],
})

const trendChartRef = ref(null)
const pieChartRef = ref(null)
let trendChart = null
let pieChart = null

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

function formatTime(value) {
  if (!value) return '-'
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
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

function buildHistoryParams() {
  const params = { page: 1, page_size: 200 }
  if (dateRange.value && dateRange.value.length === 2) {
    params.start_date = dateRange.value[0]
    params.end_date = dateRange.value[1]
  }
  if (foodFilter.value) params.food_class = foodFilter.value
  return params
}

function buildReportParams() {
  const params = { report_type: reportType.value }
  if (dateRange.value && dateRange.value.length === 2) {
    params.start_date = dateRange.value[0]
    params.end_date = dateRange.value[1]
  }
  if (foodFilter.value) params.food_class = foodFilter.value
  return params
}

async function loadData() {
  loading.value = true
  try {
    const res = await getHistory(buildHistoryParams())
    sessions.value = res.data
  } catch {
    ElMessage.error('明细数据加载失败')
  } finally {
    loading.value = false
  }
}

async function loadReport() {
  try {
    const res = await getReport(buildReportParams())
    reportData.value = res.data.data || []
    reportMeta.start_date = res.data.start_date || '-'
    reportMeta.end_date = res.data.end_date || '-'
    reportMeta.total_seconds = res.data.total_seconds || 0
    reportMeta.total_sessions = res.data.total_sessions || 0
    reportMeta.food_totals = res.data.food_totals || []
    updateCharts()
  } catch {
    ElMessage.error('报表数据加载失败')
  }
}

async function loadAll() {
  await Promise.all([loadData(), loadReport()])
}

function resetFilters() {
  dateRange.value = []
  foodFilter.value = ''
  loadAll()
}

function updateCharts() {
  const dateMap = {}
  for (const item of reportData.value) {
    if (!dateMap[item.date]) dateMap[item.date] = {}
    dateMap[item.date][item.food_class] = item.total_seconds
  }

  const dates = Object.keys(dateMap).sort()
  const foods = Object.keys(FOOD_LABELS)
  const trendMaxSeconds = Math.max(
    ...reportData.value.map((item) => item.total_seconds || 0),
    0
  )
  const trendUnit = pickChartUnit(trendMaxSeconds)

  trendChart?.setOption(
    {
      tooltip: {
        trigger: 'axis',
        formatter(params) {
          if (!params.length) return ''
          const day = params[0].axisValue
          const lines = [`<strong>${day}</strong>`]
          for (const item of params) {
            const food = foods[item.seriesIndex]
            const rawSeconds = (dateMap[day] || {})[food] || 0
            lines.push(`${item.marker}${item.seriesName}: ${formatDuration(rawSeconds)}`)
          }
          return lines.join('<br>')
        },
      },
      legend: {
        data: foods.map((food) => foodLabel(food)),
        bottom: 0,
        textStyle: { fontSize: 12 },
      },
      xAxis: {
        type: 'category',
        data: dates,
        axisLabel: { fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        name: trendUnit.name,
        axisLabel: {
          fontSize: 11,
          formatter: (value) => formatAxisValue(value, trendUnit),
        },
      },
      grid: { left: 50, right: 20, top: 20, bottom: 50 },
      series: foods.map((food) => ({
        name: foodLabel(food),
        type: 'bar',
        stack: 'total',
        itemStyle: {
          color: FOOD_COLORS[food],
          borderRadius: [2, 2, 0, 0],
        },
        data: dates.map((day) => convertSeconds((dateMap[day] || {})[food] || 0, trendUnit)),
      })),
    },
    true
  )

  const pieData = reportMeta.food_totals.map((item) => ({
    name: foodLabel(item.food_class),
    value: Math.round(item.total_seconds),
    itemStyle: { color: FOOD_COLORS[item.food_class] },
  }))

  pieChart?.setOption(
    {
      tooltip: {
        trigger: 'item',
        formatter(params) {
          return `${params.name}: ${formatDuration(params.value)} (${params.percent}%)`
        },
      },
      series: [
        {
          type: 'pie',
          radius: ['35%', '65%'],
          padAngle: 3,
          itemStyle: { borderRadius: 6 },
          label: {
            show: true,
            fontSize: 12,
            formatter(params) {
              return `${params.name}\n${formatDuration(params.value)}`
            },
          },
          data:
            pieData.length > 0
              ? pieData
              : [{ name: '暂无数据', value: 1, itemStyle: { color: '#e4e7ed' } }],
        },
      ],
    },
    true
  )
}

async function fetchReportPdfUrl() {
  const res = await getReportPdf(buildReportParams())
  return URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }))
}

function buildPdfFilename() {
  const reportLabel = reportType.value === 'weekly' ? '周报' : '月报'
  return `熊猫进食${reportLabel}-${reportMeta.start_date}-${reportMeta.end_date}.pdf`
}

async function previewPdf() {
  try {
    const url = await fetchReportPdfUrl()
    const preview = window.open(url, '_blank')
    if (!preview) {
      URL.revokeObjectURL(url)
      ElMessage.error('浏览器拦截了弹窗，请允许弹窗后重试')
      return
    }
    setTimeout(() => URL.revokeObjectURL(url), 60000)
  } catch (err) {
    if (usePrintFallback(err, '已切换为浏览器打印预览')) return
    ElMessage.error('PDF 预览失败')
  }
}

async function downloadPdf() {
  try {
    const url = await fetchReportPdfUrl()
    const link = document.createElement('a')
    link.href = url
    link.download = buildPdfFilename()
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 2000)
  } catch (err) {
    if (usePrintFallback(err, '已打开浏览器打印页，可另存为 PDF')) return
    ElMessage.error('PDF 导出失败')
  }
}

function usePrintFallback(err, message) {
  if (err?.response?.status !== 503) return false
  ElMessage.warning(`后端 PDF 依赖未安装，${message}`)
  openPrintPreview()
  return true
}

function openPrintPreview() {
  const preview = window.open('', '_blank')
  if (!preview) {
    ElMessage.error('浏览器拦截了弹窗，请允许弹窗后重试')
    return
  }

  const reportTitle = reportType.value === 'weekly' ? '周报' : '月报'
  const trendImage = trendChart
    ? trendChart.getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: '#ffffff' })
    : ''
  const pieImage = pieChart
    ? pieChart.getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: '#ffffff' })
    : ''
  const totalRows = reportMeta.food_totals
    .map(
      (item) => `
        <tr>
          <td>${foodLabel(item.food_class)}</td>
          <td>${formatDuration(item.total_seconds)}</td>
          <td>${item.count}</td>
        </tr>
      `
    )
    .join('')

  const detailRows = reportData.value
    .map(
      (item) => `
        <tr>
          <td>${item.date}</td>
          <td>${foodLabel(item.food_class)}</td>
          <td>${formatDuration(item.total_seconds)}</td>
          <td>${item.count}</td>
        </tr>
      `
    )
    .join('')

  preview.document.write(`
    <!DOCTYPE html>
    <html lang="zh-CN">
      <head>
        <meta charset="UTF-8" />
        <title>${reportTitle} PDF 预览</title>
        <style>
          body { font-family: "Microsoft YaHei", sans-serif; margin: 32px; color: #1f2937; }
          h1 { margin: 0 0 8px; font-size: 26px; }
          p { margin: 4px 0; color: #4b5563; }
          .summary { display: flex; gap: 16px; margin: 24px 0; }
          .card { flex: 1; border: 1px solid #dbe3ef; border-radius: 12px; padding: 16px; background: #f8fbff; }
          .card span { display: block; color: #6b7280; font-size: 12px; margin-bottom: 6px; }
          .card strong { font-size: 22px; }
          .chart-grid { display: grid; grid-template-columns: 1.3fr 1fr; gap: 18px; margin-top: 20px; }
          .chart-card { border: 1px solid #dbe3ef; border-radius: 12px; padding: 14px; background: #ffffff; }
          .chart-card h2 { margin: 0 0 10px; font-size: 16px; }
          .chart-card img { width: 100%; display: block; }
          table { width: 100%; border-collapse: collapse; margin-top: 14px; }
          th, td { border: 1px solid #dbe3ef; padding: 10px 12px; text-align: left; font-size: 13px; }
          th { background: #eef5ff; }
          .section { margin-top: 28px; }
        </style>
      </head>
      <body>
        <h1>熊猫进食${reportTitle}</h1>
        <p>报表区间：${reportMeta.start_date} 至 ${reportMeta.end_date}</p>
        <p>筛选食物：${foodFilter.value ? foodLabel(foodFilter.value) : '全部'}</p>
        <div class="summary">
          <div class="card">
            <span>总进食时长</span>
            <strong>${formatDuration(reportMeta.total_seconds)}</strong>
          </div>
          <div class="card">
            <span>总进食次数</span>
            <strong>${reportMeta.total_sessions}</strong>
          </div>
        </div>
        ${
          trendImage || pieImage
            ? `
        <div class="chart-grid">
          <div class="chart-card">
            <h2>进食时长趋势</h2>
            ${trendImage ? `<img src="${trendImage}" alt="进食时长趋势图" />` : '<p>暂无图表数据</p>'}
          </div>
          <div class="chart-card">
            <h2>食物占比</h2>
            ${pieImage ? `<img src="${pieImage}" alt="食物占比饼图" />` : '<p>暂无图表数据</p>'}
          </div>
        </div>
        `
            : ''
        }
        <div class="section">
          <h2>食物汇总</h2>
          <table>
            <thead>
              <tr><th>食物</th><th>累计时长</th><th>次数</th></tr>
            </thead>
            <tbody>${totalRows || '<tr><td colspan="3">暂无数据</td></tr>'}</tbody>
          </table>
        </div>
        <div class="section">
          <h2>日报明细</h2>
          <table>
            <thead>
              <tr><th>日期</th><th>食物</th><th>累计时长</th><th>次数</th></tr>
            </thead>
            <tbody>${detailRows || '<tr><td colspan="4">暂无数据</td></tr>'}</tbody>
          </table>
        </div>
      </body>
    </html>
  `)
  preview.document.close()
  preview.onload = () => {
    setTimeout(() => preview.print(), 300)
  }
}

function handleResize() {
  trendChart?.resize()
  pieChart?.resize()
}

onMounted(() => {
  trendChart = echarts.init(trendChartRef.value)
  pieChart = echarts.init(pieChartRef.value)
  loadAll()
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  trendChart?.dispose()
  pieChart?.dispose()
})
</script>

<style scoped>
.filter-card {
  margin-bottom: 20px;
}

.summary-row {
  margin-bottom: 20px;
}

.summary-card {
  min-height: 108px;
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.summary-label {
  color: #909399;
  font-size: 13px;
  margin-bottom: 8px;
}

.summary-card strong {
  font-size: 24px;
  color: #303133;
}

.section-title {
  margin-bottom: 12px;
  font-size: 15px;
  font-weight: 600;
}
</style>
