# TWStock CORE 四檔正式服務

由 [TWStock](TWStock/README.md) 啟動 8126。支援上市的台積電、聯電、力積電及上櫃的世界先進。使用者介面為 Flask，帳本採獨立 MySQL，行情與預測需要實際採集。未通過績效門檻的試算不會作為交易指示。

## 既有 Django 服務與歷史文件

### 台股觀測室 v1.1

本專案沿用既有 Django、MySQL、行情快取及 Fugle 即時行情管線，提供上市普通股搜尋、即時／盤後報價、日線 OHLCV 與來源資訊。全球新聞由獨立背景程序同步四個官方免費 RSS，並以明確規則顯示有限的個股關聯。網站不會下單；目前也沒有交易成本計算頁或計算 API。分鐘線、法人資料及策略評級未接通時，介面會明確顯示資料不足，不會填入虛構內容。

## 市場觀測與模型研究

- **市場首頁 `/`** 提供選股、報價、日線概況、量價圖、新聞與基本面。日線概況直接使用同一份歷史行情。價差會標示比較的收盤日期。進場規則與區間在「量價與進場」開啟時讀取。
- **模型研究 `/research/`** 提供現行模型、歷史評估、事前觀測及盤後紀錄。從首頁進入和返回時沿用股票與市場。舊 `/#research` 會導向研究入口。首頁與研究頁分別載入各自的程式，`/api/v1/` 和 `/api/v3/` 也分開計算介面請求頻率。

## 目前版本與驗證邊界

**CORE／V3 研究功能**：首頁可顯示已保存的開盤、盤中與 3／5 日研究預測；更細的模型、結算及回放證據見 `/research/`。若沒有合格資料或對應版本，顯示未取得，不會在開頁時補發或訓練。歷史重放、手動即時試算、正式排程以及真實成交是不同證據。詳見[主線整合驗收邊界](docs/v3/V3_MAIN_CONSOLIDATION_20261213.md)。


- **v1.1 本輪狀態**：已依交接包重整介面與文件。實際測試命令和結果記錄於 `TASKS.md`、`REVIEW.md` 及 `docs/acceptance_cases.md`；尚未執行的驗收保持未驗。
- **全球新聞接入**：Fed、ECB、BOJ 與 NVIDIA 官方 RSS 的匿名讀取、MySQL 持久化、個股規則及來源使用限制見 [`docs/global_news_sources_and_rules.md`](docs/global_news_sources_and_rules.md)。8125 實機及瀏覽器分頁關閉期間的第二輪排程已通過，實際時間與結果記錄於 `REVIEW.md`。
- **既有 P6 行情驗收**：歷史 P6 記錄包含本機開盤 quote/history、更新失敗後恢復、來源提示版面及資源快取驗收，見 `docs/p6_opening_acceptance_2026-10-14.json` 與 `REVIEW.md`。它們不是本輪 v1.1 整體功能驗收。
- **P1 計算核心已驗證（歷史階段）**：規則和獨立測試結果保留於 `REVIEW.md`；v1.1 已移除其產品頁面、JSON API 和計算模組。
- **P5 本機驗收已通過**：使用 Django 5.2.18 與隔離 MySQL 8.4.11 完成 127 項整合測試、官方盤後資料同步、備份還原、重新啟動後 API 檢查；正常網站 GUI 亦由獨立檢驗通過，詳見 `REVIEW.md`。
- **P6 即時節奏限制**：五檔90.022秒及六檔120.013秒各記錄30個provider quote claim；聚合最小間隔2.001／2.002秒。選中股實際約6–18.33秒，2409一次受共享退避延長至37.57秒；非選中熱門股多約18–21.5秒。這是本次實測，不承諾固定頻率或不中斷服務。偶發 upstream connection failure 後成功恢復；時鐘差及最後成交不活躍不代表網路延遲。
- **OUI01 版面修正**：來源提示保留足夠高度後，390／621／768／1440px 的 follow／expired／failure／recovered／manual 狀態均通過；欄位最大幾何差低於 0.053px、文字不裁切、沒有水平溢位，焦點與來源快照保持。詳細證據見 `docs/p6_oui01_geometry_2026-10-14.json`。
- **資源快取版本識別**：CSS／JS `<link>`、`<script>` URL 加對應來源 SHA256 前16碼 query；production hashed manifest URL 照常使用。頁面測試 8 passed；檢驗端重啟 8125 後於 1280×720 IAB 確認兩個版本 URL 與 computed min-block-size 162.688px。詳見 `docs/p6_static_asset_cache_acceptance_2026-10-14.json`。
- **整體雲端功能尚未完整驗證**：P6 私人本機開盤驗收與 credential-free ZIP/MANIFEST 核對通過；production MySQL 設定現強制 `VERIFY_IDENTITY`，且手動 GitHub Actions 已加入 disposable TLS identity probe，但本次整合不把既有或未重跑的 workflow 當部署驗收。仍需實測 Docker/Linux client、Render/Aiven 資源、HTTPS/MySQL 操作與部署後驗收；公開 Fugle 授權仍為 false。不得把本機驗收寫成雲端驗收。
- P4 的歷史資料庫整合結果來自 Django 4.2.30 + XAMPP MariaDB 10.4.32，不能當作 P5 Django 5.2 的相容證據。Django 5.2 要求 MariaDB 10.5 以上；若使用 MySQL，官方支援最低版本為 8.0.11。現有 MariaDB 10.4 不符合 P5 版本要求。
- P5 交付不含公開網站網址，沒有建立 Render/Aiven 帳號或雲端資源。

