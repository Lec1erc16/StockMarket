from fastapi import FastAPI
from pydantic import BaseModel
from typing import List
import random
import time

app = FastAPI()

# 模拟股票数据
class Stock(BaseModel):
    name: str
    symbol: str
    price: float
    change: float

# 模拟数据库
mock_stocks = [
    Stock(name='贵州茅台', symbol='600519', price=1800.50, change=2.3),
    Stock(name='宁德时代', symbol='300750', price=250.80, change=-1.5),
    Stock(name='比亚迪', symbol='002594', price=280.20, change=3.1),
    Stock(name='招商银行', symbol='600036', price=35.60, change=0.8),
    Stock(name='中国平安', symbol='601318', price=52.30, change=-0.5)
]

@app.get('/api/stocks')
async def get_stocks():
    # 模拟网络延迟
    time.sleep(0.5)
    return mock_stocks

@app.get('/api/stocks/{symbol}')
async def get_stock(symbol: str):
    for stock in mock_stocks:
        if stock.symbol == symbol:
            return stock
    return {'error': '股票未找到'}

@app.get('/api/health')
async def health_check():
    return {'status': 'ok', 'message': 'API 服务正常运行'}