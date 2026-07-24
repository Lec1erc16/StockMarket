import api from './index'

export async function downloadMyTrades() {
  const response = await api.get('/export/trades', { responseType: 'blob' })
  const blob = new Blob([response], { type: 'text/csv;charset=utf-8' })
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = 'my_trades.csv'
  link.click()
  window.URL.revokeObjectURL(url)
}

export async function downloadAllTrades() {
  const response = await api.get('/admin/export/trades', { responseType: 'blob' })
  const blob = new Blob([response], { type: 'text/csv;charset=utf-8' })
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = 'all_trades.csv'
  link.click()
  window.URL.revokeObjectURL(url)
}
