import tkinter as tk
from tkinter import ttk, messagebox
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib

# 设置中文字体，防止乱码
matplotlib.rcParams['font.sans-serif'] = ['SimHei']
matplotlib.rcParams['axes.unicode_minus'] = False

# 导入登录窗口类
from login_window import LoginWindow


class StockMarketApp:
    def __init__(self, root):
        self.root = root
        self.root.title("StockMarket v1.0 - 股票交易")
        self.root.geometry("1000x700")

        # 当前登录用户信息 (初始为None，表示未登录)
        self.current_user = None

        # 模拟股票池 (实际应从后端行情接口获取)
        self.stocks = [
            {"code": "600519.SH", "name": "贵州茅台", "price": 1800.00, "mu": 0.05, "sigma": 0.2},
            {"code": "000858.SZ", "name": "五粮液", "price": 150.00, "mu": 0.08, "sigma": 0.25},
            {"code": "601318.SH", "name": "中国平安", "price": 45.00, "mu": 0.03, "sigma": 0.15},
        ]

        # 创建菜单栏
        self._create_menu()

        # 创建状态栏
        self.status_label = tk.Label(root, text="未登录", bd=1, relief=tk.SUNKEN, anchor=tk.W)
        self.status_label.pack(side=tk.BOTTOM, fill=tk.X)

        # 创建主内容区域 (初始隐藏，登录后显示)
        self.main_frame = tk.Frame(root)
        self.main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # 创建登录窗口
        # 注意：这里需要传入一个回调函数，当登录成功时调用
        self.login_window = LoginWindow(self.root, self._on_login_success)

    def _on_login_success(self, username):
        """登录成功后的回调"""
        self.current_user = {
            "username": username,
            "cash": 1000000.0,  # 模拟初始资金
            "positions": {}  # 模拟持仓
        }

        # 更新状态栏
        self.status_label.config(text=f"已登录: {username} | 总资产: ¥1,000,000.00")

        # 关闭登录窗口
        self.login_window.window.destroy()

        # 显示主界面
        self._show_main_interface()

    def _show_main_interface(self):
        """显示主界面内容"""
        # 创建标签页
        self.notebook = ttk.Notebook(self.main_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # 创建各个面板
        self.market_panel = MarketPanel(self.notebook)
        self.trade_panel = TradePanel(self.notebook)
        self.position_panel = PositionPanel(self.notebook)
        self.settings_panel = SettingsPanel(self.notebook)

        # 添加到标签页
        self.notebook.add(self.market_panel, text="行情")
        self.notebook.add(self.trade_panel, text="交易")
        self.notebook.add(self.position_panel, text="持仓")
        self.notebook.add(self.settings_panel, text="设置")

        # 初始化行情数据 (模拟)
        self.market_panel.update_table(self._get_mock_market_data())

    def _get_mock_market_data(self):
        """模拟行情数据"""
        return [
            ("600519", "贵州茅台", 1800.00, "+2.5%", 10000),
            ("000858", "五粮液", 150.00, "-1.2%", 8000),
            ("601318", "中国平安", 45.00, "+0.8%", 15000),
            ("000001", "平安银行", 12.00, "-0.5%", 20000),
        ]

    def _create_menu(self):
        """创建菜单栏"""
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        # 文件菜单
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="文件", menu=file_menu)
        file_menu.add_command(label="退出", command=self.root.quit)

        # 帮助菜单
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="帮助", menu=help_menu)
        help_menu.add_command(label="关于", command=self._show_about)

    def _show_about(self):
        messagebox.showinfo("关于", "StockMarket v1.0\n股票交易模拟器\n© 2024")


