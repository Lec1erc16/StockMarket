"""持仓与资产面板：现金/总资产/净资产/收益率 + 持仓表（预留负债列）。"""

import tkinter as tk
from tkinter import ttk
from decimal import Decimal

from src.dao import PositionDao, StockDao, UserDao, get_connection
from src.models import User
from src.services import AssetCalculator
from src.config.settings import app_config


class PositionPanel(tk.Frame):
    def __init__(self, master, user: User) -> None:
        super().__init__(master)
        self.user = user
        self._build()
        self.refresh()

    def _build(self) -> None:
        info = ttk.Frame(self)
        info.pack(fill=tk.X, padx=10, pady=8)
        self.lbl_cash = ttk.Label(info, text="现金：--")
        self.lbl_assets = ttk.Label(info, text="总资产：--")
        self.lbl_liab = ttk.Label(info, text="总负债：--")   # [v2.0 预留] v1.0 显示 --
        self.lbl_net = ttk.Label(info, text="净资产：--")
        self.lbl_roi = ttk.Label(info, text="收益率：--")
        for i, w in enumerate([self.lbl_cash, self.lbl_assets, self.lbl_liab,
                              self.lbl_net, self.lbl_roi]):
            w.pack(side=tk.LEFT, padx=15)

        cols = ("code", "name", "qty", "avg_cost", "price", "value",
                "pnl", "type", "loan", "interest")  # 后三列为 [v2.0 预留]
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=12)
        for c, t, w in [("code", "代码", 70), ("name", "名称", 100),
                        ("qty", "数量", 70), ("avg_cost", "均价", 80),
                        ("price", "现价", 80), ("value", "市值", 90),
                        ("pnl", "浮盈", 90), ("type", "类型", 70),
                        ("loan", "负债", 80), ("interest", "利息", 80)]:
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor=tk.CENTER)
        self.tree.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        ttk.Button(self, text="刷新", command=self.refresh).pack(pady=5)

    def refresh(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        conn = get_connection()
        try:
            calc = AssetCalculator(conn)
            cash = calc.cash(self.user.id)
            assets = calc.total_assets(self.user.id)
            liab = calc.total_liabilities(self.user.id)   # v1.0 = 0
            net = assets - liab
            roi = (assets - app_config.init_cash) / app_config.init_cash * 100
            self.lbl_cash.config(text=f"现金：{cash}")
            self.lbl_assets.config(text=f"总资产：{assets}")
            self.lbl_liab.config(text=f"总负债：{liab if liab else '——'}")
            self.lbl_net.config(text=f"净资产：{net}")
            self.lbl_roi.config(text=f"收益率：{roi:+.2f}%")

            positions = PositionDao(conn).list_by_user(self.user.id)
            stocks = {s.id: s for s in StockDao(conn).list_all()}
            for p in positions:
                if p.qty <= 0:
                    continue
                s = stocks.get(p.stock_id)
                price = Decimal(s.current_price) if s else Decimal(0)
                value = price * p.qty
                pnl = (price - p.avg_cost) * p.qty
                self.tree.insert("", tk.END, values=(
                    s.code if s else "", s.name if s else "", p.qty,
                    f"{p.avg_cost}", f"{price}", f"{value}", f"{pnl}",
                    p.position_type.value,
                    f"{p.loan_amount}" if p.loan_amount else "——",
                    f"{p.interest_accrued}" if p.interest_accrued else "——",
                ))
        finally:
            conn.close()
