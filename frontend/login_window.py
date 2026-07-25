# frontend/src/login_window.py
# 这个文件负责创建和管理登录窗口

import tkinter as tk
from tkinter import messagebox


class LoginWindow:
    def __init__(self, root, on_login_success):
        """
        初始化登录窗口
        :param root: 主窗口对象
        :param on_login_success: 登录成功后的回调函数
        """
        self.root = root
        self.on_login_success = on_login_success  # 保存回调函数

        # 创建一个新的顶级窗口（登录窗口）
        self.window = tk.Toplevel(root)
        self.window.title("StockMarket v1.0 - 登录")
        self.window.geometry("300x200")  # 设置窗口大小
        self.window.resizable(False, False)  # 禁止调整窗口大小

        # 让登录窗口居中显示
        self.window.transient(root)
        self.window.grab_set()

        # 创建界面元素
        self._create_widgets()

    def _create_widgets(self):
        """创建登录窗口的界面元素"""
        # 用户名标签和输入框
        tk.Label(self.window, text="用户名:").pack(pady=(20, 5))
        self.username_entry = tk.Entry(self.window, width=20)
        self.username_entry.pack()
        self.username_entry.focus_set()  # 自动聚焦到用户名输入框

        # 密码标签和输入框
        tk.Label(self.window, text="密  码:").pack(pady=(10, 5))
        self.password_entry = tk.Entry(self.window, show="*", width=20)  # show="*" 表示密码以星号显示
        self.password_entry.pack()

        # 登录按钮
        tk.Button(self.window, text="登录", command=self._do_login, width=10).pack(pady=15)

        # 绑定回车键，按回车也能登录
        self.window.bind('<Return>', lambda event: self._do_login())

    def _do_login(self):
        """处理登录逻辑"""
        username = self.username_entry.get().strip()  # 获取用户名并去除空格
        password = self.password_entry.get().strip()  # 获取密码并去除空格

        # 检查用户名和密码是否为空
        if not username or not password:
            messagebox.showwarning("提示", "用户名和密码不能为空！")
            return

        # TODO: 这里将来会调用后端的认证服务
        # 例如: user = self.app_service.login(username, password)

        # 模拟登录成功 (实际项目中请替换为真实逻辑)
        if username == "admin" and password == "123456":
            self.on_login_success(username)  # 调用回调函数，传递用户名
        else:
            messagebox.showerror("错误", "用户名或密码错误！")