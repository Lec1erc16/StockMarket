export function formatMoney(val) {
  const num = Number(val)
  if (isNaN(num)) return '0.00'
  return num.toLocaleString('zh-CN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  })
}

export function formatPercent(val) {
  const num = Number(val)
  if (isNaN(num)) return '0.00%'
  return (num * 100).toFixed(2) + '%'
}

export function formatPrice(val) {
  const num = Number(val)
  if (isNaN(num)) return '0.00'
  return num.toFixed(2)
}

export function priceColorClass(current, prev) {
  const c = Number(current)
  const p = Number(prev)
  if (isNaN(c) || isNaN(p)) return 'price-flat'
  if (c > p) return 'price-up'
  if (c < p) return 'price-down'
  return 'price-flat'
}

export function priceChange(current, prev) {
  const c = Number(current)
  const p = Number(prev)
  if (isNaN(c) || isNaN(p) || p === 0) return '0.00'
  return ((c - p) / p * 100).toFixed(2)
}
