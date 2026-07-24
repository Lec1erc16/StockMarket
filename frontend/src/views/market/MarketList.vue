<template>
  <div class="market-page">
    <div class="page-header">
      <h2>行情中心</h2>
      <div>
        <el-tag v-if="marketStore.tradeDate > 0" type="info">
          虚拟交易日: 第 {{ marketStore.tradeDate }} 天
        </el-tag>
      </div>
    </div>

    <el-card shadow="never">
      <el-table
        :data="stocks"
        stripe
        highlight-current-row
        style="width: 100%"
        @row-click="goToDetail"
        v-loading="loading"
      >
        <el-table-column prop="code" label="代码" width="100" />
        <el-table-column prop="name" label="名称" width="140">
          <template #default="{ row }">
            <span class="stock-name">{{ row.name }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="industry" label="行业" width="100" />
        <el-table-column label="最新价" width="120" align="right">
          <template #default="{ row }">
            <span :class="colorClass(row.price, row.prev_close)">
              {{ formatPrice(row.price) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="涨跌幅" width="120" align="right">
          <template #default="{ row }">
            <span :class="colorClass(row.price, row.prev_close)">
              {{ priceChange(row.price, row.prev_close) }}%
            </span>
          </template>
        </el-table-column>
        <el-table-column label="前收盘" width="120" align="right">
          <template #default="{ row }">
            {{ formatPrice(row.prev_close) }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="160" align="center">
          <template #default="{ row }">
            <el-button size="small" type="primary" @click.stop="goTrade(row, 'BUY')">买入</el-button>
            <el-button size="small" type="danger" @click.stop="goTrade(row, 'SELL')">卖出</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useMarketStore } from '@/stores/market'
import { getStocks } from '@/api/stock'
import { formatPrice, priceChange, priceColorClass } from '@/utils/format'

const router = useRouter()
const marketStore = useMarketStore()
const loading = ref(false)

const stocks = computed(() => marketStore.stocks)

function colorClass(current, prev) {
  return priceColorClass(current, prev)
}

function goToDetail(row) {
  router.push(`/stock/${row.id}`)
}

function goTrade(row, direction) {
  router.push({ path: '/trade', query: { stockId: row.id, direction } })
}

onMounted(async () => {
  if (stocks.value.length === 0) {
    loading.value = true
    try {
      const res = await getStocks()
      marketStore.updateStocks(res.data)
    } catch (e) {
      console.error(e)
    } finally {
      loading.value = false
    }
  }
})
</script>

<style scoped lang="scss">
.market-page {
  .stock-name {
    font-weight: 600;
    color: #303133;
  }
}
</style>
