"""择栖本地版启动入口。

开发：python run.py
生产（更稳）：waitress-serve --listen=127.0.0.1:7788 run:app
"""

from app import create_app
from app.config import HOST, PORT

app = create_app()

if __name__ == "__main__":
    print(f"\n  Test Job Change · 本地求职工作台  http://{HOST}:{PORT}\n")
    app.run(host=HOST, port=PORT, debug=False, threaded=True, use_reloader=False)