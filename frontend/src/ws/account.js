import { useAuthStore } from '@/stores/auth'

let ws = null
let reconnectTimer = null
const RECONNECT_DELAY = 3000
let onAssetUpdate = null

export function connectAccount(callback) {
  const token = localStorage.getItem('token')
  if (!token) return

  onAssetUpdate = callback

  const wsBase = import.meta.env.VITE_WS_BASE || `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}`
  ws = new WebSocket(`${wsBase}/ws/account?token=${token}`)

  ws.onopen = () => {
    console.log('[WS] 账户连接成功')
  }

  ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data)
      if (msg.event === 'asset_update') {
        const authStore = useAuthStore()
        authStore.updateCash(msg.data.cash)
        if (onAssetUpdate) {
          onAssetUpdate(msg.data)
        }
      }
    } catch (e) {
      console.error('[WS] 账户消息解析失败', e)
    }
  }

  ws.onclose = () => {
    console.log('[WS] 账户连接断开，准备重连...')
    scheduleReconnect()
  }

  ws.onerror = (err) => {
    console.error('[WS] 账户连接错误', err)
    ws?.close()
  }
}

function scheduleReconnect() {
  if (reconnectTimer) clearTimeout(reconnectTimer)
  reconnectTimer = setTimeout(() => {
    const token = localStorage.getItem('token')
    if (token) {
      connectAccount(onAssetUpdate)
    }
  }, RECONNECT_DELAY)
}

export function disconnectAccount() {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer)
    reconnectTimer = null
  }
  if (ws) {
    ws.close()
    ws = null
  }
  onAssetUpdate = null
}
