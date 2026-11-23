# P0 完成報告

## 2026-11-20 補充：成交情境與基準回放

research_limit_orders 與 research_limit_comparison 已補限價時序、股別、有效日、交易限制缺漏、無量、鎖價、跳空、恰好觸價與滑價不能突破限價。原 ATR 保留，同成本 OOS 回放 1,427 次原假設成交；新代理排除 108 次僅碰價位，為 1,319 次，收益未改善。沒有實際券商成交或 PIT 證據。全套 373 passed、51 skipped、10 warnings；見 docs/v3/V3_LIMIT_ORDER_COMPARISON_REPORT.md。P0 整體仍未宣稱全部通過。

## 2026-11-20 補充：成本情境已實作

原先缺少的可設定折扣、最低費、取整、稅率日期及滑價已在單一 trading_costs 介面補上，保留比例基準。歷史券商實際契約與成交可得性仍不足。新增測試及真實固定樣本成本比較見 docs/v3/V3_COST_SENSITIVITY_REPORT.md；全套 346 passed、51 skipped、10 warnings。歷史段落保留為當時紀錄，不代表本輪仍未執行同項工作。

**專案：** 台股智慧投資決策系統 V3.0  
**日期：** 2026-11-19（Asia/Taipei）  
**工作目錄：** work/p6-integration  
**範圍：** 完成 P0 可由現有程式碼確認的回測時間、成交成本及資料對齊修正；另完成 P1 詳細設計。未開始 P2～P6。

## 結論

已修正盤中分鐘回測的未完成 K 線切點、成交假設及零成交量 K 使用方式；將盤中回測與隔日區間共用一個明確標示為「比例成本估算」的交易成本函式。量價評分門檻沒有調高，新增的限制會讓不完整資料或不充分驗證維持「待驗證」。

**V3-P0 狀態：RESEARCH_ONLY。** 程式邊界修正、隔離測試與既有回歸已通過；歷史 PIT 可得時間、完整券商成本、可執行的舊版對照與真實樣本外重跑仍未全部具備，因此不能把整個 V3-P0 宣稱為統計驗證完成。

這代表**回測程式的時間與成本假設較明確，不代表策略已證明有預測能力**。本輪沒有連接 MySQL、呼叫行情供應商、重跑實際歷史樣本或在 8125 驗收。現有分鐘 K 資料列沒有每列 available_at，因此不能證明舊樣本在當時已經到站；目前不得產生或宣稱有效樣本外勝率。

## 計畫與現況差異

V3.0 PDF 規劃由 P0 到 P6；工作區中的 TASKS.md 與原始碼記錄則顯示此專案已經有 Django、行情、新聞、法人、盤中評估等較後期功能，工作紀錄甚至已進入 P8。README.md 仍自稱 v1.1 並描述部分分析模組未接通，與目前原始碼存在文件進度落差。主控規格所稱 V3-P0～P6 是新量化工作流，不等同舊計畫／TASKS 的歷史 P0～P6。本輪只修新 V3-P0 涉及的盤中回測邊界，保留其他現有功能與資料，不回退專案、不做資料庫異動，也不把後期功能重新標成已由本輪驗證。

## P0 檢查與修正