## 這台電腦的簡單啟動

雙擊「啟動台股網站.cmd」即可開啟 8125。此入口使用 Fugle 真實行情及 MySQL 唯讀模式。日線、基本面與新聞顯示最近保存版本和資料日期，同步程序依本機唯讀政策暫停。現有研究由獨立作業管理。啟停及持久 runtime 見 [本機操作文件](docs/p6_local_runbook_and_data.md)。

來源ZIP不包含本機.env、SQL、runtime或venv；這台電腦的既有工作專案与固定runtime保留設定。另一份解壓來源需依README配置環境，不能把乾淨來源ZIP當作含私人資料的完整機器備份。

## 主要檔案

- `market/`：Django 行情 JSON API、行情 Provider、模板與原生 JavaScript/CSS。
- `market/migrations/`：應用資料表 migration。
- `ops/p6-local.ps1`：PowerShell 本機服務啟動、狀態、重啟、停止及資料庫設定檢查；不自動執行 migration。
- `Dockerfile`、`compose.yaml`、`.dockerignore`、`ops/entrypoint.sh`：容器建置、本機隔離 MySQL 8.4 與單一 instance 啟動。
- `.env.compose.example`：僅含本機佔位值的 Compose 環境範本；實際 `.env.compose` 不得提交。
- `.github/workflows/disposable-mysql84.yml`：手動觸發的 disposable TLS 正反向驗證、MySQL 8.4、Docker build/run 與完整 pytest 檢查；尚未執行。
- `.env.production.example`：部署環境變數名稱範例，不含真實帳密。
- `docs/deployment.md`：Render Free + Aiven MySQL Free 操作、TLS CA、備份還原、回退與 R01–R10 狀態。
- `docs/p5_acceptance_cases.md`：UX01–UX06 與部署驗收紀錄。
- `docs/v1_1_scope_and_sources.md`：v1.1 現有資料來源、缺少資料與限制。
- `docs/global_news_sources_and_rules.md`：官方 RSS 來源、使用限制、排程、個股關聯規則及驗收契約。
- `docs/api_contract.md`、`docs/architecture.md`、`docs/acceptance_cases.md`：現行 API、架構與驗收狀態。
- `TASKS.md`、`REVIEW.md`：階段追蹤及實際檢查結果。

