<template>
  <div class="position-page">
    <div class="page-header">
      <h2>我的持仓</h2>
      <el-button @click="loadPositions" :loading="loading">
        <el-icon><Refresh /></el-icon> 刷新
      </el-button>
    </div>

    <el-row :gutter="20" style="margin-bottom: 20px">
      <el-col :span="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-label">可用资金</div>
          <div class="stat-value">¥{{ formatMoney(assets?.cash) }}</div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-label">持仓市值</div>
          <div class="stat-value">¥{{ formatMoney(positionValue) }}</div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-label">总资产</div>
          <div class="stat-value">¥{{ formatMoney(assets?.total_assets) }}</div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-label">收益率</div>
          <div class="stat-value" :class="roi >= 0 ? 'price-up' : 'price-down'">
            {{ Number(roi).toFixed(2) }}%
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never">
      <el-table :data="positions" stripe v-loading="loading" empty-text="暂无持仓">
        <el-table-column prop="code" label="代码" width="100" />
        <el-table-column prop="name" label="名称" width="140" />
        <el-table-column prop="qty" label="持仓(股)" width="100" align="right" />
        <el-table-column label="持仓均价" width="120" align="right">
          <template #default="{ row }">{{ formatPrice(row.avg_cost) }}</template>
        </el-table-column>
        <el-table-column label="现价" width="120" align="right">
          <template #default="{ row }">
            <span :class="priceColorClass(row.current_price, row.avg_cost)">
              {{ formatPrice(row.current_price) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="市值" width="140" align="right">
          <template #default="{ row }">{{ formatMoney(row.market_value) }}</template>
        </el-table-column>
        <el-table-column label="浮动盈亏" width="120" align="right">
          <template #default="{ row }">
            <span :class="row.unrealized_pnl >= 0 ? 'price-up' : 'price-down'">
              {{ formatMoney(row.unrealized_pnl) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.position_type === 'LONG' ? 'info' : 'warning'">
              {{ row.position_type === 'LONG' ? '普通' : row.position_type }}
            </el-tag>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { getPositions } from '@/api/position'
import { getAssets } from '@/api/position'
import { formatPrice, formatMoney, priceColorClass } from '@/utils/format'

const loading = ref(false)
const positions = ref([])
const assets = ref(null)

const positionValue = computed(() => {
  if (!positions.value.length) return 0
  return positions.value.reduce((sum, p) => sum + Number(p.market_value), 0)
})

const roi = computed(() => {
  if (!assets.value) return 0
  return assets.value.roi || 0
})

async function loadPositions() {
  loading.value = true
  try {
    const [posRes, assetRes] = await Promise.all([getPositions(), getAssets()])
    positions.value = posRes.data
    assets.value = assetRes.data
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
}

onMounted(() => loadPositions())
</script>