| 檢查項目 | 檢查結果及修正 | 位置／驗證 |
|---|---|---|
| 分鐘 K 完成時間 | 舊回測以 K 線開始時間切訊號；10:30 訊號可能讀到 10:30–10:31 尚未完成的 K。改以 started_at + 1 分鐘 <= signal_at 為資料截止，data_as_of 使用 K 線完成時間。儲存服務亦要求完成時間不晚於實際取得時間。 | market/services/intraday_entry_model.py：MinuteBar.completed_at、minute_bar_completed_by、walk_forward_backtest；market/services/minute_candles.py：_bar_records。回歸測試涵蓋 10:30 邊界。 |
| 訊號與模擬成交 | 明確分開訊號時間、資訊截止時間及成交時間；成交採訊號後第一根有成交量 K 的開盤價，排除零成交量 K。這仍是歷史 OHLCV 的代理成交價，不能代表限價委託一定成交或實際滑價。 | walk_forward_backtest 回傳 signal_at、information_cutoff、entry_at、entry_price；tests/test_intraday_entry_model.py。 |
| 未來資料與日期對齊 | 一個回測 session 僅能含同一台北交易日期的時區感知 K；拒絕重複日期、混日及未來日期的歷史 session。訓練在前、測試在後，固定依時間順序 70/30 切分。 | market/services/intraday_entry_model.py：_session_date、classify_completed_bars、walk_forward_backtest；對應日期混合測試。 |
| 跨股票隔離 | ORM 盤中評估以指定 Instrument 篩選；管理命令逐檔執行。純模型 MinuteBar 不含股票代號，因此單靠模型函式無法辨識呼叫端誤把不同股票混成一組。現有邊界由查詢端隔離；仍應在後續資料集／回測介面加入 instrument key，才能在模型層拒絕混股。 | market/services/minute_candles.py：build_entry_evaluation；market/management/commands/backtest_entry_model.py。 |
| 重複量價計算 | 統一以當日有效累積成交量計算量比及成交量加權典型價，避免在後續中間變數再次加總同一批成交量。典型價代理為 (O+H+L+C)/4，不是逐筆 VWAP。 | classify_completed_bars。現有資料源成交量單位為張；須維持與歷史同時段基準一致。 |
| 交易成本 | 新增共用 Decimal 比例估算：買進手續費率 0.1425%、賣出手續費率 0.1425%、一般賣出證交稅 0.3%。盤中和隔日模型使用同一函式及版本號。 | market/services/trading_costs.py；intraday_entry_model.py、next_day_range_model.py、next_day_range.py。 |
| 限價觸及與成交 | 隔日模型原已分開記錄區間觸及與合理成交代理，開盤跳空跌破整個區間不推定成交。本輪保留此保守分支並共用成本估算。日 K 不能確認盤中先後路徑、委託佇列或成交量，故仍非實際成交證明。 | market/services/next_day_range_model.py：evaluate_session、walk_forward_range_backtest。 |
| 信心輸出 | 盤中樣本標示成本模型不完整；只要訓練或測試樣本沒有完整成本模型，信心維持「待驗證」，不以毛報酬或樣本數暗示已校準。 | walk_forward_backtest、_confidence。 |

### 現有量價規則（本輪未提高或重新調參）

目前是可解釋的規則評分，不是 Logistic Regression、Ridge 或 LightGBM。基本分 3：日內報酬至少 +1% 加 1 分、至多 −1% 減 1 分；短趨勢至少 +0.5% 且收盤在典型價加權 VWAP 代理之上加 1 分；短趨勢至多 −0.5% 且收盤在代理之下減 1 分，最後限制在 1～5 級。評估還要求至少 20 根本日有效分鐘 K、10 個可比較歷史 session 及足夠同時段量能；放量跌破近期低點並伴隨連續下跌時，評級上限為第 2 級。

隔日區間目前以 14 期 ATR 計算，範圍為最近收盤至收盤減去 0.5 ATR，再向下取合法價格級距。日 OHLC 回放分開統計觸及率與合理成交代理；只有可支持的情境才計入成交代理報酬。它仍不能證明真實委託成交。

### 成本估算公式及不足

estimated_return = exit × (1 − 0.001425 − 0.003) / (entry × (1 + 0.001425)) − 1。

