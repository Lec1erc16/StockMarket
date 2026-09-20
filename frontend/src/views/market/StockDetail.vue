<template>
  <div class="stock-detail" v-loading="loading">
    <div class="page-header">
      <div>
        <h2>{{ stock?.name || '加载中...' }}</h2>
        <span class="stock-code">{{ stock?.code }}</span>
        <el-tag size="small" type="info" style="margin-left: 8px">{{ stock?.industry }}</el-tag>
      </div>
      <el-button @click="$router.back()">返回</el-button>
    </div>

    <template v-if="stock">
      <el-row :gutter="20">
        <el-col :span="6">
          <el-card shadow="never" class="stat-card">
            <div class="stat-label">最新价</div>
            <div class="stat-value" :class="colorClass(stock.price, stock.prev_close)">
              {{ formatPrice(stock.price) }}
            </div>
          </el-card>
        </el-col>
        <el-col :span="6">
          <el-card shadow="never" class="stat-card">
            <div class="stat-label">涨跌幅</div>
            <div class="stat-value" :class="colorClass(stock.price, stock.prev_close)">
              {{ priceChangeVal }}%
            </div>
          </el-card>
        </el-col>
        <el-col :span="6">
          <el-card shadow="never" class="stat-card">
            <div class="stat-label">前收盘</div>
            <div class="stat-value">{{ formatPrice(stock.prev_close) }}</div>
          </el-card>
        </el-col>
        <el-col :span="6">
          <el-card shadow="never" class="stat-card">
            <div class="stat-label">操作</div>
            <div>
              <el-button type="primary" size="small" @click="goTrade('BUY')">买入</el-button>
              <el-button type="danger" size="small" @click="goTrade('SELL')">卖出</el-button>
            </div>
          </el-card>
        </el-col>
      </el-row>

      <el-card shadow="never" style="margin-top: 20px">
        <template #header>
          <div style="display: flex; justify-content: space-between; align-items: center">
            <span>K 线图</span>
            <el-radio-group v-model="klineLimit" size="small" @change="loadKline">
              <el-radio-button :value="15">15日</el-radio-button>
              <el-radio-button :value="30">30日</el-radio-button>
              <el-radio-button :value="60">60日</el-radio-button>
              <el-radio-button :value="120">120日</el-radio-button>
            </el-radio-group>
          </div>
        </template>
        <div ref="chartRef" style="width: 100%; height: 420px"></div>
      </el-card>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useMarketStore } from '@/stores/market'
import { getStockDetail, getKline } from '@/api/stock'
import { formatPrice, priceChange as calcChange, priceColorClass } from '@/utils/format'
import * as echarts from 'echarts'

const route = useRoute()
const router = useRouter()
const marketStore = useMarketStore()
const loading = ref(false)

const stock = ref(null)
const klineLimit = ref(30)
const chartRef = ref()
let chart = null

const priceChangeVal = computed(() => {
  if (!stock.value) return '0.00'
  return calcChange(stock.value.price, stock.value.prev_close)
})

function colorClass(current, prev) {
  return priceColorClass(current, prev)
}

function goTrade(direction) {
  router.push({ path: '/trade', query: { stockId: stock.value.id, direction } })
}

async function loadKline() {
  if (!stock.value) return
  try {
    const res = await getKline(route.params.id, klineLimit.value)
    renderChart(res.data)
  } catch (e) {
    console.error('加载K线失败', e)
  }
}

function renderChart(data) {
  if (!chartRef.value) return

  if (!chart) {
    chart = echarts.init(chartRef.value)
  }

  const dates = data.map(d => `D${d.trade_date}`)
  const ohlc = data.map(d => [d.open, d.close, d.low, d.high])

  const upColor = '#f56c6c'
  const downColor = '#67c23a'

  chart.setOption({
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'cross' },
      formatter(params) {
        const p = params[0]
        if (!p) return ''
        const d = p.data
        return `交易日: ${p.axisValue}<br/>
          开盘: ${d[1].toFixed(2)}<br/>
          收盘: ${d[2].toFixed(2)}<br/>
          最低: ${d[3].toFixed(2)}<br/>
          最高: ${d[4].toFixed(2)}`
      }
    },
    xAxis: {
      data: dates,
      axisLabel: { fontSize: 11 }
    },
    yAxis: {
      scale: true,
      axisLabel: { formatter: '{value}' }
    },
    grid: {
      left: '8%',
      right: '4%',
      bottom: '10%',
      top: '6%'
    },
    dataZoom: [
      { type: 'inside', start: 0, end: 100 },
      { type: 'slider', start: 0, end: 100, height: 20, bottom: 0 }
    ],
    series: [{
      type: 'candlestick',
      data: ohlc,
      itemStyle: {
        color: upColor,
        color0: downColor,
        borderColor: upColor,
        borderColor0: downColor
      }
    }]
  })
}

onMounted(async () => {
  loading.value = true
  try {
    const id = route.params.id
    const stockRes = await getStockDetail(id)
    stock.value = stockRes.data

    await nextTick()
    await loadKline()
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }

  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
})

function handleResize() {
  chart?.resize()
}
</script>

<style scoped lang="scss">
.stock-detail {
  .stock-code {
    color: #909399;
    font-size: 14px;
  }
}
</style>
