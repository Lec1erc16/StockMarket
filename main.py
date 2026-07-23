"""StockMarket 程序入口。

启动流程：
  1. 从 system_config 加载参数（失败则用默认）
  2. 创建 Tk 应用并运行
"""

from src.config import load_from_db
from src.gui import App


def main() -> None:
    load_from_db()
    App().run()


if __name__ == "__main__":
    main()
