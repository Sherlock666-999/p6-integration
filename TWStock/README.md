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
2. AI智慧推薦先顯示12月21日20:00產生的12月22日開盤預測。切換持有3日／5日。盤中紀錄為12月16日已存在的參考買入價，兩種進場條件與日期不同。未補記漏掉的盤中預測。
3. 選「量價明細」「財務與法人」「新聞與公告」「歷史研究」，或進「AI智慧分析」核對資料時間、驗證分段與前瞻狀態。選2303或6770可驗證無對應模型時不會借用2330預測。
4. API 範例為 /api/v1/history/2330/?market=TWSE&limit=60 和 /api/v4/forecasts/2330/?view=summary。/healthz檢查程序，/readyz檢查展示庫。

## 5　範圍與排錯

- ZIP 有318筆可提供的快照資料。受限分鐘K與法人明細不隨包散布，兩張表保留結構。此時分時標示未附，仍可操作每日K線、成交量、技術指標、財務和預測。來源與時間詳見 [文件](docs/SOURCES.md)。
- 模型未在此包內重訓或推論。舊V3私有實驗、逐筆帳本、CI及排程未附。相關端點回傳限制狀態，不能據此判定舊模型通過或失敗。AI預測為模型估計，僅供參考，不保證實際獲利。
- 連線失敗請查 MySQL 服務、帳號授權主機、埠號、密碼與 .env 檔名，避免 .env.txt。若出現找不到表，確認首次建置的SQL執行結果。若亂碼，請使用utf8mb4匯入。Windows防火牆無須開放對外存取。
- 網站僅供本機展示。程式不連接原庫、不執行遠端工作、不寫入正式模型或自然前瞻帳本。

## 6　量化評估與重現

台積電的「次日開盤」可切換持有3日、5日，並讀取各自的觀望原因。按「甜蜜價、風險與新聞權重」開啟研究明細。研究頁有獨立的持有期切換。觀望時的限價只用來檢查條件，並無委託或預定投入。回放最大回撤是過去模擬一張的資產淨值跌幅，並非未來最大損失的上限。

分析使用台灣證券交易所、FinMind、富果本機授權資料與歷史金融事件，僅附彙總指標及一筆新聞特徵轉換實例。受限逐分行情、新聞原文與私人研究庫均未附。套件可查閱回放結果，並以Python重算歷史新聞修正實例及判斷依據，不能離線重訓原始模型。切換其他股票、資料日期不合或研究檔損壞時，保留原來的預測處理。正式機率仍取自CORE。

- 日期按順序分三段，訓練與測試間隔10個交易日。首段自2025年2月11日起，末段至2026年11月9日。這些是已研究的歷史日期。預測統計可重疊，持倉回測不重疊，退出當天不重入。
- 收盤後使用量價、技術指標、法人買賣超及已收盤的美股。新聞為CPI、非農、聯準會利率和台積電營收，按當時可得的版本去重，半衰期24小時，超過72小時失效。聯合估計與獨立機率修正分別對照未加新聞。獨立修正使用訓練期間依序預估的機率，將四項標準化訊號限制在正負3內，乘訓練係數後合計，對數勝算修正限制在正負0.25。另以原CORE機率為基準，將每則事件造成的多日、雙持有期誤差合為一個值，分來源向零收縮（20則中性事件的權重），再按訓練時各來源最大強度校正，修正上限為正負5個百分點。只示範最後一個有訊號的歷史日期。未通過多重比較，未套用至正式預測。
- 每種持倉從1,000萬元現金開始，以正成交量分鐘最低價嚴格低於限價估算進場，開盤更低則用開盤，否則依限價，未穿價仍持現金。收盤逐日計價，納入費稅及持股期間應得股利。波動調整為0.6%除以前20日波動率，上限八成，張數向下取整。計入零利息空手日，日報酬平均除以樣本標準差再乘252的平方根，僅作近似年化比較。另計淨值相對歷來高點的最大跌幅。
- 量價與法人、美股特徵只用已發生的市場資料估計開盤與限價。訓練期間以120個日期起算，每60筆向前推進並隔離10個交易日，依歷史預測誤差在原預測和市場模型間分配權重。新聞只調整研究機率，完全移出價格計算。合格價格先比較兩期同時獲利的條件機率，另檢查兩期淨報酬在加計0.10個百分點成本後是否仍為正。正式版會分開顯示試算與觀望判定。
- 設好展示庫後由專案目錄執行 .venv\Scripts\python.exe -m unittest discover -s tests 。測試包含預測保護、持有期風險、失效回退及歷史權重重算。

## 分時新聞與風險複算

在 2330 首頁開啟「甜蜜價、風險與新聞權重」，切換持有 3／5 日，再用新聞時點選單比較盤後、盤前、四個盤中時點和每 5 分鐘研究。分數來自歷史重建。同一日的多個時點按日等權，價格與機率分開評估。較早的日線事件等權實驗另列，以免混淆樣本與模型。

- 依序在三段歷史日期測試。以原機率作為對數勝算偏移量，加入一般校準、四類事件與已發生的價格反應。新聞修正僅取五項事件特徵的貢獻，總修正限於對數勝算正負 0.25。無訊號沿用原機率。利率不變不產生方向訊號。
- 每組至少需訓練 60 日、有新聞 20 日、12 則獨立事件，評估至少 30 日、有新聞 10 日、6 則事件，兩邊均須包含正負結果。每段前隔離 10 個交易日，不共用故事。區塊重抽 10,000 次，重新估計係數，校正 112 項比較。延後 5、15、30 分鐘再檢查。14 組均未達採用標準。
- 趨勢策略近 20 日含息報酬為正才參與。若波動高於該段訓練期中位數就改用原限價，否則開盤進場。只供比較。費稅、股利、空手日及起始資金一致。各種入場日期與額外成本的結果可展開檢查。單純順延起始日可能產生完全相同的交易清單，因此額外每隔一個持有週期評估一次，列出所有起點作敏感度檢查，未用於選擇參數。
- `application/services/quant_review.json` 只包含彙總及單筆歷史複算範例。服務檢查檔案雜湊、預測標的、日期與訓練時點，重算示例。檔案遺失或校驗失敗時仍可查看原預測。首頁不載入完整表格。新增的盤後複算只記錄當日研究結果，不取代前瞻帳本。
