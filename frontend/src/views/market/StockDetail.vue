<template>
  <div class="stock-detail" v-loading="loading">
    <div class="page-header">
      <div style="display: flex; align-items: baseline; gap: 12px">
        <h2>{{ stock?.name || '加载中...' }}</h2>
        <span class="mono" style="color: #909399; font-size: 15px">{{ stock?.code }}</span>
        <el-tag size="small" type="info">{{ stock?.industry }}</el-tag>
      </div>
      <div style="display: flex; gap: 8px">
        <el-button type="danger" @click="goTrade('BUY')" :disabled="!stock">买入</el-button>
        <el-button type="success" @click="goTrade('SELL')" :disabled="!stock">卖出</el-button>
        <el-button @click="$router.back()">返回</el-button>
      </div>
    </div>

    <template v-if="stock">
      <div class="price-hero" :class="priceColor">
        <div class="current-price">
          <span class="label">最新价</span>
          <span class="value">{{ formatPrice(stock.price) }}</span>
        </div>
        <div class="change-info">
          <span class="change-amt">{{ changeAmt >= 0 ? '+' : '' }}{{ formatPrice(changeAmt) }}</span>
          <span class="change-pct">{{ changePct >= 0 ? '+' : '' }}{{ changePct }}%</span>
        </div>
        <div class="stock-meta">
          <div class="meta-item"><span class="meta-label">前收盘</span><span class="mono">{{ formatPrice(stock.prev_close) }}</span></div>
          <div class="meta-item"><span class="meta-label">涨跌停</span><span class="mono">{{ formatPrice(stock.prev_close * 1.1) }} / {{ formatPrice(stock.prev_close * 0.9) }}</span></div>
        </div>
      </div>

      <el-card shadow="never" style="margin-top: 16px" class="chart-card">
        <template #header>
          <div style="display: flex; justify-content: space-between; align-items: center">
            <span style="font-weight: 600">K 线图</span>
            <el-radio-group v-model="klineLimit" size="small" @change="loadKline">
              <el-radio-button :value="15">15日</el-radio-button>
              <el-radio-button :value="30">30日</el-radio-button>
              <el-radio-button :value="60">60日</el-radio-button>
              <el-radio-button :value="120">120日</el-radio-button>
            </el-radio-group>
          </div>
        </template>
        <div ref="chartRef" style="width: 100%; height: 450px"></div>
      </el-card>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getStockDetail, getKline } from '@/api/stock'
import { formatPrice as fp } from '@/utils/format'
import * as echarts from 'echarts'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const stock = ref(null)
const klineLimit = ref(30)
const chartRef = ref()
let chart = null

const changeAmt = computed(() => {
  if (!stock.value) return 0
  return Number(stock.value.price) - Number(stock.value.prev_close)
})

const changePct = computed(() => {
  if (!stock.value || !stock.value.prev_close) return '0.00'
  return (Number(changeAmt.value) / Number(stock.value.prev_close) * 100).toFixed(2)
})

const priceColor = computed(() => {
  if (changeAmt.value > 0) return 'price-up'
  if (changeAmt.value < 0) return 'price-down'
  return 'price-flat'
})

function formatPrice(v) { return fp(v) }
function goTrade(dir) {
  router.push({ path: '/trade', query: { stockId: stock.value.id, direction: dir } })
}

async function loadKline() {
  if (!stock.value) return
  try {
    const res = await getKline(route.params.id, klineLimit.value)
    renderChart(res.data)
  } catch (e) { console.error(e) }
}

function calcMA(data, period) {
  const result = []
  for (let i = 0; i < data.length; i++) {
    if (i < period - 1) { result.push('-'); continue }
    let sum = 0
    for (let j = 0; j < period; j++) sum += data[i - j].close
    result.push((sum / period).toFixed(2))
  }
  return result
}

