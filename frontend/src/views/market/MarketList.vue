<template>
  <div class="market-page">
    <div class="market-header">
      <div class="market-title">
        <h2>行情中心</h2>
        <el-tag :type="wsConnected ? 'success' : 'danger'" size="small" effect="dark">
          {{ wsConnected ? '实时行情' : '行情断开' }}
        </el-tag>
      </div>
      <div class="market-summary">
        <span class="summary-item">共 <strong>{{ stocks.length }}</strong> 只</span>
        <span class="summary-item price-up">上涨 <strong>{{ upCount }}</strong></span>
        <span class="summary-item price-down">下跌 <strong>{{ downCount }}</strong></span>
        <span class="summary-item">交易日 第 <strong>{{ tradeDate }}</strong> 天</span>
      </div>
    </div>

    <el-card shadow="never" class="stock-table-card">
      <div class="table-toolbar">
        <el-input
          v-model="searchText"
          placeholder="搜索股票代码或名称..."
          prefix-icon="Search"
          clearable
          style="width: 280px"
          size="default"
        />
        <el-select v-model="sortBy" size="default" style="width: 140px">
          <el-option label="涨幅排序" value="change" />
          <el-option label="价格排序" value="price" />
          <el-option label="名称排序" value="name" />
        </el-select>
      </div>

      <el-table
        :data="filteredStocks"
        stripe
        highlight-current-row
        style="width: 100%"
        @row-click="goToDetail"
        :default-sort="{ prop: 'change_pct', order: 'descending' }"
        row-class-name="stock-row"
      >
        <el-table-column prop="code" label="代码" width="100">
          <template #default="{ row }">
            <span class="stock-code">{{ row.code }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="name" label="名称" width="140">
          <template #default="{ row }">
            <span class="stock-name">{{ row.name }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="industry" label="行业" width="80">
          <template #default="{ row }">
            <el-tag size="small" type="info" effect="plain">{{ row.industry }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="最新价" width="120" align="right" sortable sort-by="price">
          <template #default="{ row }">
            <span class="price-cell" :class="getColor(row)">
              <span class="price-flash" :key="row.price">{{ formatPrice(row.price) }}</span>
            </span>
          </template>
        </el-table-column>
        <el-table-column label="涨跌额" width="110" align="right" sortable sort-by="change_amt">
          <template #default="{ row }">
            <span :class="getColor(row)">
              {{ getChangeAmt(row) >= 0 ? '+' : '' }}{{ formatPrice(getChangeAmt(row)) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="涨跌幅" width="110" align="right" sortable sort-by="change_pct">
          <template #default="{ row }">
            <span class="change-badge" :class="getColor(row)">
              {{ getChangePct(row) >= 0 ? '+' : '' }}{{ getChangePct(row) }}%
            </span>
          </template>
        </el-table-column>
        <el-table-column label="前收盘" width="110" align="right">
          <template #default="{ row }">
            <span class="price-prev">{{ formatPrice(row.prev_close) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="160" align="center" fixed="right">
          <template #default="{ row }">
            <el-button size="small" type="danger" plain @click.stop="goTrade(row, 'BUY')">买入</el-button>
            <el-button size="small" type="success" plain @click.stop="goTrade(row, 'SELL')">卖出</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useMarketStore } from '@/stores/market'
import { getStocks } from '@/api/stock'
import { formatPrice as fp, priceChange as calcChange } from '@/utils/format'

const router = useRouter()
const marketStore = useMarketStore()
const searchText = ref('')
const sortBy = ref('change')
const wsConnected = computed(() => marketStore.connected)
const stocks = computed(() => marketStore.stocks)
const tradeDate = computed(() => marketStore.tradeDate)

const upCount = computed(() => stocks.value.filter(s => Number(s.price) > Number(s.prev_close)).length)
const downCount = computed(() => stocks.value.filter(s => Number(s.price) < Number(s.prev_close)).length)

const filteredStocks = computed(() => {
  let list = [...stocks.value]
  if (searchText.value) {
    const q = searchText.value.toLowerCase()
    list = list.filter(s => s.code.includes(q) || s.name.toLowerCase().includes(q))
  }
  if (sortBy.value === 'change') {
    list.sort((a, b) => Number(calcChange(b.price, b.prev_close)) - Number(calcChange(a.price, a.prev_close)))
  } else if (sortBy.value === 'price') {
    list.sort((a, b) => Number(b.price) - Number(a.price))
  } else {
    list.sort((a, b) => a.name.localeCompare(b.name, 'zh'))
  }
  return list
})

function getColor(row) {
  const p = Number(row.price), prev = Number(row.prev_close)
  if (p > prev) return 'price-up'
  if (p < prev) return 'price-down'
  return 'price-flat'
}

function getChangeAmt(row) {
  return (Number(row.price) - Number(row.prev_close)).toFixed(2)
}

function getChangePct(row) {
  const p = Number(row.price), prev = Number(row.prev_close)
  if (prev === 0) return '0.00'
  return ((p - prev) / prev * 100).toFixed(2)
}

function formatPrice(val) { return fp(val) }

function goToDetail(row) { router.push(`/stock/${row.id}`) }
function goTrade(row, dir) { router.push({ path: '/trade', query: { stockId: row.id, direction: dir } }) }

onMounted(async () => {
  if (stocks.value.length === 0) {
    try {
      const res = await getStocks()
      marketStore.updateStocks(res.data)
    } catch (e) { console.error(e) }
  }
})
</script>

<style scoped lang="scss">
.market-page {
  .market-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 16px;

    .market-title {
      display: flex;
      align-items: center;
      gap: 10px;
      h2 { margin: 0; font-size: 20px; color: #303133; }
    }

    .market-summary {
      display: flex;
      gap: 20px;
      font-size: 13px;
      color: #909399;

      .summary-item strong { margin: 0 3px; }
    }
  }

  .stock-table-card {
    :deep(.el-card__body) { padding: 0; }
  }

  .table-toolbar {
    display: flex;
    justify-content: space-between;
    padding: 16px 20px;
    border-bottom: 1px solid #ebeef5;
  }

  .stock-code {
    font-family: 'Menlo', 'Consolas', monospace;
    font-weight: 600;
    color: #409eff;
  }

  .stock-name { font-weight: 500; color: #303133; }

  .price-cell {
    font-family: 'Menlo', 'Consolas', monospace;
    font-size: 15px;
    font-weight: 700;
  }

  .price-flash {
    transition: all 0.3s ease;
  }

  .change-badge {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 4px;
    font-weight: 600;
    font-size: 13px;
    font-family: 'Menlo', 'Consolas', monospace;
  }

  .price-prev {
    color: #909399;
    font-family: 'Menlo', 'Consolas', monospace;
    font-size: 13px;
  }

  :deep(.stock-row) {
    cursor: pointer;
    &:hover { background-color: #f5f7fa !important; }
  }
}
</style>
