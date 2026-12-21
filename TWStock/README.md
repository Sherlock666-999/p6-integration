# 包你發台股網

整合即時行情、財務資訊與AI預測之台股智慧分析系統
TWStock Intelligent Market Analytics

這是獨立的 Flask 期末展示版。資料來自真實行情、公告、財報與原CORE模型的已保存結果。收盤快照截至2026年12月21日。瀏覽器重新整理會重讀本機MySQL，不會自動下載、訓練或下單。開啟來源連結才需要外網。網站免登入，MySQL需要本機唯讀帳號。

## 1　環境

Windows 11、Python 3.10.11、MySQL Community Server 8.4.11、Flask 3.1.2、MySQL Connector/Python 9.5.0。使用 Edge 或 Chrome。安裝 Python 時需有 pip 及 venv。安裝依賴需網路或預先備好的套件。所有前端資源都在 application/static，不需 Node、Django、富果金鑰或舊網站。

將 ZIP 完整解壓，在 TWStock 目錄開啟命令提示字元（cmd.exe）。以下使用 MySQL 3306。如本機使用不同連接埠，請同步修改命令及 .env。僅使用獨立本機測試實例，不使用原站資料庫。若 mysql 不在 PATH，改用安裝目錄內 mysql.exe 的完整路徑並加雙引號。

## 2　建立空展示庫

在 cmd.exe 中以具建庫權限的本機帳號執行。輸入密碼時不會顯示字元。

```bat
mysql --host=127.0.0.1 --port=3306 --user=root -p --default-character-set=utf8mb4
```

先查身分、埠號和庫名，確認這是獨立實例且沒有同名庫。如果已存在，先停止操作並確認來源，禁止在原有資料表上重複匯入。

```sql
SELECT @@hostname, @@port, CURRENT_USER();
SHOW DATABASES LIKE 'twstock_final_demo';
CREATE DATABASE twstock_final_demo CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER 'demo_reader'@'localhost' IDENTIFIED BY RANDOM PASSWORD;
GRANT SELECT ON twstock_final_demo.* TO 'demo_reader'@'localhost';
SHOW GRANTS FOR 'demo_reader'@'localhost';
EXIT
```

建立帳號時保存 MySQL 回傳的隨機密碼於本機。若有同名帳號，請另選未使用的帳號並同步調整。管理帳號只負責本機建置，網站拒絕 root 登入。兩個匯入命令須逐一執行，遇錯請停止。

```bat
mysql --host=127.0.0.1 --port=3306 --user=root -p --default-character-set=utf8mb4 twstock_final_demo < database\schema.sql
mysql --host=127.0.0.1 --port=3306 --user=root -p --default-character-set=utf8mb4 twstock_final_demo < database\demo_data.sql
mysql --host=127.0.0.1 --port=3306 --user=demo_reader -p twstock_final_demo -e "SHOW TABLES; SELECT stock_id,trade_date,close_price FROM daily_prices WHERE stock_id='2330' ORDER BY trade_date DESC LIMIT 1;"
```

預期8張表，2330最新日期為2026-12-21，收盤2195元。若使用 PowerShell，可在 MySQL 用戶端連入新庫，再依序執行 `SOURCE database/schema.sql` 和 `SOURCE database/demo_data.sql`。

## 3　設定及啟動

```bat
copy /-Y .env.example .env
notepad .env
setup.bat
start.bat
```

在 .env 填入 DB_PASSWORD、DB_PORT 和 DB_USER。若含井號或空白，請以單引號包住內容，密碼中的單引號需跳脫。DB_HOST 僅限127.0.0.1，DB_NAME 固定 twstock_final_demo。PORT 預設8126。請勿上傳 .env。批次檔從自身所在資料夾執行，不會建立或清空資料庫。setup.bat 首次找不到 .env 會建立空白設定範本並停止，填好後重跑一次。

開啟 [http://127.0.0.1:8126/](http://127.0.0.1:8126/)，使用 HTTP。停止請按 Ctrl+C。若埠號被占用，可將 .env 的 PORT 改為8127再啟動。不要使用原站8125或原資料庫33308。

不使用批次檔時，在完成匯入及 .env 後執行下列命令。

```bat
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -X utf8 app.py --check
.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests
.venv\Scripts\python.exe -X utf8 app.py
```

未安裝 py 啟動器時，將 py -3 換成 python。兩份依賴清單完全一致。測試會在測試客戶端模擬503與500，預期出現兩筆錯誤日誌，不會修改資料。

## 4　操作

1. 搜尋「2330」或「台積電」。總覽可切換60日、5日、1月、走勢與K線。移動滑鼠或使用方向鍵檢查成交量，按空白鍵鎖定，Escape解除。
2. AI智慧推薦先顯示12月21日盤後產生的12月22日開盤預覽。切換持有3日／5日。盤中紀錄為12月16日已存在的參考買入價，兩種進場條件與日期不同。未補記漏掉的盤中預測。
3. 選「量價明細」「財務與法人」「新聞與公告」「歷史研究」，或進「AI智慧分析」核對資料時間、驗證分段與前瞻狀態。選2303或6770可驗證無對應模型時不會借用2330預測。
4. API 範例為 /api/v1/history/2330/?market=TWSE&limit=60 和 /api/v4/forecasts/2330/?view=summary。/healthz檢查程序，/readyz檢查展示庫。

## 5　範圍與排錯

- ZIP 有317筆可提供的快照資料。受限分鐘K與法人明細不隨包散布，兩張表保留結構。此時分時標示未附，仍可操作每日K線、成交量、技術指標、財務和預測。來源與時間詳見 [文件](docs/SOURCES.md)。
- 模型未在此包內重訓或推論。舊V3私有實驗、逐筆帳本、CI及排程未附。相關端點回傳限制狀態，不能據此判定舊模型通過或失敗。AI預測為模型估計，僅供參考，不保證實際獲利。
- 連線失敗請查 MySQL 服務、帳號授權主機、埠號、密碼與 .env 檔名，避免 .env.txt。若出現找不到表，確認首次建置的SQL執行結果。若亂碼，請使用utf8mb4匯入。Windows防火牆無須開放對外存取。
- 網站僅供本機展示。程式不連接原庫、不執行遠端工作、不寫入正式模型或自然前瞻帳本。
