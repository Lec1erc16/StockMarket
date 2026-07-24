import api from './index'

export function getUsers() {
  return api.get('/admin/users')
}

export function getUserPositions(userId) {
  return api.get(`/admin/users/${userId}/positions`)
}

export function deleteUser(userId) {
  return api.delete(`/admin/users/${userId}`)
}

export function resetUser(userId) {
  return api.post(`/admin/users/${userId}/reset`)
}

export function getAllTrades(limit = 500) {
  return api.get('/admin/trades', { params: { limit } })
}

export function getConfig() {
  return api.get('/admin/config')
}

export function updateConfig(values) {
  return api.put('/admin/config', { values })
}

export function controlMarket(action) {
  return api.post('/market/control', { action })
}
