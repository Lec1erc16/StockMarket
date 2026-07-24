import api from './index'

export function getPositions() {
  return api.get('/positions')
}

export function getAssets() {
  return api.get('/assets')
}
