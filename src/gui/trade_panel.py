"""交易面板：买入/卖出表单。"""

import tkinter as tk
from tkinter import ttk, messagebox
from decimal import Decimal

from src.dao import StockDao, get_connection
from src.models import User, OrderDirection
from src.services import TradeService, TradeCommand


class TradePanel(tk.Frame):
    def __init__(self, master, user: User) -> None:
        super().__init__(master)
        self.user = user
        self._build()

    def _build(self) -> None:
        form = ttk.Frame(self)
        form.pack(padx=20, pady=20)

        self.var_stock = tk.StringVar()
        self.var_qty = tk.StringVar()
        self.var_price = tk.StringVar()

        ttk.Label(form, text="股票代码").grid(row=0, column=0, sticky="w", pady=6)
        ttk.Entry(form, textvariable=self.var_stock).grid(row=0, column=1, pady=6)
        ttk.Label(form, text="数量(手)").grid(row=1, column=0, sticky="w", pady=6)
        ttk.Entry(form, textvariable=self.var_qty).grid(row=1, column=1, pady=6)
        ttk.Label(form, text="价格(0=市价)").grid(row=2, column=0, sticky="w", pady=6)
        ttk.Entry(form, textvariable=self.var_price).grid(row=2, column=1, pady=6)

        btns = ttk.Frame(self)
        btns.grid(row=3, column=0, columnspan=2, pady=12)
        ttk.Button(btns, text="买入", command=lambda: self._trade(OrderDirection.BUY)).pack(side=tk.LEFT, padx=10)
        ttk.Button(btns, text="卖出", command=lambda: self._trade(OrderDirection.SELL)).pack(side=tk.LEFT, padx=10)

    def _trade(self, direction: OrderDirection) -> None:
        try:
            qty = int(self.var_qty.get()) * 100  # 手 -> 股
            price = Decimal(self.var_price.get()) if self.var_price.get() else Decimal(0)
            code = self.var_stock.get().strip()
        except ValueError:
            messagebox.showerror("错误", "数量必须为整数")
            return
        conn = get_connection()
        try:
            stock = StockDao(conn).find_by_code(code)
        finally:
            conn.close()
        if not stock:
            messagebox.showerror("错误", "股票不存在")
            return
        cmd = TradeCommand(direction=direction, stock_id=stock.id, qty=qty, price=price)
        result = TradeService().execute_trade(self.user.id, cmd)
        if result.success:
            messagebox.showinfo("成交", f"成交！净额 {result.net_amount}，费用 {result.fee}")
        else:
            messagebox.showerror("失败", "\n".join(result.errors))
