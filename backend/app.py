"""Flask 开发入口。生产用 Gunicorn：gunicorn -w 4 -b 0.0.0.0:8000 'app:create_app()'"""
from app import create_app

application = create_app()

if __name__ == "__main__":
    application.run(host="0.0.0.0", port=8000, debug=False)
