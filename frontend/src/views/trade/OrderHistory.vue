<template>
  <div class="order-history">
    <div class="page-header">
      <h2>交易记录</h2>
      <el-button type="success" @click="exportCsv" :loading="exporting">
        <el-icon><Download /></el-icon> 导出 CSV
      </el-button>
    </div>

    <el-card shadow="never">
      <el-table :data="orders" stripe v-loading="loading">
        <el-table-column prop="order_id" label="订单号" width="80" />
        <el-table-column prop="stock_id" label="股票ID" width="80" />
        <el-table-column label="方向" width="80">
          <template #default="{ row }">
            <el-tag :type="row.direction === 'BUY' ? 'danger' : 'success'" size="small">
              {{ row.direction === 'BUY' ? '买入' : '卖出' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="成交价" width="120" align="right">
          <template #default="{ row }">{{ formatPrice(row.price) }}</template>
        </el-table-column>
        <el-table-column prop="qty" label="数量" width="100" align="right" />
        <el-table-column label="手续费" width="120" align="right">
          <template #default="{ row }">{{ formatMoney(row.fee) }}</template>
        </el-table-column>
        <el-table-column label="净额" width="140" align="right">
          <template #default="{ row }">
            <span :class="row.net_amount < 0 ? 'price-down' : 'price-up'">
              {{ formatMoney(row.net_amount) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="成交后总资产" width="140" align="right">
          <template #default="{ row }">{{ formatMoney(row.total_assets) }}</template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { getMyOrders } from '@/api/trade'
import { downloadMyTrades } from '@/api/export'
import { formatPrice, formatMoney } from '@/utils/format'
import { ElMessage } from 'element-plus'

const loading = ref(false)
const exporting = ref(false)
const orders = ref([])

async function loadOrders() {
  loading.value = true
  try {
    const res = await getMyOrders(500)
    orders.value = res.data
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
}

async function exportCsv() {
  exporting.value = true
  try {
    await downloadMyTrades()
    ElMessage.success('导出成功')
  } catch (e) {
    ElMessage.error('导出失败')
  } finally {
    exporting.value = false
  }
}

onMounted(() => loadOrders())
</script>
