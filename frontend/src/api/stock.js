import api from './index'

export function getStocks() {
  return api.get('/stocks')
}

export function getStockDetail(id) {
  return api.get(`/stocks/${id}`)
}

export function getKline(id, limit = 30) {
  return api.get(`/stocks/${id}/kline`, { params: { limit } })
}
