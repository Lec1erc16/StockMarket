import { useMarketStore } from '@/stores/market'

let ws = null
let reconnectTimer = null
const RECONNECT_DELAY = 3000

export function connectMarket() {
  const token = localStorage.getItem('token')
  if (!token) return

  const wsBase = import.meta.env.VITE_WS_BASE || `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}`
  ws = new WebSocket(`${wsBase}/ws/market?token=${token}`)

  ws.onopen = () => {
    const store = useMarketStore()
    store.setConnected(true)
    console.log('[WS] 行情连接成功')
  }

  ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data)
      if (msg.event === 'market_close') {
        const store = useMarketStore()
        store.updateStocks(msg.data.stocks, msg.data.trade_date)
      }
    } catch (e) {
      console.error('[WS] 行情消息解析失败', e)
    }
  }

  ws.onclose = () => {
    const store = useMarketStore()
    store.setConnected(false)
    console.log('[WS] 行情连接断开，准备重连...')
    scheduleReconnect()
  }

  ws.onerror = (err) => {
    console.error('[WS] 行情连接错误', err)
    ws?.close()
  }
}

function scheduleReconnect() {
  if (reconnectTimer) clearTimeout(reconnectTimer)
  reconnectTimer = setTimeout(() => {
    const token = localStorage.getItem('token')
    if (token) {
      connectMarket()
    }
  }, RECONNECT_DELAY)
}

export function disconnectMarket() {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer)
    reconnectTimer = null
  }
  if (ws) {
    ws.close()
    ws = null
  }
}
