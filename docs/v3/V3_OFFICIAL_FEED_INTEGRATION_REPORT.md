# V3 官方除權息與報酬指數研究接入

2026-11-20，Asia/Taipei。狀態：官方資料接入工程已驗證；P5 真實長期訓練仍 **BLOCKED_DATA**。本輪沒有寫入正式 MySQL、執行 migration、註冊 Windows 排程或部署 8125；原行情、新聞、首頁與成本試算移除狀態保留。

## 查核來源與允許範圍

依四個特定資料集的政府開放資料 metadata、官方 OpenAPI schema 及[政府資料開放授權條款第1版](https://data.gov.tw/license)採用本機研究保存及派生處理，保留來源與顯名。此判斷限下列特定開放資料，不擴張為整個網站或其他付費行情的使用權。

| source key | 資料集／官方介面 | 本次取得 |
|---|---|---|
| twse_exright_forecast | [上市股票除權除息預告表](https://data.gov.tw/dataset/89748)；`https://openapi.twse.com.tw/v1/exchangeReport/TWT48U_ALL` | 33 筆，日期 2026-11-18～12-30 |
| tpex_exright_forecast | [上櫃股票除權除息預告表](https://data.gov.tw/dataset/11634)；`https://www.tpex.org.tw/openapi/v1/tpex_exright_prepost` | 66 筆，2026-11-11～2027-01-05 |
| tpex_exright_reference | [上櫃股票除權除息計算結果表](https://data.gov.tw/dataset/11633)；`https://www.tpex.org.tw/openapi/v1/tpex_exright_daily` | 6 筆，日期 2026-11-20 |
| twse_total_return | [發行量加權股價報酬指數](https://data.gov.tw/dataset/11871)；`https://openapi.twse.com.tw/v1/indicesReport/MFI94U` | 14 筆，2026-11-02～11-19 |

顯名：臺灣證券交易所／財團法人中華民國證券櫃檯買賣中心，2026，以上開放資料及本報告列明的來源版本。此開放資料依政府資料開放授權條款第1版進行公眾釋出；利用及派生資料應保留提供機關、名稱與[授權連結](https://data.gov.tw/license)，不表示提供機關認可模型或投資結論。

Swagger 實際匿名讀取成功：`https://openapi.twse.com.tw/v1/swagger.json`、`https://www.tpex.org.tw/openapi/swagger.json`。四個資料請求皆 HTTP 200，無帳號／Key、沒有大量歷史下載。TWSE 一般使用條款頁在網頁讀取工具逾時；TPEx 一般條款新舊連結回應 403。這些是本次工具結果，不等於所有網路環境失效，也不推論一般網站授權；本輪依各特定政府開放資料集的明示條款採用。

TPEx `tpex_reward_index` 雖在 schema 列出，尚未核實其特定資料的研究用途；**未下載該指數資料**，程式 allow-list 不包含此來源，readiness 顯示 `blocked_license_verification`。不能把 schema 可讀當成已完成該資料的用途查核。

## 程式與資料安全

- `market/providers/research_official.py`：四來源固定 allow-list；一個來源一次請求，12 秒 timeout、2 MB／10,000 列上限、正常 TLS、拒絕回應轉向其他網域。不讀使用者憑證。重用現有 `ProviderFailure`／Retry-After 解析；不修改原行情 provider 或其限流機制。
- `market/services/research_public_feeds.py`：獨立 SQLite 的 observation／feed membership／source state。重用研究 job lease／run log；來源狀態和成功資料／run 完成原子提交，失敗只更新重試與錯誤，不清空舊資料。提交再次檢查租約，過期 worker 不能寫入；即使回應取得時間較早，提交時租約過期仍拒絕。
- `market/management/commands/sync_research_official_feeds.py`：預設只列計畫，不 HTTP、不建檔；`--fetch-execute` 才實際取得並寫獨立研究庫。最多四來源各一次，個別來源失敗不阻止其餘來源，但整個命令回傳失敗 exit code，避免部分成功被當作全部成功。
- 來源成功後 12 小時才再次請求；失敗從 30 分鐘指數退避至一天，並尊重更長的 Retry-After。預留來源時間在送請求以前提交，因此重複啟動／兩個程序不會同時重抓。這是本機研究防護設定，未宣稱為供應商配額。
- 相同事件／版本重試沿用第一次可用時間；A→B→A 新增第三版本，不把第三次內容當第一版復活。JSON 僅保留必要欄位，沒有原始回應全文、聯絡人或其他不需欄位。保存原始回應 SHA、解析版本、來源／資料集／授權連結。
- `observations_as_of` 只讀截止時間以前的版本；最新預告清單的 membership 與歷史曾見觀測分開。預告從清單消失，不自行判定為已發生、取消或公司營運利空。
- `audit_long_horizon_data --public-feed-archive` 與 `official_input_readiness` 已接入唯讀診斷；沒有將這些資料直接送入正式建議或更新原新聞評分。

## 不偷補的金融語意

預告、除權息參考價表與實際生效的公司行為是三件事。三類股票／有價證券 feed 保持 `usable_for_total_return=false`、`share_factor=null`、未知公告時間為 null；未轉成 CorporateAction，也未產生完整性證明。來源包含 ETF 等證券，筆數不是普通股公司數；後續需要公司主檔、普通股資格、生效狀態及完整事件歷史的核實。

TPEx 計算表的 `CashDividend` 是「息值」，而 `CashDivdend`（官方拼字）才是「現金股利」。解析器使用後者作每股現金，測試以兩欄不同數字驗證，避免錯把參考價調整量當股利。無償配股率／每仟股數的單位尚未完成可靠正規化，保留 raw 文字，不擅算股數因子。

TWSE `TAIEXTotalReturnIndex` 只有收盤值。11/19 真實收盤 **88,864.72**，`open=null`。不能用前收或當日收盤填成開盤；既有長期標籤採次日開盤進場，因此 readiness 明列 `official_benchmark_has_no_open_levels`，目前不能當作時點一致的標籤基準。也沒有把 14 個今日取得的歷史收盤值倒填成 11 月初已由系統取得。

實例：本次上櫃預告中有 **6488，2026-12-29，每股現金 6.00000000 元**，可從上表的官方上櫃預告介面核對。記錄首次取得於 2026-11-20 14:46:44.715354 台北，狀態為 `scheduled_notice_not_proof_of_execution`；這不是已領到股息、已完成除息或推薦買入的證據。其他指定測試股未在本次最新預告清單出現，不推論沒有股利或無相關歷史事件。

## 實際同步、時間與證據

第一次在 **14:46:44～45 台北**執行，四來源共 4 請求／119 個新觀測（105 預告或參考資料＋14 指數），每來源有 run ID、HTTP 狀態與 SHA。重跑四來源皆 `not_due`、總請求 0；沒有為展示造新列或強制避過冷卻。

下一次允許請求約 **2026-11-21 02:46:44～45 台北**。這是允許重試時間，**不是已註冊排程或第二次無人背景同步的證據**；本輪沒有等十二小時，也沒有聲稱已完成下一次無人同步。Windows 正式排程仍待 P6 具體方案及核可。

真實研究庫：`work/v3-public-official-feeds.sqlite3`。來源全部現存資料的研究可用時間為本次實際取得時點，沒有 source published_at 時不猜公告分鐘。

證據：

- 首次：`work/v3-official-first-742ea07349cb42ffbde0bc4e49caa78b.json`。
- 重跑：`work/v3-official-repeat-01ee40f51be84265ae5c24ecbd5be335.json`。
- 實際公開欄位摘要及 6488 例子：`work/v3-official-summary-20261120-065112.json`；由 `work/v3_official_feed_summary.py` 唯讀輸出。
- 長期 readiness：`work/v3-official-long-readiness-59aeedacea194226a0c2566647cd8e9e.json`，仍為 blocked_data、真實長模型 0、結果 null。

## 測試與重現

本輪新增 **14 項測試**，最終全套 **452 passed、51 skipped、10 warnings，47.99 秒**。日誌：`work/pytest-official-atomic-final-7e858584f4ce4242b0b35bde1bb5835e.log`。Python 3.10.11／Django 5.2.18，未宣稱 Python 3.12 驗證。51 項一次性 MySQL opt-in 未執行；10 個為既有棄用警告。

測試含：民國／西元日期、未收完或未來收盤拒絕、float 拒絕、收盤不補開盤、預告與已執行分離、TPEx 現金欄位、格式變更／過大回應／跨網域拒絕、429 單次請求與 Retry-After、冷卻／故障保留好資料、A→B→A、空清單語意、as-of／checksum、過期租約、命令預設不抓、readiness 唯讀及 run／資料原子回滾。來源失效與未完成公司行為的分支是隔離資料測試，並非真實來源當日故障或實際成交證據。

Django check 無問題，隔離 SQLite 設定 `makemigrations --check --dry-run` 無變更。原服務／前端回歸由全套測試涵蓋，這一輪**沒有重新在 8125 執行瀏覽器驗收**。

```powershell
$env:DJANGO_SETTINGS_MODULE = 'tests.p5_initial_sync_settings'
.\work\v3-qa-env\Scripts\python.exe manage.py sync_research_official_feeds `
  --archive work/v3-public-official-feeds.sqlite3 `
  --sources twse_total_return twse_exright_forecast tpex_exright_forecast tpex_exright_reference
# 上行是乾跑；確認計畫後加 --fetch-execute 才進行有冷卻保護的取得。

.\work\v3-qa-env\Scripts\python.exe manage.py audit_long_horizon_data `
  --price-archive work/v3-cached-price-observations.sqlite3 `
  --fundamental-archive work/v3-fundamental-observations.sqlite3 `
  --action-archive work/v3-corporate-actions.sqlite3 --action-source official-actions-unconnected `
  --public-feed-archive work/v3-public-official-feeds.sqlite3
```

仍需完整公司行為／現金股利生效與修訂歷史、普通股範圍與缺日核實、對齊開盤的 TR 基準或另版明示的比較口徑、完整 PIT 財報及成熟獨立樣本。P4 歷史消融、P5 訓練與 P6 治理／影子／產品狀態仍未完成，不把來源下載成功當成模型預測有效。

## 可還原範圍

新增 provider／service／sync命令／測試不接原網站啟動或HTTP路由；停止使用新命令即可停止本輪資料取得，研究庫可原位保留，不需要刪除任何正式或研究資料。既有程式只改 `audit_long_horizon_data.py` 的可選診斷及缺項文字；改前副本已核對存在於桌面 `2026-11-20/TW_Stock_V3_長期研究核心_110627/source/market/management/commands/audit_long_horizon_data.py`。本輪沒有實際執行回退或刪檔。文件新增段落與原紀錄分開，先前PIT交付副本亦保留。
