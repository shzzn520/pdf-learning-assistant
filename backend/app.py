"""WSGI 入口。

开发：python app.py
生产：gunicorn -w 4 -b 0.0.0.0:8000 "app:app"
"""

from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
