<template>
  <div class="asset-page">
    <div class="page-header">
      <h2>资产概览</h2>
      <el-button @click="loadAssets" :loading="loading">
        <el-icon><Refresh /></el-icon> 刷新
      </el-button>
    </div>

    <template v-if="assets">
      <el-row :gutter="20" style="margin-bottom: 20px">
        <el-col :span="8">
          <el-card shadow="never" class="stat-card large">
            <div class="stat-label">可用资金</div>
            <div class="stat-value">¥{{ formatMoney(assets.cash) }}</div>
          </el-card>
        </el-col>
        <el-col :span="8">
          <el-card shadow="never" class="stat-card large">
            <div class="stat-label">总资产</div>
            <div class="stat-value" style="color: #303133">¥{{ formatMoney(assets.total_assets) }}</div>
          </el-card>
        </el-col>
        <el-col :span="8">
          <el-card shadow="never" class="stat-card large">
            <div class="stat-label">总资产收益率</div>
            <div class="stat-value" :class="assets.roi >= 0 ? 'price-up' : 'price-down'">
              {{ (assets.roi * 100).toFixed(2) }}%
            </div>
          </el-card>
        </el-col>
      </el-row>

      <el-row :gutter="20">
        <el-col :span="12">
          <el-card shadow="never">
            <template #header><span>资产明细</span></template>
            <el-descriptions :column="1" border>
              <el-descriptions-item label="可用资金">¥{{ formatMoney(assets.cash) }}</el-descriptions-item>
              <el-descriptions-item label="总资产">¥{{ formatMoney(assets.total_assets) }}</el-descriptions-item>
              <el-descriptions-item label="总负债">¥{{ formatMoney(assets.total_liabilities) }}</el-descriptions-item>
              <el-descriptions-item label="净资产">¥{{ formatMoney(assets.net_assets) }}</el-descriptions-item>
              <el-descriptions-item label="维持担保比例">
                {{ assets.margin_ratio !== null ? assets.margin_ratio + '%' : 'N/A (无负债)' }}
              </el-descriptions-item>
            </el-descriptions>
          </el-card>
        </el-col>
        <el-col :span="12">
          <el-card shadow="never">
            <template #header><span>资产分布</span></template>
            <div ref="pieChartRef" style="width: 100%; height: 300px"></div>
          </el-card>
        </el-col>
      </el-row>
    </template>
  </div>
</template>

<script setup>
import { ref, onMounted, nextTick, onUnmounted } from 'vue'
import { getAssets } from '@/api/position'
import { formatMoney } from '@/utils/format'
import * as echarts from 'echarts'

const loading = ref(false)
const assets = ref(null)
const pieChartRef = ref()
let chart = null

async function loadAssets() {
  loading.value = true
  try {
    const res = await getAssets()
    assets.value = res.data
    await nextTick()
    renderPie()
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
}

function renderPie() {
  if (!pieChartRef.value || !assets.value) return
  if (!chart) {
    chart = echarts.init(pieChartRef.value)
  }

  const cash = Number(assets.value.cash) || 0
  const total = Number(assets.value.total_assets) || 1

  chart.setOption({
    tooltip: { trigger: 'item', formatter: '{b}: ¥{c} ({d}%)' },
    legend: { bottom: 0 },
    series: [{
      type: 'pie',
      radius: ['40%', '70%'],
      avoidLabelOverlap: true,
      itemStyle: { borderRadius: 6, borderColor: '#fff', borderWidth: 2 },
      label: { show: true, formatter: '{b}\n¥{c}' },
      data: [
        { value: cash, name: '可用资金', itemStyle: { color: '#409eff' } },
        { value: total - cash, name: '持仓市值', itemStyle: { color: '#67c23a' } }
      ]
    }]
  })
}

function handleResize() {
  chart?.resize()
}

onMounted(() => {
  loadAssets()
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
})
</script>

<style scoped lang="scss">
.stat-card.large {
  text-align: center;

  .stat-value {
    font-size: 28px;
  }
}
</style>
