"""行情面板：股票列表 + 涨跌幅（v2.0 右侧预留负债区占位）。"""

import tkinter as tk
from tkinter import ttk
from decimal import Decimal

from src.dao import StockDao, get_connection
from src.services import MarketEngine
from src.config.settings import app_config


class MarketPanel(tk.Frame):
    def __init__(self, master, engine: MarketEngine) -> None:
        super().__init__(master)
        self.engine = engine
        self._build()
        self.refresh()

    def _build(self) -> None:
        cols = ("code", "name", "industry", "price", "change")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=15)
        for c, t, w in [("code", "代码", 80), ("name", "名称", 120),
                        ("industry", "行业", 100), ("price", "现价", 80),
                        ("change", "涨跌幅", 80)]:
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor=tk.CENTER)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)

        # [v2.0 预留] 右侧负债区占位
        placeholder = ttk.Frame(self, width=260)
        placeholder.pack(side=tk.RIGHT, fill=tk.Y, padx=5, pady=5)
        ttk.Label(placeholder, text="[v2.0]\n融资融券面板\n（v1.0 暂未开放）",
                  justify=tk.CENTER).pack(pady=40)

    def refresh(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        conn = get_connection()
        try:
            for s in StockDao(conn).list_all():
                prev = s.prev_close
                chg = (s.current_price - prev) / prev * 100 if prev else Decimal(0)
                self.tree.insert("", tk.END, values=(
                    s.code, s.name, s.industry, f"{s.current_price}",
                    f"{chg:+.2f}%",
                ))
        finally:
            conn.close()