## 本機測試環境

建議使用 Python 3.12。PowerShell 可用以下方式建立隔離環境，不必執行 `Activate.ps1`：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
```

如果 `py -3.12` 顯示找不到 Python 3.12，請先安裝 Python 3.12，再重做 venv。舊 `.venv` 若是以已移除的 Python 建立，請先刪除該 `.venv` 後重建。

本機 Django 設定會讀專案根目錄 `.env`。用 `.env.example` 建立本機檔案並填入實際 MySQL 帳密；不要把 `.env` 提交或分享。**目前 P5 Django 5.2 不支援 XAMPP MariaDB 10.4.32**，所以 `migrate`／資料庫測試須改用 MySQL 8.0.11+、MySQL 8.4 或 MariaDB 10.5+；不要拿 P4 的資料庫測試結果推論 P5 可用。

安裝後先檢查設定與 migration：

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

依賴及執行結果以 `REVIEW.md` 為準。需要真 MySQL 整合測試時，應使用專用 `test_` 前綴可丟棄 database，並依 `tests/test_database_safety.py` 的保護條件設定；不得指向正式資料庫。

## 本機啟停與診斷

在專案根目錄，以 PowerShell 執行下列命令；不需要啟用虛擬環境。預設使用專案 `.venv` 的 Python，且只綁定 `127.0.0.1:8125`：

```powershell
.\ops\p6-local.ps1 check
.\ops\p6-local.ps1 start
.\ops\p6-local.ps1 status
.\ops\p6-local.ps1 restart
.\ops\p6-local.ps1 stop
```

`check` 會跑 Django database system check 與 migration drift check；不會套用 migration。啟動先確認 `/healthz` 與 `/readyz`，狀態及 log 放在被忽略的 `work/`。若預設 port 已被其他服務使用，腳本會停止並保留原程序；可指定其他 loopback port，例如 `-Port 8127`。`stop` 只會停止本腳本留下且 PID／程序開始時間相符的 Django Python 程序。需要在私人本機啟用 `.env` 裡的 Fugle key 可執行 `.\ops\p6-local.ps1 start -Port 8128 -IntradayMode fugle`；模式只傳給該子程序，key 仍由後端讀取，不會顯示在終端或送到瀏覽器。`.env` 必須指向 Django 5.2 支援的 MySQL 8.0.11+、MySQL 8.4 或 MariaDB 10.5+；XAMPP MariaDB 10.4.32 不適用於這份 P6 設定，腳本不會修改或連線 XAMPP。

## 新資料庫首次行情初始化

空資料庫不會靠搜尋或 /readyz 自動建立股票主檔。首次使用必須由可連到同一相容 MySQL 的管理者工作站，先執行 migration 和手動 sync_market_data，再啟動／開放網站；Render Free 沒有 SSH，請用 Aiven CA/TLS 從管理者工作站連線。完整可執行 PowerShell 流程、失敗重試及搜尋／報價核對見 docs/deployment.md 的 One-time first official-data import。同步不放進 Gunicorn worker 啟動流程。

## 本機 Compose 與手動 MySQL CI

`compose.yaml` 以專案自己的 Dockerfile 啟動 Django app 與 MySQL 8.4.11，資料庫使用 Compose 管理的具名 volume，不掛載 XAMPP 或本機資料目錄，也不會自動載入 DemoProvider。服務只綁在 loopback：網站 `127.0.0.1:8124`、MySQL `127.0.0.1:33307`；不會占用既有網站 8123、隔離 MySQL 33306 或 XAMPP 3306。Compose 使用 `DJANGO_DEBUG=1` 且 DB 不啟用 TLS，僅供本機開發驗證，不能代表 production、Aiven TLS 或公開服務通過。

PowerShell 在專案根目錄執行：

```powershell
Copy-Item .env.compose.example .env.compose
notepad .env.compose
docker compose --env-file .env.compose config --quiet
docker compose --env-file .env.compose up --build --detach
docker compose --env-file .env.compose ps
docker compose --env-file .env.compose exec app python manage.py sync_market_data
```

先把 `.env.compose` 內的 root/app 密碼及 Django 開發金鑰替換成自己的本機值。啟動 entrypoint 會執行 migration；要匯入官方盤後資料時再明確執行上面的 `sync_market_data`。瀏覽 `http://127.0.0.1:8124/`。`docker compose ... down` 會保留具名資料 volume；不要加 `-v` 或 `--volumes`，除非已確認資料可丟棄。MySQL 初始化變數只會在空 volume 首次初始化時建立帳號和資料庫，不會替既有 volume 輪替密碼。