此公式是一般股票比例成本情境，不是券商對帳結果；尚未納入券商折扣、單筆最低手續費、手續費／稅額整元規則、買賣價差、滑價、市場衝擊及個人日沖資格。臺灣證券交易所說明券商可自行訂定手續費率、折讓及最低費；財政部現行規則的一般股票賣出稅率為 3‰，符合帳戶與同日交易條件才可能適用當沖 1.5‰，本模型一律使用一般 3‰，不推定具有當沖資格。普通股價格級距沿用模型既有規則，仍須隨官方規則版本維護。程式與輸出已將限制標示為成本模型未完整，不得稱為完整「淨報酬」。本次法規查核日期為 2026-11-19：[TWSE 手續費說明](https://investoredu.twse.com.tw/pages/TWSE_InvestmentQA.aspx?ID=1)、[財政部證券交易稅條例](https://law-out.mof.gov.tw/LawContent.aspx?id=FL006079)、[TWSE 普通股升降單位規則](https://twse-regulation.twse.com.tw/TW/law/DOC01_print.aspx?FLCODE=FL007304&FLNO=62)。

## 回測基準與前後比較

既有 minute-entry-v1 紀錄為台積電 2330 共 49 筆（訓練 34、時間保留段 15），期間 2026-10-29 至 2026-11-18。該紀錄同時有 10:30 時間切點錯位及未扣成本問題，只能作為**舊版歷史比較紀錄**，不能作為有效樣本外績效或勝率證據；原紀錄保留在 docs/intraday_entry_rules.md。V3-P0 的 ZIP 靜態基線包含原始 minute-entry-v1 程式，已保存於工作區外層 work/p0-baseline-20261119，來源 ZIP SHA-256 為 00f36aa8bde7ebf1256addea8551db521ac6e32a75a45f4b5e01ff1a33df56c9。当前專案沒有獨立可執行的 v1 對照服務；v2 保留原評分門檻，但舊實作只作唯讀基線，不以有洩漏的流程繼續產生策略績效。這項可執行對照差異仍待處理。

本輪未連接資料庫或行情來源，沒有重跑 v1/v2 的真實歷史資料比較。也未宣稱回測後報酬提升、勝率提高或成本後績效成立。只有在每列資料具可信 available_at、交易成本完整且樣本按時間向前切分後，才可建立可比的前後測試。P0 不保留已知有未完成 K 洩漏的舊成交流程作為可執行策略；目前保留的是舊版本彙總紀錄及原本的評分門檻。

## 修改檔案

- 新增 market/services/trading_costs.py：共用比例成本版本與計算。
- 修改 market/services/intraday_entry_model.py：完成時間、有效成交量、日期驗證、訊號／成交分離、估算成本與信心限制。
- 修改 market/services/minute_candles.py：完成 K 寫入條件及 data_as_of 對齊。
- 修改 market/services/next_day_range_model.py、market/services/next_day_range.py：沿用共用成本並揭露成本假設。
- 修改 tests/test_intraday_entry_model.py：增加未完成分鐘 K、零量成交、日期混合、成本等回歸案例。
- 更新 docs/intraday_entry_rules.md、docs/next_session_buy_range.md、docs/architecture.md：版本、時間切點及限制。

未修改模型資料表或 migration；未執行 migrate、實際 MySQL 查詢、行情／新聞資料下載或排程安裝。工作區沒有 .git 目錄，且系統未提供 git 命令，因此沒有 Git 分支或 dirty 狀態；未初始化 Git。原始碼 ZIP 只作靜態程式基線，不視為目前機器或資料庫備份。設定檔中 Fugle key 僅確認存在，未讀取或輸出其值。8125 的 /healthz 與 /readyz 本輪唯讀回應均為 HTTP 200；沒有重啟網站，因此這不能證明 P0 修改已部署或網站模型 API 已實測。MySQL server 版本及正式資料表筆數未查。

## 實際檢查結果

環境：Python 3.12.14、Django 5.2.18、pytest 9.1.1；使用工作區相鄰的 p5-venv。測試設定 tests.p5_initial_sync_settings 使用記憶體 SQLite，並關閉市場自動刷新；MySQL 整合測試明確設為 opt-in 且本輪未啟用。

~~~powershell
$env:DJANGO_SETTINGS_MODULE = 'tests.p5_initial_sync_settings'
$env:DJANGO_DEBUG = '1'
$env:RUN_MYSQL_INTEGRATION = 'NO'
$base = Join-Path (Get-Location) ('work\pytest-p0-' + [guid]::NewGuid().ToString('N'))
..\p5-venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $base --tb=short
~~~

**完整非 MySQL pytest：192 passed、51 skipped、10 warnings，6.60 秒。** 51 項是需要 RUN_MYSQL_INTEGRATION=YES 才會連接一次性資料庫的整合測試，本輪明確略過，未建立或觸碰正式資料庫。10 個警告是既有 Django CheckConstraint.check 棄用提示。

P0 聚焦命令：

~~~powershell
$env:DJANGO_SETTINGS_MODULE = 'tests.p5_initial_sync_settings'
..\p5-venv\Scripts\python.exe -m pytest tests/test_intraday_entry_model.py tests/test_next_day_range_model.py tests/test_entry_composite_model.py tests/test_intraday_provider.py -q --tb=short -p no:cacheprovider
~~~

結果 **46 passed、10 warnings**。另執行 manage.py check --database default，結果 System check identified no issues (0 silenced)；manage.py makemigrations --check --dry-run 結果 No changes detected。兩者在隔離 SQLite 測試設定下執行，沒有建立 migration。

## 尚未解決／需後續處理

1. MinuteCandle 沒有逐列 available_at／來源版本；歷史 K 到站時間不可還原，舊回測尚不能形成 point-in-time 驗證。
2. 成本模型缺券商實際折扣、最低費用、費用取整與滑價等，回報只屬比例估算。
3. OHLC 限價成交代理不含委託簿、排隊與實際成交回報；觸及不代表成交。
4. 純回測輸入 MinuteBar 沒有 Instrument 識別，需在資料集層防止跨股票誤混；目前依 ORM 查詢端逐檔隔離。
5. 未讀取正式 MySQL 歷史資料，也未在 8125 驗收；未確認現場分鐘資料覆蓋率、回測樣本變化或外部資料權限。
6. 現有模型是手工規則，沒有足夠樣本外證據支持勝率、校準信心或「預測價值」主張。