# --- 行情面板 ---
class MarketPanel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)

        # 股票列表 Treeview
        columns = ("code", "name", "price", "change", "volume")
        self.tree_market = ttk.Treeview(self, columns=columns, show="headings")
        for col in columns:
            self.tree_market.heading(col, text=col)
            self.tree_market.column(col, width=100)
        self.tree_market.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # 刷新按钮
        ttk.Button(self, text="刷新行情", command=self.refresh_market).pack(pady=5)

        # 走势图 (matplotlib)
        self.fig_market, self.ax_market = plt.subplots(figsize=(5, 3))
        self.canvas_market = FigureCanvasTkAgg(self.fig_market, master=self)
        self.canvas_market.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    def update_table(self, data):
        for item in self.tree_market.get_children():
            self.tree_market.delete(item)
        for row in data:
            self.tree_market.insert("", tk.END, values=row)

    def refresh_market(self):
        # 模拟数据刷新
        mock_data = [
            ("600519", "贵州茅台", f"{1800 + (10 * (hash('600519') % 20) - 10) / 100:.2f}",
             f"{(10 * (hash('600519') % 20) - 10) / 100:+.2f}%", "10000"),
            ("000858", "五粮液", f"{150 + (10 * (hash('000858') % 20) - 10) / 100:.2f}",
             f"{(10 * (hash('000858') % 20) - 10) / 100:+.2f}%", "8000"),
            ("601318", "中国平安", f"{45 + (10 * (hash('601318') % 20) - 10) / 100:.2f}",
             f"{(10 * (hash('601318') % 20) - 10) / 100:+.2f}%", "15000"),
            ("000001", "平安银行", f"{12 + (10 * (hash('000001') % 20) - 10) / 100:.2f}",
             f"{(10 * (hash('000001') % 20) - 10) / 100:+.2f}%", "20000"),
        ]
        self.update_table(mock_data)

        # 更新走势图 (模拟)
        self.ax_market.clear()
        self.ax_market.plot([1, 2, 3, 4, 5], [100, 102, 98, 105, 103], marker='o')
        self.ax_market.set_title("贵州茅台 (模拟走势)")
        self.canvas_market.draw()