`.github/workflows/disposable-mysql84.yml` 僅由 GitHub Actions 的 **Run workflow** 手動觸發。流程先檢查 disposable MySQL TLS，再檢查 MySQL 8.4.11 app 的 readiness、health、搜尋與現行唯讀行情 API，最後以獨立 `test_` 資料庫執行完整 pytest。流程不連 Aiven、不讀 `.env`、不同步行情、不 publish image、不 deploy。這是獨立手動驗收，不能用一般 PR 檢查代替。

## Docker 及 Render 啟動

Dockerfile 會在映像建置時執行 `collectstatic`。容器啟動時先執行 `python manage.py migrate --noinput`，成功後才執行 Gunicorn，並綁定 `0.0.0.0:$PORT`。啟動不會載入 DemoProvider 範例資料或刪除資料表。

完整設定、Render Dashboard 欄位、Aiven 連線/TLS CA、Free 額度、備份及回退步驟請看 [`docs/deployment.md`](docs/deployment.md)。production 只接受 `MYSQL_SSL_MODE=VERIFY_IDENTITY`；本機沒有 Docker CLI，所以 Linux client hostname 驗證 probe 和 image build 仍須在可用 GitHub Actions runner 實際執行。

## 行情、分析與產品限制

- 明確啟用 Fugle 模式時，即時最後成交價由後端 `FugleRestProvider` 取得，歷史日線使用 `FugleHistoricalProvider`；盤後與最近可用日成交量排行來自既有 OpenDataProvider 快取。首頁標示實際來源、資料模式、來源日期與擷取時間。個人 API 權限不代表可公開展示或再散布。
- 搜尋及行情 API 依賴既有資料庫與快取。瀏覽器只使用同網域 GET JSON API，不含行情服務金鑰。
- v1.1 沒有交易成本計算 UI、計算 API 或 `market.services.calculator`。歷史 P1 計算文件僅作階段紀錄。
- 目前行情資料只有最後成交價與日線 OHLCV；全球新聞使用四個官方 RSS，但個股影響規則僅涵蓋少數明確線索，不能視為全市場完整新聞分析。部分 2330 分鐘、基本面及其他輸入屬獨立研究，不是全市場即時可用或通過正式模型驗收；頁面對缺項顯示資料不足，不以範例資料替代。
- 真行情錯誤時沿用既有 last-good cache 與 Retry-After 狀態，不靜默退回 DemoProvider。成交量排行是最近有資料的來源日，不稱作盤中熱門股。
- Render Free 與 Aiven Free 有睡眠、資源、流量／連線與可用性限制，不等同正式生產 SLA；最新限制和來源連結見部署文件。
- 功能驗收按 T01–T15、R01–R10 分項記錄。「計算核心已驗證」不等於「整體功能已驗證」。

## 專案入口

manage.py 是 Django 管理與本機啟動入口，檔案標記 `# 主程式`。部署環境由容器 entrypoint 啟動 Gunicorn。既有 P5／P6 本機驗收結果保留於審查文件；v1.1 本輪只記錄實際重跑的檢查。Linux TLS／Docker／雲端部署與上線操作仍未驗。個人 Fugle 權限不代表公開行情授權；行情 API 回歸或本機局部驗收不等於整體網站已完整驗證。

