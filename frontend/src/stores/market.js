import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useMarketStore = defineStore('market', () => {
  const stocks = ref([])
  const tradeDate = ref(0)
  const connected = ref(false)

  function updateStocks(stockList, date) {
    const byId = new Map(stocks.value.map(s => [s.id, s]))
    for (const s of stockList) {
      const existing = byId.get(s.id)
      byId.set(s.id, existing ? { ...existing, ...s } : s)
    }
    stocks.value = Array.from(byId.values())
    if (date !== undefined) tradeDate.value = date
  }

  function updateSingleStock(stockData) {
    const idx = stocks.value.findIndex(s => s.id === stockData.id)
    if (idx !== -1) {
      stocks.value[idx] = { ...stocks.value[idx], ...stockData }
    }
  }

  function setConnected(val) {
    connected.value = val
  }

  return { stocks, tradeDate, connected, updateStocks, updateSingleStock, setConnected }
})