# --- 交易面板 ---
class TradePanel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)

        frame_trade = ttk.Frame(self)
        frame_trade.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # 选择股票
        ttk.Label(frame_trade, text="股票代码:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.var_stock = tk.StringVar()
        self.combo_stock = ttk.Combobox(frame_trade, textvariable=self.var_stock,
                                        values=["600519", "000858", "601318", "000001"])
        self.combo_stock.grid(row=0, column=1, pady=5)

        # 交易方向
        ttk.Label(frame_trade, text="方向:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.var_direction = tk.StringVar(value="BUY")
        ttk.Radiobutton(frame_trade, text="买入", variable=self.var_direction, value="BUY").grid(row=1, column=1,
                                                                                                 sticky=tk.W)
        ttk.Radiobutton(frame_trade, text="卖出", variable=self.var_direction, value="SELL").grid(row=1, column=2,
                                                                                                  sticky=tk.W)

        # 数量
        ttk.Label(frame_trade, text="数量 (股):").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.entry_qty = tk.Entry(frame_trade)
        self.entry_qty.grid(row=2, column=1, pady=5)

        # 提交按钮
        ttk.Button(frame_trade, text="提交交易", command=self.submit_trade).grid(row=3, column=0, columnspan=2, pady=10)

        # 交易记录
        ttk.Label(frame_trade, text="最近交易:").grid(row=4, column=0, sticky=tk.W, pady=5)
        self.text_trade_log = tk.Text(frame_trade, height=5, width=50)
        self.text_trade_log.grid(row=4, column=1, sticky=tk.W, pady=5)

    def submit_trade(self):
        stock_code = self.var_stock.get()
        direction = self.var_direction.get()
        qty_str = self.entry_qty.get()

        if not stock_code or not qty_str:
            messagebox.showwarning("错误", "请填写完整信息")
            return

        try:
            qty = int(qty_str)
            if qty < 100 or qty % 100 != 0:
                messagebox.showwarning("错误", "数量必须是 100 的整数倍")
                return

            # 模拟交易逻辑 (实际应调用后端 API)
            # 这里简化处理，假设所有股票都存在且价格固定
            price = 100.0  # 模拟价格
            cost = price * qty

            if direction == "BUY":
                # 这里应该检查当前用户的现金
                self.log_trade(f"买入 {stock_code} {qty}股 @ {price:.2f}")
            else:
                # 这里应该检查当前用户的持仓
                self.log_trade(f"卖出 {stock_code} {qty}股 @ {price:.2f}")

            messagebox.showinfo("成功", "交易提交成功！")
            self.entry_qty.delete(0, tk.END)
        except ValueError:
            messagebox.showerror("错误", "数量必须是整数")

    def log_trade(self, msg):
        self.text_trade_log.insert(tk.END, msg + "\n")
        self.text_trade_log.see(tk.END)


# --- 持仓面板 ---
class PositionPanel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)

        columns = ("code", "name", "qty", "avg_price", "market_value")
        self.tree_positions = ttk.Treeview(self, columns=columns, show="headings")
        for col in columns:
            self.tree_positions.heading(col, text=col)
            self.tree_positions.column(col, width=100)
        self.tree_positions.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        ttk.Button(self, text="刷新持仓", command=self.refresh_positions).pack(pady=5)

    def refresh_positions(self):
        for item in self.tree_positions.get_children():
            self.tree_positions.delete(item)

        # 模拟持仓数据
        mock_positions = [
            ("600519", "贵州茅台", 100, "1750.00", "180000.00"),
            ("000858", "五粮液", 500, "145.00", "75000.00"),
        ]
        for row in mock_positions:
            self.tree_positions.insert("", tk.END, values=row)


# --- 设置面板 ---
class SettingsPanel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)

        frame_settings = ttk.Frame(self)
        frame_settings.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # 系统参数
        ttk.Label(frame_settings, text="系统参数:").grid(row=0, column=0, sticky=tk.W, pady=5)
        ttk.Label(frame_settings, text="初始资金:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.entry_initial_cash = tk.Entry(frame_settings)
        self.entry_initial_cash.insert(0, "1000000")
        self.entry_initial_cash.grid(row=1, column=1, pady=5)

        ttk.Label(frame_settings, text="破产阈值 (%):").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.entry_bankruptcy_threshold = tk.Entry(frame_settings)
        self.entry_bankruptcy_threshold.insert(0, "50")
        self.entry_bankruptcy_threshold.grid(row=2, column=1, pady=5)

        # --- v2.0 扩展点：负债区占位 ---
        ttk.Separator(frame_settings, orient=tk.HORIZONTAL).grid(row=3, column=0, columnspan=2, sticky="ew", pady=10)

        ttk.Label(frame_settings, text="负债系统 (v2.0):", font=("Arial", 10, "bold")).grid(row=4, column=0,
                                                                                            sticky=tk.W, pady=5)

        # 负债开关 (v1.0 置灰)
        self.var_margin_enabled = tk.BooleanVar(value=False)
        ttk.Checkbutton(frame_settings, text="开启负债交易", variable=self.var_margin_enabled, state="disabled").grid(
            row=5, column=0, sticky=tk.W, pady=5)

        # 担保比例面板 (v1.0 置灰)
        ttk.Label(frame_settings, text="维持担保比例:").grid(row=6, column=0, sticky=tk.W, pady=5)
        self.lbl_margin_ratio = ttk.Label(frame_settings, text="N/A", foreground="gray")
        self.lbl_margin_ratio.grid(row=6, column=1, sticky=tk.W, pady=5)

        ttk.Button(frame_settings, text="保存设置", command=self.save_settings).grid(row=7, column=0, columnspan=2,
                                                                                     pady=10)

    def save_settings(self):
        messagebox.showinfo("提示", "设置已保存 (v1.0 仅前端模拟)")


if __name__ == "__main__":
    root = tk.Tk()
    app = StockMarketApp(root)
    root.mainloop()