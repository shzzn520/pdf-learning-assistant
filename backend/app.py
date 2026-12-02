"""WSGI 入口。

开发：python app.py        # 默认 0.0.0.0:8000，真机可用局域网 IP 访问
生产：gunicorn -w 4 -b 0.0.0.0:8000 "app:create_app()"

监听地址可用 HOST / PORT / DEBUG 环境变量覆盖：
    HOST=127.0.0.1 PORT=5000 DEBUG=1 python app.py
"""

import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "0.0.0.0"),      # 默认对外监听，否则手机连不上
        port=int(os.getenv("PORT", "8000")),
        debug=os.getenv("DEBUG", "0") == "1",
    )
