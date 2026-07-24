<template>
  <div class="admin-trades">
    <div class="page-header">
      <h2>全市场交易流水</h2>
      <div>
        <el-button type="success" @click="exportCsv" :loading="exporting">
          <el-icon><Download /></el-icon> 导出全市场 CSV
        </el-button>
        <el-button @click="loadTrades" :loading="loading">
          <el-icon><Refresh /></el-icon> 刷新
        </el-button>
      </div>
    </div>

    <el-card shadow="never">
      <el-table :data="trades" stripe v-loading="loading" max-height="600">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="user_id" label="用户ID" width="80" />
        <el-table-column prop="stock_id" label="股票ID" width="80" />
        <el-table-column label="方向" width="80">
          <template #default="{ row }">
            <el-tag :type="row.direction === 'BUY' ? 'danger' : 'success'" size="small">
              {{ row.direction === 'BUY' ? '买入' : '卖出' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="100">
          <template #default="{ row }">
            <el-tag size="small" type="info">{{ row.trade_type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="价格" width="100" align="right">
          <template #default="{ row }">{{ formatPrice(row.price) }}</template>
        </el-table-column>
        <el-table-column prop="qty" label="数量" width="80" align="right" />
        <el-table-column label="费用" width="100" align="right">
          <template #default="{ row }">{{ formatMoney(row.fee) }}</template>
        </el-table-column>
        <el-table-column label="净额" width="120" align="right">
          <template #default="{ row }">
            <span :class="row.net_amount < 0 ? 'price-down' : 'price-up'">
              {{ formatMoney(row.net_amount) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="交易日" width="80" align="center">
          <template #default="{ row }">D{{ row.trade_date }}</template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { getAllTrades } from '@/api/admin'
import { downloadAllTrades } from '@/api/export'
import { formatPrice, formatMoney } from '@/utils/format'
import { ElMessage } from 'element-plus'

const loading = ref(false)
const exporting = ref(false)
const trades = ref([])

async function loadTrades() {
  loading.value = true
  try {
    const res = await getAllTrades(5000)
    trades.value = res.data
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
}

async function exportCsv() {
  exporting.value = true
  try {
    await downloadAllTrades()
    ElMessage.success('导出成功')
  } catch (e) {
    ElMessage.error('导出失败')
  } finally {
    exporting.value = false
  }
}

onMounted(() => loadTrades())
</script>
