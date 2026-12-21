"""Run from this folder with python app.py (or start.bat)."""
import sys
import socket
import mysql.connector
from application import create_app
from application.db import check


def main():
    app = create_app()
    port = app.config["PORT"]
    with app.app_context():
        check()
    with socket.socket() as s:
        s.bind(("127.0.0.1",port))
    print(f"MySQL OK | http://127.0.0.1:{port}/ | Ctrl+C 停止")
    if "--check" not in sys.argv:
        app.run(host="127.0.0.1",port=port,debug=False,use_reloader=False)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, mysql.connector.Error) as exc:
        if isinstance(exc,mysql.connector.Error):
            print("MySQL 連線失敗。請核對服務、連接埠、帳密、SELECT 權限及兩份 SQL。錯誤碼",exc.errno)
        elif isinstance(exc,OSError):
            print("連接埠無法使用，請檢查 .env 的 PORT 和已啟動的程式。")
        else:
            print(str(exc))
        sys.exit(1)
