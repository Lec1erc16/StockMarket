"""StockMarket Web API entry point."""

import uvicorn

from src.config import web_config


def main() -> None:
    uvicorn.run(
        "src.api.main:app",
        host=web_config.host,
        port=web_config.port,
        reload=False,
    )


if __name__ == "__main__":
    main()
