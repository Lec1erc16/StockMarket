"""管理员面板：用户列表/持仓、注销、手动推进、参数配置。"""

import tkinter as tk
from tkinter import ttk, messagebox

from src.dao import UserDao, PositionDao, StockDao, get_connection
from src.models import UserStatus
from src.services import MarketEngine


class AdminPanel(tk.Frame):
    def __init__(self, master, engine: MarketEngine) -> None:
        super().__init__(master)
        self.engine = engine
        self._build()

    def _build(self) -> None:
        bar = ttk.Frame(self)
        bar.pack(fill=tk.X, padx=10, pady=5)
        ttk.Button(bar, text="手动推进1日", command=self.engine.step).pack(side=tk.LEFT, padx=5)
        ttk.Button(bar, text="刷新用户", command=self.refresh).pack(side=tk.LEFT, padx=5)

        cols = ("id", "username", "role", "cash", "status", "margin")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=12)
        for c, t, w in [("id", "ID", 50), ("username", "用户名", 120),
                        ("role", "角色", 60), ("cash", "现金", 120),
                        ("status", "状态", 80), ("margin", "负债", 50)]:
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor=tk.CENTER)
        self.tree.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        ops = ttk.Frame(self)
        ops.pack(pady=5)
        ttk.Button(ops, text="注销选中用户",
                   command=self._disable).pack(side=tk.LEFT, padx=10)
        ttk.Button(ops, text="查看持仓",
                   command=self._show_positions).pack(side=tk.LEFT, padx=10)
        self.refresh()

    def refresh(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        conn = get_connection()
        try:
            for u in UserDao(conn).list_all():
                self.tree.insert("", tk.END, values=(
                    u.id, u.username, u.role.value, f"{u.cash}",
                    u.status.value, "是" if u.margin_enabled else "否",
                ))
        finally:
            conn.close()

    def _disable(self) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        uid = int(self.tree.item(sel[0])["values"][0])
        conn = get_connection()
        try:
            UserDao(conn).soft_delete(uid)
        finally:
            conn.close()
        self.refresh()

    def _show_positions(self) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        uid = int(self.tree.item(sel[0])["values"][0])
        conn = get_connection()
        try:
            positions = PositionDao(conn).list_by_user(uid)
            stocks = {s.id: s for s in StockDao(conn).list_all()}
        finally:
            conn.close()
        lines = [f"用户 {uid} 持仓："]
        for p in positions:
            s = stocks.get(p.stock_id)
            lines.append(f"  {s.code if s else '?'} {s.name if s else ''} "
                         f"{p.qty}股 @ {p.avg_cost}")
        messagebox.showinfo("持仓", "\n".join(lines) or "无持仓")
