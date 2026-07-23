"""主窗口：组合各功能面板，轮询行情事件队列刷新 UI。"""

import tkinter as tk
from tkinter import ttk
from queue import Queue, Empty

from src.services import MarketEngine
from src.models import User
from .market_panel import MarketPanel
from .trade_panel import TradePanel
from .position_panel import PositionPanel


class MainWindow(tk.Frame):
    def __init__(self, master, user: User, engine: MarketEngine, queue: Queue) -> None:
        super().__init__(master)
        self.user = user
        self.engine = engine
        self.queue = queue
        self._build()
        self._poll_events()

    def _build(self) -> None:
        top = ttk.Frame(self)
        top.pack(fill=tk.X, padx=10, pady=5)
        ttk.Label(top, text=f"用户：{self.user.username}", font=("", 12)).pack(side=tk.LEFT)
        self.lbl_assets = ttk.Label(top, text="总资产：--")
        self.lbl_assets.pack(side=tk.RIGHT)

        nb = ttk.Notebook(self)
        nb.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.market_panel = MarketPanel(nb, engine=self.engine)
        self.trade_panel = TradePanel(nb, user=self.user)
        self.position_panel = PositionPanel(nb, user=self.user)
        nb.add(self.market_panel, text="行情")
        nb.add(self.trade_panel, text="交易")
        nb.add(self.position_panel, text="持仓/资产")

        # [v2.0 预留] 负债面板占位 —— v1.0 暂不显示
        # nb.add(MarginPanel(nb, user=self.user), text="融资融券")

        ctrl = ttk.Frame(self)
        ctrl.pack(fill=tk.X, padx=10, pady=5)
        ttk.Button(ctrl, text="启动行情", command=self.engine.start).pack(side=tk.LEFT, padx=5)
        ttk.Button(ctrl, text="暂停", command=self.engine.pause).pack(side=tk.LEFT, padx=5)
        ttk.Button(ctrl, text="继续", command=self.engine.resume).pack(side=tk.LEFT, padx=5)

        if self.user.is_admin:
            from .admin_panel import AdminPanel
            nb.add(AdminPanel(nb, engine=self.engine), text="管理员")

    def _poll_events(self) -> None:
        try:
            while True:
                event = self.queue.get_nowait()
                if event.kind == "close":
                    self.market_panel.refresh()
                    self.position_panel.refresh()
        except Empty:
            pass
        self.after(500, self._poll_events)
