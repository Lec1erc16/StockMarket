import api from './index'

export function createOrder(data) {
  return api.post('/orders', data)
}

export function getMyOrders(limit = 50) {
  return api.get('/orders', { params: { limit } })
}
