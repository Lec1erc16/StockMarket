"""应用入口：管理窗口切换与行情事件队列。"""

import tkinter as tk
from queue import Queue

from src.services import MarketEngine
from .login_window import LoginWindow
from .main_window import MainWindow


class App:
    """顶层应用控制器：持有 Tk root、事件队列、行情引擎，管理窗口切换。"""

    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("StockMarket 股票交易模拟器")
        self.root.geometry("1100x720")
        self.event_queue: Queue = Queue()
        self.engine = MarketEngine(self.event_queue)
        self.current_user = None
        self._frame: tk.Frame | None = None

    def run(self) -> None:
        self.show_login()
        self.root.mainloop()

    def show_login(self) -> None:
        self._swap(LoginWindow(self.root, on_success=self.on_login))

    def on_login(self, user) -> None:
        self.current_user = user
        self.show_main()

    def show_main(self) -> None:
        self._swap(MainWindow(self.root, user=self.current_user,
                              engine=self.engine, queue=self.event_queue))

    def _swap(self, frame: tk.Frame) -> None:
        if self._frame is not None:
            self._frame.destroy()
        self._frame = frame
        self._frame.pack(fill=tk.BOTH, expand=True)
