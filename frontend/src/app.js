// 股票分析应用
document.addEventListener('DOMContentLoaded', function() {
    console.log('股票分析应用已加载');
    
    // 这里会调用后端 API 获取股票数据
    fetchStockData();
});

async function fetchStockData() {
    try {
        // 这里会调用后端 API
        const response = await fetch('http://localhost:8000/api/stocks');
        const data = await response.json();
        
        // 更新页面显示
        displayStockData(data);
    } catch (error) {
        console.error('获取股票数据失败:', error);
        document.getElementById('stock-list').innerHTML = 
            '<p class="error">加载数据失败，请稍后重试</p>';
    }
}

function displayStockData(stocks) {
    const stockList = document.getElementById('stock-list');
    
    if (stocks.length === 0) {
        stockList.innerHTML = '<p>暂无股票数据</p>';
        return;
    }
    
    let html = '';
    stocks.forEach(stock => {
        html += `
            <div class="stock-item">
                <strong>${stock.name}</strong> - ${stock.symbol}
                <br>价格: ¥${stock.price}
                <br>涨跌幅: ${stock.change}%
            </div>
        `;
    });
    
    stockList.innerHTML = html;
}