function renderChart(data) {
  if (!chartRef.value) return
  if (!chart) chart = echarts.init(chartRef.value)
  if (!data || data.length === 0) return

  const dates = data.map(d => 'D' + d.trade_date)
  const ohlc = data.map(d => [d.open, d.close, d.low, d.high])
  const volumes = data.map(d => d.volume || Math.floor(Math.random() * 10000))
  const closes = data.map(d => Number(d.close))

  const ma5 = calcMA(data, 5)
  const ma10 = calcMA(data, 10)
  const ma20 = calcMA(data, 20)

  chart.setOption({
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'cross', crossStyle: { color: '#999' } }
    },
    legend: { data: ['K线', 'MA5', 'MA10', 'MA20'], top: 0, textStyle: { fontSize: 12 } },
    grid: [
      { left: '8%', right: '4%', top: '10%', height: '55%' },
      { left: '8%', right: '4%', top: '72%', height: '18%' }
    ],
    xAxis: [
      { type: 'category', data: dates, gridIndex: 0, axisLabel: { show: false } },
      { type: 'category', data: dates, gridIndex: 1, axisLabel: { fontSize: 11 } }
    ],
    yAxis: [
      { type: 'value', scale: true, gridIndex: 0, splitLine: { lineStyle: { type: 'dashed' } } },
      { type: 'value', scale: true, gridIndex: 1, splitLine: { show: false }, axisLabel: { show: false } }
    ],
    dataZoom: [
      { type: 'inside', xAxisIndex: [0, 1], start: 0, end: 100 },
      { type: 'slider', xAxisIndex: [0, 1], bottom: 0, height: 16 }
    ],
    series: [
      {
        name: 'K线', type: 'candlestick', xAxisIndex: 0, yAxisIndex: 0, data: ohlc,
        itemStyle: { color: '#f56c6c', color0: '#67c23a', borderColor: '#f56c6c', borderColor0: '#67c23a' }
      },
      { name: 'MA5', type: 'line', xAxisIndex: 0, yAxisIndex: 0, data: ma5, smooth: true, symbol: 'none', lineStyle: { width: 1, color: '#ff9800' } },
      { name: 'MA10', type: 'line', xAxisIndex: 0, yAxisIndex: 0, data: ma10, smooth: true, symbol: 'none', lineStyle: { width: 1, color: '#2196f3' } },
      { name: 'MA20', type: 'line', xAxisIndex: 0, yAxisIndex: 0, data: ma20, smooth: true, symbol: 'none', lineStyle: { width: 1, color: '#9c27b0' } },
      {
        name: '成交量', type: 'bar', xAxisIndex: 1, yAxisIndex: 1, data: volumes,
        itemStyle: {
          color: (params) => {
            const d = ohlc[params.dataIndex]
            return d && d[1] >= d[0] ? '#f56c6c' : '#67c23a'
          }
        }
      }
    ]
  }, true)
}

function handleResize() { chart?.resize() }

onMounted(async () => {
  loading.value = true
  try {
    const res = await getStockDetail(route.params.id)
    stock.value = res.data
    await nextTick()
    await loadKline()
  } catch (e) { console.error(e) }
  finally { loading.value = false }
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
})
</script>

<style scoped lang="scss">
.stock-detail {
  .price-hero {
    background: #fff;
    border-radius: 8px;
    padding: 24px;
    display: flex;
    align-items: center;
    gap: 32px;
    border: 1px solid #ebeef5;

    .current-price {
      .label { display: block; font-size: 13px; color: #909399; margin-bottom: 4px; }
      .value {
        font-size: 36px;
        font-weight: 800;
        font-family: 'Menlo', 'Consolas', monospace;
      }
    }

    .change-info {
      display: flex;
      flex-direction: column;
      gap: 4px;
      font-family: 'Menlo', 'Consolas', monospace;
      font-size: 16px;
      font-weight: 600;
    }

    .stock-meta {
      display: flex;
      gap: 24px;
      margin-left: auto;

      .meta-item {
        display: flex;
        flex-direction: column;
        gap: 4px;
        font-size: 13px;

        .meta-label { color: #909399; }
        .mono { font-size: 14px; font-weight: 500; }
      }
    }
  }
}
</style>
