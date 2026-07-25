<template>
  <div class="trade-page">
    <div class="page-header">
      <h2>交易</h2>
      <div>
        <span style="color: #909399; margin-right: 16px">
          可用资金: <strong style="color: #409eff">¥{{ formatMoney(authStore.user?.cash) }}</strong>
        </span>
      </div>
    </div>

    <el-row :gutter="20">
      <el-col :span="10">
        <el-card shadow="never">
          <template #header>
            <span>下单</span>
          </template>

          <el-form :model="form" label-width="80px">
            <el-form-item label="股票">
              <el-select
                v-model="form.stock_id"
                placeholder="选择股票"
                style="width: 100%"
                filterable
              >
                <el-option
                  v-for="s in stocks"
                  :key="s.id"
                  :label="`${s.code} ${s.name}`"
                  :value="s.id"
                >
                  <span>{{ s.code }}</span>
                  <span style="margin-left: 8px; color: #909399">{{ s.name }}</span>
                  <span style="float: right; color: #409eff">{{ formatPrice(s.price) }}</span>
                </el-option>
              </el-select>
            </el-form-item>

            <el-form-item label="方向">
              <el-radio-group v-model="form.direction" @change="clearTradeResult">
                <el-radio-button value="BUY">
                  <span style="color: #f56c6c">买入</span>
                </el-radio-button>
                <el-radio-button value="SELL">
                  <span style="color: #67c23a">卖出</span>
                </el-radio-button>
              </el-radio-group>
            </el-form-item>

            <el-form-item label="数量(股)">
              <el-input-number
                v-model="form.qty"
                :min="100"
                :step="100"
                style="width: 100%"
              />
              <div style="color: #909399; font-size: 12px; margin-top: 4px">
                必须为 100 的整数倍
              </div>
            </el-form-item>

            <el-form-item label="预计费用" v-if="selectedStock">
              <div class="fee-preview">
                <div>成交金额: ¥{{ formatMoney(selectedStock.price * form.qty) }}</div>
                <div>佣金: ¥{{ formatMoney(commission) }}</div>
                <div v-if="form.direction === 'SELL'">印花税: ¥{{ formatMoney(stampDuty) }}</div>
                <div class="total">
                  {{ form.direction === 'BUY' ? '预计支出' : '预计收入' }}:
                  <strong>¥{{ formatMoney(form.direction === 'BUY' ? totalCost : netIncome) }}</strong>
                </div>
              </div>
            </el-form-item>

            <el-form-item>
              <el-button
                :type="form.direction === 'BUY' ? 'danger' : 'success'"
                :loading="submitting"
                style="width: 100%"
                size="large"
                @click="submitOrder"
              >
                {{ form.direction === 'BUY' ? '确认买入' : '确认卖出' }}
              </el-button>
            </el-form-item>
          </el-form>
        </el-card>
      </el-col>

      <el-col :span="14">
        <el-card shadow="never">
          <template #header>
            <span>实时行情</span>
          </template>
          <el-table :data="stocks" stripe size="small" max-height="500">
            <el-table-column prop="code" label="代码" width="90" />
            <el-table-column prop="name" label="名称" width="120" />
            <el-table-column label="最新价" width="100" align="right">
              <template #default="{ row }">
                <span :class="colorClass(row.price, row.prev_close)">
                  {{ formatPrice(row.price) }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="涨跌幅" width="100" align="right">
              <template #default="{ row }">
                <span :class="colorClass(row.price, row.prev_close)">
                  {{ priceChange(row.price, row.prev_close) }}%
                </span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="80" align="center">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="selectStock(row)">
                  选择
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useMarketStore } from '@/stores/market'
import { createOrder } from '@/api/trade'
import { formatPrice, formatMoney, priceChange as calcChange, priceColorClass } from '@/utils/format'
import { ElMessage } from 'element-plus'

const route = useRoute()
const authStore = useAuthStore()
const marketStore = useMarketStore()
const submitting = ref(false)

const stocks = computed(() => marketStore.stocks)

const form = reactive({
  stock_id: null,
  direction: 'BUY',
  qty: 100
})

const selectedStock = computed(() => {
  return stocks.value.find(s => s.id === form.stock_id)
})

const commission = computed(() => {
  if (!selectedStock.value) return 5
  const amount = selectedStock.value.price * form.qty
  return Math.max(amount * 0.0003, 5)
})

const stampDuty = computed(() => {
  if (!selectedStock.value || form.direction !== 'SELL') return 0
  const amount = selectedStock.value.price * form.qty
  return amount * 0.0005
})

const totalCost = computed(() => {
  if (!selectedStock.value) return 0
  return selectedStock.value.price * form.qty + commission.value
})

const netIncome = computed(() => {
  if (!selectedStock.value) return 0
  return selectedStock.value.price * form.qty - commission.value - stampDuty.value
})

function colorClass(current, prev) {
  return priceColorClass(current, prev)
}

function selectStock(row) {
  form.stock_id = row.id
}

function clearTradeResult() {
  // reset if needed
}

async function submitOrder() {
  if (!form.stock_id) {
    ElMessage.warning('请选择股票')
    return
  }
  if (form.qty < 100 || form.qty % 100 !== 0) {
    ElMessage.warning('数量必须为 100 的整数倍')
    return
  }

  submitting.value = true
  try {
    const res = await createOrder({
      stock_id: form.stock_id,
      direction: form.direction,
      qty: form.qty
    })
    const data = res.data
    ElMessage.success(
      `${form.direction === 'BUY' ? '买入' : '卖出'}成功！` +
      `成交金额: ¥${formatMoney(Math.abs(data.net_amount))}，` +
      `手续费: ¥${formatMoney(data.fee)}`
    )

    // refresh cash from server
    try {
      const { getAssets } = await import('@/api/position')
      const assetRes = await getAssets()
      authStore.updateCash(assetRes.data.cash)
    } catch { /* keep optimistic value */ }

    // refresh stocks
    const stockRes = await (await import('@/api/stock')).getStocks()
    marketStore.updateStocks(stockRes.data)
  } catch (e) {
    // error handled by interceptor
  } finally {
    submitting.value = false
  }
}

onMounted(() => {
  // check query params
  if (route.query.stockId) {
    form.stock_id = Number(route.query.stockId)
  }
  if (route.query.direction) {
    form.direction = route.query.direction
  }
})
</script>

<style scoped lang="scss">
.fee-preview {
  font-size: 13px;
  color: #606266;
  line-height: 1.8;

  .total {
    margin-top: 4px;
    padding-top: 4px;
    border-top: 1px dashed #dcdfe6;
    font-size: 14px;
    color: #303133;
  }
}
</style>
