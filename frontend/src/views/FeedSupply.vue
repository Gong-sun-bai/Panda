<template>
  <div class="feed-supply-page">
    <div class="page-header">
      <h2>📦 进料管理</h2>
      <p>记录每日投喂食物种类与数量，管理食物库存</p>
    </div>

    <el-row :gutter="20">
      <!-- Add Record -->
      <el-col :span="8">
        <div class="panda-card">
          <h4 style="margin-bottom: 16px; font-size: 15px; font-weight: 600;">
            {{ editingId ? '编辑记录' : '新增投料记录' }}
          </h4>
          <el-form :model="form" label-width="80px" size="default">
            <el-form-item label="投料日期">
              <el-date-picker v-model="form.supply_date" type="date" placeholder="选择日期"
                value-format="YYYY-MM-DD" style="width: 100%;" />
            </el-form-item>
            <el-form-item label="食物种类">
              <el-select v-model="form.food_class" placeholder="选择食物" style="width: 100%;">
                <el-option v-for="(label, key) in FOOD_LABELS" :key="key" :label="label" :value="key" />
              </el-select>
            </el-form-item>
            <el-form-item label="投料量(kg)">
              <el-input-number v-model="form.quantity_kg" :min="0" :precision="1" style="width: 100%;" />
            </el-form-item>
            <el-form-item label="废弃量(kg)">
              <el-input-number v-model="form.waste_kg" :min="0" :precision="1" style="width: 100%;" />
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
              <el-button v-if="editingId" @click="cancelEdit" style="width: 100%; margin-top: 8px; margin-left: 0;">
                取消编辑
              </el-button>
            </el-form-item>
          </el-form>
        </div>

        <!-- Inventory -->
        <div class="panda-card" style="margin-top: 20px;">
          <h4 style="margin-bottom: 12px; font-size: 15px; font-weight: 600;">食物库存</h4>
          <div v-if="inventory.length > 0" class="inventory-list">
            <div v-for="item in inventory" :key="item.food_class" class="inventory-item">
              <div>
                <el-tag :type="foodTagType(item.food_class)" size="small">{{ foodLabel(item.food_class) }}</el-tag>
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

      <!-- Records Table -->
      <el-col :span="16">
        <div class="panda-card">
          <div style="display: flex; justify-content: space-between; margin-bottom: 16px;">
            <h4 style="font-size: 15px; font-weight: 600;">投料记录</h4>
            <el-button size="small" @click="loadRecords" :icon="Refresh">刷新</el-button>
          </div>
          <el-table :data="records" stripe style="width: 100%" empty-text="暂无记录" v-loading="loadingRecords">
            <el-table-column prop="supply_date" label="日期" width="120" />
            <el-table-column prop="food_class" label="食物" width="120">
              <template #default="{ row }">
                <el-tag :type="foodTagType(row.food_class)" size="small">{{ foodLabel(row.food_class) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="quantity_kg" label="投料量(kg)" width="110" />
            <el-table-column prop="waste_kg" label="废弃量(kg)" width="110" />
            <el-table-column prop="operator_name" label="操作人" width="100" />
            <el-table-column prop="notes" label="备注" min-width="120" show-overflow-tooltip />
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
import { getFeedRecords, createFeedRecord, updateFeedRecord, deleteFeedRecord, getInventory } from '../api/feedSupply'

const FOOD_LABELS = { feeds: '饲料', Bamboo: '竹子', Bamboo_leaves: '竹叶', shoot: '竹笋' }
function foodLabel(cls) { return FOOD_LABELS[cls] || cls }
function foodTagType(cls) {
  return { feeds: '', Bamboo: 'success', Bamboo_leaves: 'warning', shoot: 'danger' }[cls] || 'info'
}

const records = ref([])
const inventory = ref([])
const loadingRecords = ref(false)
const editingId = ref(null)

const form = reactive({
  supply_date: new Date().toISOString().slice(0, 10),
  food_class: '',
  quantity_kg: 0,
  waste_kg: 0,
  operator_name: '',
  notes: '',
})

function resetForm() {
  form.supply_date = new Date().toISOString().slice(0, 10)
  form.food_class = ''
  form.quantity_kg = 0
  form.waste_kg = 0
  form.operator_name = ''
  form.notes = ''
  editingId.value = null
}

async function loadRecords() {
  loadingRecords.value = true
  try {
    const res = await getFeedRecords({})
    records.value = res.data
  } catch { /* ignore */ }
  loadingRecords.value = false
}

async function loadInventory() {
  try {
    const res = await getInventory()
    inventory.value = res.data
  } catch { /* ignore */ }
}

async function submitRecord() {
  if (!form.supply_date || !form.food_class) {
    ElMessage.warning('请填写日期和食物种类')
    return
  }
  try {
    if (editingId.value) {
      await updateFeedRecord(editingId.value, { ...form })
      ElMessage.success('修改成功')
    } else {
      await createFeedRecord({ ...form })
      ElMessage.success('添加成功')
    }
    resetForm()
    loadRecords()
  } catch (err) {
    ElMessage.error('操作失败: ' + (err.response?.data?.detail || err.message))
  }
}

function startEdit(row) {
  editingId.value = row.id
  form.supply_date = row.supply_date
  form.food_class = row.food_class
  form.quantity_kg = row.quantity_kg
  form.waste_kg = row.waste_kg
  form.operator_name = row.operator_name || ''
  form.notes = row.notes || ''
}

function cancelEdit() { resetForm() }

async function handleDelete(id) {
  try {
    await deleteFeedRecord(id)
    ElMessage.success('已删除')
    loadRecords()
  } catch { ElMessage.error('删除失败') }
}

onMounted(() => { loadRecords(); loadInventory() })
</script>

<style scoped>
.inventory-list { display: flex; flex-direction: column; gap: 12px; }
.inventory-item { display: flex; justify-content: space-between; align-items: center; padding: 8px 0; border-bottom: 1px solid #f0f0f0; }
.inventory-item:last-child { border-bottom: none; }
.inventory-stock { font-size: 16px; font-weight: 600; }
.stock-low { color: #f56c6c; }
</style>
