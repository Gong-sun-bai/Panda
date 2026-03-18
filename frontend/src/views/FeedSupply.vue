<template>
  <div class="feed-supply-page">
    <div class="page-header">
      <h2>📦 进料管理</h2>
      <p>记录进货、投料和废弃情况，联动更新仓库库存</p>
    </div>

    <el-row :gutter="20">
      <el-col :span="8">
        <div class="panda-card">
          <h4 class="section-title">{{ editingId ? '编辑记录' : '新增仓库记录' }}</h4>
          <el-form :model="form" label-width="88px" size="default">
            <el-form-item label="操作日期">
              <el-date-picker
                v-model="form.supply_date"
                type="date"
                placeholder="选择日期"
                value-format="YYYY-MM-DD"
                style="width: 100%;"
              />
            </el-form-item>
            <el-form-item label="食物种类">
              <el-select v-model="form.food_class" placeholder="选择食物" style="width: 100%;">
                <el-option v-for="(label, key) in FOOD_LABELS" :key="key" :label="label" :value="key" />
              </el-select>
            </el-form-item>
            <el-form-item label="操作类型">
              <el-select v-model="form.operation_type" placeholder="选择操作" style="width: 100%;">
                <el-option
                  v-for="item in OPERATION_OPTIONS"
                  :key="item.value"
                  :label="item.label"
                  :value="item.value"
                />
              </el-select>
            </el-form-item>
            <el-form-item label="数量(kg)">
              <el-input-number
                v-model="form.amount_kg"
                :min="0.1"
                :precision="1"
                :step="0.5"
                style="width: 100%;"
              />
            </el-form-item>
            <el-form-item label="操作人">
              <el-input v-model="form.operator_name" placeholder="饲养员姓名" />
            </el-form-item>
            <el-form-item label="备注">
              <el-input v-model="form.notes" type="textarea" :rows="2" placeholder="备注信息" />
            </el-form-item>
            <el-form-item>
              <el-button type="primary" @click="submitRecord" style="width: 100%;">
                {{ editingId ? '保存修改' : '添加记录' }}
              </el-button>
              <el-button
                v-if="editingId"
                @click="cancelEdit"
                style="width: 100%; margin-top: 8px; margin-left: 0;"
              >
                取消编辑
              </el-button>
            </el-form-item>
          </el-form>
        </div>

        <div class="panda-card" style="margin-top: 20px;">
          <div class="inventory-header">
            <h4 class="section-title" style="margin-bottom: 0;">食物库存</h4>
            <el-button size="small" text @click="loadInventory">刷新</el-button>
          </div>
          <div v-if="inventory.length > 0" class="inventory-list">
            <div v-for="item in inventory" :key="item.food_class" class="inventory-item">
              <div class="inventory-food">
                <el-tag :type="foodTagType(item.food_class)" size="small">
                  {{ foodLabel(item.food_class) }}
                </el-tag>
                <span class="inventory-threshold">阈值 {{ item.low_threshold_kg }} kg</span>
              </div>
              <div class="inventory-stock">
                <span :class="{ 'stock-low': item.current_stock_kg < item.low_threshold_kg }">
                  {{ item.current_stock_kg }} kg
                </span>
              </div>
            </div>
          </div>
          <el-empty v-else description="暂无库存数据" :image-size="60" />
        </div>
      </el-col>

      <el-col :span="16">
        <div class="panda-card">
          <div class="table-header">
            <h4 class="section-title" style="margin-bottom: 0;">仓库记录</h4>
            <div class="table-actions">
              <el-date-picker
                v-model="searchDate"
                type="date"
                placeholder="按日期查找"
                value-format="YYYY-MM-DD"
                clearable
                style="width: 160px;"
              />
              <el-button type="primary" @click="handleSearch">搜索</el-button>
              <el-button @click="resetSearch">重置</el-button>
              <el-button @click="loadRecords" :icon="Refresh">刷新</el-button>
            </div>
          </div>

          <el-table :data="records" stripe style="width: 100%" empty-text="暂无记录" v-loading="loadingRecords">
            <el-table-column prop="supply_date" label="日期" width="120" />
            <el-table-column prop="operation_type" label="操作类型" width="110">
              <template #default="{ row }">
                <el-tag :type="operationTagType(row.operation_type)" size="small">
                  {{ operationLabel(row.operation_type) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="food_class" label="食物" width="120">
              <template #default="{ row }">
                <el-tag :type="foodTagType(row.food_class)" size="small">{{ foodLabel(row.food_class) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="amount_kg" label="数量(kg)" width="110" />
            <el-table-column prop="operator_name" label="操作人" width="110" />
            <el-table-column prop="notes" label="备注" min-width="160" show-overflow-tooltip />
            <el-table-column label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <el-button type="primary" size="small" text @click="startEdit(row)">编辑</el-button>
                <el-popconfirm title="确定删除？" @confirm="handleDelete(row.id)">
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
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import {
  getFeedRecords,
  createFeedRecord,
  updateFeedRecord,
  deleteFeedRecord,
  getInventory,
} from '../api/feedSupply'

const FOOD_LABELS = {
  feeds: '饲料',
  Bamboo: '竹子',
  Bamboo_leaves: '竹叶',
  shoot: '竹笋',
}

const OPERATION_OPTIONS = [
  { label: '进货', value: 'purchase' },
  { label: '投料', value: 'feeding' },
  { label: '废弃', value: 'waste' },
]

const OPERATION_LABELS = {
  purchase: '进货',
  feeding: '投料',
  waste: '废弃',
}

const records = ref([])
const inventory = ref([])
const loadingRecords = ref(false)
const editingId = ref(null)
const searchDate = ref('')

const form = reactive({
  supply_date: new Date().toISOString().slice(0, 10),
  food_class: '',
  operation_type: 'feeding',
  amount_kg: 1,
  operator_name: '',
  notes: '',
})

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

function operationLabel(operationType) {
  return OPERATION_LABELS[operationType] || operationType
}

function operationTagType(operationType) {
  return {
    purchase: 'success',
    feeding: 'warning',
    waste: 'danger',
  }[operationType] || 'info'
}

function resetForm() {
  form.supply_date = new Date().toISOString().slice(0, 10)
  form.food_class = ''
  form.operation_type = 'feeding'
  form.amount_kg = 1
  form.operator_name = ''
  form.notes = ''
  editingId.value = null
}

async function loadRecords() {
  loadingRecords.value = true
  try {
    const params = {}
    if (searchDate.value) params.supply_date = searchDate.value
    const res = await getFeedRecords(params)
    records.value = res.data
  } catch {
    ElMessage.error('记录加载失败')
  } finally {
    loadingRecords.value = false
  }
}

async function loadInventory() {
  try {
    const res = await getInventory()
    inventory.value = res.data
  } catch {
    ElMessage.error('库存加载失败')
  }
}

async function submitRecord() {
  if (!form.supply_date || !form.food_class || !form.operation_type || !form.amount_kg) {
    ElMessage.warning('请完整填写日期、食物、操作类型和数量')
    return
  }

  const payload = {
    supply_date: form.supply_date,
    food_class: form.food_class,
    operation_type: form.operation_type,
    amount_kg: form.amount_kg,
    operator_name: form.operator_name,
    notes: form.notes,
  }

  try {
    if (editingId.value) {
      await updateFeedRecord(editingId.value, payload)
      ElMessage.success('修改成功')
    } else {
      await createFeedRecord(payload)
      ElMessage.success('添加成功')
    }
    resetForm()
    await Promise.all([loadRecords(), loadInventory()])
  } catch (err) {
    ElMessage.error('操作失败: ' + (err.response?.data?.detail || err.message))
  }
}

function startEdit(row) {
  editingId.value = row.id
  form.supply_date = row.supply_date
  form.food_class = row.food_class
  form.operation_type = row.operation_type
  form.amount_kg = row.amount_kg
  form.operator_name = row.operator_name || ''
  form.notes = row.notes || ''
}

function cancelEdit() {
  resetForm()
}

function handleSearch() {
  loadRecords()
}

function resetSearch() {
  searchDate.value = ''
  loadRecords()
}

async function handleDelete(id) {
  try {
    await deleteFeedRecord(id)
    ElMessage.success('已删除')
    await Promise.all([loadRecords(), loadInventory()])
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '删除失败')
  }
}

onMounted(() => {
  loadRecords()
  loadInventory()
})
</script>

<style scoped>
.section-title {
  margin-bottom: 16px;
  font-size: 15px;
  font-weight: 600;
}

.inventory-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.inventory-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.inventory-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 0;
  border-bottom: 1px solid #f0f0f0;
}

.inventory-item:last-child {
  border-bottom: none;
}

.inventory-food {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.inventory-threshold {
  color: #909399;
  font-size: 12px;
}

.inventory-stock {
  font-size: 16px;
  font-weight: 600;
}

.stock-low {
  color: #f56c6c;
}

.table-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  margin-bottom: 16px;
}

.table-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>
