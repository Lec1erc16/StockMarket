"""登录/注册窗口。"""

import tkinter as tk
from tkinter import messagebox, ttk

from src.services import AuthService
from src.models import UserRole


class LoginWindow(tk.Frame):
    def __init__(self, master, on_success) -> None:
        super().__init__(master)
        self.on_success = on_success
        self._build()

    def _build(self) -> None:
        ttk.Label(self, text="StockMarket 登录", font=("", 16)).pack(pady=20)
        form = ttk.Frame(self)
        form.pack(padx=40)
        self.var_user = tk.StringVar()
        self.var_pwd = tk.StringVar()
        ttk.Label(form, text="用户名").grid(row=0, column=0, sticky="w", pady=5)
        ttk.Entry(form, textvariable=self.var_user).grid(row=0, column=1, pady=5)
        ttk.Label(form, text="密码").grid(row=1, column=0, sticky="w", pady=5)
        ttk.Entry(form, textvariable=self.var_pwd, show="*").grid(row=1, column=1, pady=5)
        btns = ttk.Frame(self)
        btns.pack(pady=15)
        ttk.Button(btns, text="登录", command=self._login).pack(side=tk.LEFT, padx=8)
        ttk.Button(btns, text="注册", command=self._register).pack(side=tk.LEFT, padx=8)

    def _login(self) -> None:
        try:
            result = AuthService.login(self.var_user.get().strip(), self.var_pwd.get())
            self.on_success(result.user)
        except Exception as e:
            messagebox.showerror("登录失败", str(e))

    def _register(self) -> None:
        try:
            user = AuthService.register(self.var_user.get().strip(), self.var_pwd.get())
            messagebox.showinfo("注册成功", f"已注册用户：{user.username}，初始资金已到账")
        except Exception as e:
            messagebox.showerror("注册失败", str(e))
