# P5 部署與維運

> **歷史部署文件**：本文件保留 P5 的部署準備與當時驗收狀態。v1.1 已從目前產品移除交易成本計算頁/API；下方 R05/R06 與舊 workflow 範例是歷史階段紀錄，不代表現行網站提供計算功能。現行 API 範圍以 [`api_contract.md`](api_contract.md) 為準。

原始日期：2026-10-12；最近更新：2026-10-14（Asia/Taipei）

本文件提供 Render Free Docker Web Service 與 Aiven for MySQL Free 的操作步驟。這是部署準備，不代表已建立雲端資源、已部署公開網站或已完成 MySQL 8.4 整合驗收。

R08／R10 外部環境唯讀預檢與 2026-10-14 TLS 身分驗證準備見 [`p5_external_preflight_2026-10-12.md`](p5_external_preflight_2026-10-12.md)：目前沒有可用 Docker runtime、Aiven／Render CLI、雲端端點或 TLS CA。production 已要求 `VERIFY_IDENTITY`，並新增一次性 Linux runtime 正反向 TLS probe；workflow 尚未推送或執行，故沒有宣稱 Docker、TLS 或雲端部署通過。

## 本機 Compose 與手動 MySQL 8.4.11 CI（設定已備妥，尚未執行）

`compose.yaml` 使用專案 `Dockerfile` 建置 app，並啟動 `mysql:8.4.11`。MySQL 資料放在專案具名 volume；沒有掛載 XAMPP 或使用者資料目錄。MySQL root host 設為 `%` 以供同一隔離 Compose stack 的 host-side disposable pytest 建立／刪除 `test_` DB；資料庫的 host port 只綁 `127.0.0.1`，Django app 使用權限較小的 `stock_app`。app 的 entrypoint 只套用 migration 並啟動 Gunicorn，不呼叫 `load_demo`；`MARKET_DATA_AUTO_REFRESH=0`，首次官方行情匯入由管理者明確執行 `sync_market_data`。

Compose 的 host ports 僅綁定 `127.0.0.1`：app `8124:10000`，MySQL `33307:3306`。本次唯讀檢查時，既有 `8123`、`33306`、`3306` 分別已有 listener，而 `8124`、`33307` 沒有 listener，因此這組對外 port 不與已知服務衝突。Compose 沒有 host network，也沒有連線到現有 XAMPP；若日後 port 被其他程式占用，請先變更 `.env.compose` 的 `APP_HOST_PORT` 或 `MYSQL_HOST_PORT`，再重新檢查。

在專案根目錄以 PowerShell 操作：

```powershell
Copy-Item .env.compose.example .env.compose
notepad .env.compose
docker compose --env-file .env.compose config --quiet
docker compose --env-file .env.compose up --build --detach
docker compose --env-file .env.compose ps
docker compose --env-file .env.compose exec app python manage.py sync_market_data
```

將 `.env.compose` 中所有 `replace-with-...` 值改為本機值；該實際檔案已被 `.gitignore` 排除。開發 Compose 使用 `DJANGO_DEBUG=1` 和無 TLS 的本機 MySQL，因此只可驗證本機開發容器，不是 production、Aiven TLS 或 HTTPS 驗收。啟動時 MySQL healthcheck 先確認 DB 可用，app healthcheck 以 `/readyz` 確認 Django 已能查詢資料庫。關閉容器可用 `docker compose --env-file .env.compose down`；這會保留 volume。切勿加 `-v`／`--volumes`，除非已確認資料可以丟棄。MySQL 初始化環境變數只對空 volume 生效，修改檔案不會輪替已建立的資料庫密碼。

`.github/workflows/disposable-mysql84.yml` 僅有 `workflow_dispatch`，由使用者在 GitHub Actions 手動啟動。工作流程先以同一 `Dockerfile` 建置應用映像，使用暫時產生的測試 CA、SAN=`DNS:db` 伺服器憑證及內部隔離網路，確認該映像實際載入的 MySQL client library，並執行正確 CA＋hostname、錯誤 CA、錯誤 hostname、停用 TLS 四個案例；MySQL 設 `require_secure_transport=ON`，沒有公開 port。隨後一次性 GitHub-hosted Linux runner 以另一個 disposable Compose stack 啟動 app/MySQL 8.4.11，檢查 `/readyz`、`/healthz`、資料庫搜尋及成交量排行 API，再執行完整 pytest 和 `test_stock_site_disposable`。兩個 stack 只用 dummy credentials、不使用 Aiven、正式 credentials、行情同步、排程、image publish 或部署；TLS 探針停機時移除 ephemeral certificates。這份 workflow 尚未推送到專案 GitHub repository 或實際觸發，不能標示為 Linux TLS、CI 或 Docker 通過。

### MySQL TLS hostname identity 驗收準備

正式 `config.settings` 在 `DEBUG=False` 時只接受 `MYSQL_SSL_MODE=VERIFY_IDENTITY`，CA 檔必須存在且可讀；開發環境可不啟用 TLS，或明確指定 `VERIFY_CA`。隔離 probe 直接使用 production 設定連線，並從 Django session 檢查非空的 `Ssl_cipher`。負向案例使用同一 disposable MySQL server／service IP，分別提供錯誤 CA、指向同一 server 的錯誤 Compose hostname，及在伺服器 `require_secure_transport=ON` 時停用 TLS；錯誤 CA／hostname 必須收到 MySQL client TLS 驗證錯誤碼 2026，停用 TLS 必須收到伺服器拒絕未加密連線的錯誤碼 3159。一般連線、DNS、認證或資料庫錯誤不能算通過。每個負向案例之前與之後都重新建立正確 CA＋hostname 的加密連線。Workflow 使用 `--env-file /dev/null` 與 `PYTHON_DOTENV_DISABLED=1`，避免 Compose 或 Django 讀取工作副本 `.env`。測試設定保留 production 盤後 `MARKET_DATA_AUTO_REFRESH=1`，但 probe 不觸發行情 API；Fugle mode、key、公開即時及歷史授權均明確關閉，不連 XAMPP 或呼叫外部行情。

建置階段使用 Debian Bookworm 的 `default-libmysqlclient-dev`；此映像 runtime 使用 `libmariadb3`。測試探針會輸出 Python、`mysqlclient`、Connector/C 版本、extension 路徑及 `ldd` 實際連結庫，並要求 runtime 載入 `libmariadb.so.3`。mysqlclient 2.3.0 的 MariaDB Connector/C 分支對 `ssl_mode` 使用 Connector/C 驗證選項；是否在此精確 Linux build 上同時拒絕錯誤 CA 和 hostname，必須以 probe 的實際結果判定。測試使用的錯誤碼參考：[MySQL 8.4 client error 2026](https://dev.mysql.com/doc/mysql-errors/8.4/en/client-error-reference.html)、[MySQL 8.4 server error 3159](https://dev.mysql.com/doc/mysql-errors/8.4/en/server-error-reference.html)、[MariaDB Connector/C hostname and certificate verification](https://github.com/mariadb-corporation/mariadb-connector-c/blob/3.4/libmariadb/secure/openssl.c)。其他技術依據：[Debian Bookworm client development package](https://packages.debian.org/bookworm/default-libmysqlclient-dev)、[mysqlclient 2.3.0 Connector/C implementation](https://raw.githubusercontent.com/PyMySQL/mysqlclient/v2.3.0/src/MySQLdb/_mysql.c)、[MySQL 8.4 TLS connection options](https://dev.mysql.com/doc/refman/8.4/en/connection-options.html)。Workflow 未跑前只算設定／測試已準備，不算 TLS identity 通過。

## 版本與相容性

- Python：3.12 系列；本機實際版本 3.12.14。
- Django：5.2.18；5.2 是 LTS，支援 Python 3.12。依賴版本固定在 `requirements.txt`。
- Django 5.2 的官方資料庫文件列出 MySQL 8.0.11 以上、MariaDB 10.5 以上。2026-10-12 已用官方 MySQL 8.4.11 隔離本機實例完成 migration、整合測試、行情同步、備份／還原及重啟後 API 檢查；這不代表 Aiven TLS 或雲端部署已驗證。
- 現有 XAMPP MariaDB 10.4.32 低於 Django 5.2 的 MariaDB 最低版本。升級後的 P5 環境不應對該資料庫執行 migration 或寫入；既有 P4 記錄中的 MariaDB 測試是 Django 4.2.30 環境的歷史結果。

官方依據：[Django 5.2 LTS 與 Python 支援](https://docs.djangoproject.com/en/5.2/releases/5.2/)、[Django 資料庫版本與驅動](https://docs.djangoproject.com/en/5.2/ref/databases/)、[Django 5.2.18 發佈資料](https://pypi.org/project/Django/5.2.18/)。

## Docker 行為

- `Dockerfile` 使用 Python 3.12 slim 映像，建置階段編譯固定版 `mysqlclient`；執行階段以非 root `stocksite` 使用者執行。
- `.dockerignore` 排除 `.env`、`.env.*`、虛擬環境、工作目錄、測試及快取。Dockerfile 只複製執行所需的 `manage.py`、`config/`、`market/` 和 requirements，不使用 `COPY . .`，不把資料庫密碼或 CA 檔案放入映像。
- `collectstatic` 在映像建置時執行，靜態檔由 WhiteNoise 壓縮並以 manifest 雜湊名稱提供。
- `ops/entrypoint.sh` 在單一 Web instance 啟動時執行 `migrate --noinput`，成功後以 `exec` 啟動 Gunicorn。它不呼叫 `load_demo`、不刪表、不匯入示範資料。Render Free 不支援擴成多個 instance；不要在其他平台把這個啟動遷移模式直接複製到多 instance 部署。
- Gunicorn 綁定 `0.0.0.0:$PORT`，預設 `PORT=10000`、一個 worker。`PORT` 由 Render 提供；本機 Docker 可自行指定。
- `MIGRATE_ON_START=0` 可明確略過遷移；未設定時為 `1`。正式服務應保留 `1`，且資料庫帳號只給應用所需權限。

Render 會在邊緣終止 TLS，再將 HTTPS 請求透過內部代理送到服務；Django 只在 `DEBUG=False` 時信任 `X-Forwarded-Proto: https`。網站設定 `SECURE_SSL_REDIRECT`、安全 cookie、HSTS 一年、`X_FRAME_OPTIONS=DENY`，不設定 HSTS preload。`ALLOWED_HOSTS` 只接受明列主機，`CSRF_TRUSTED_ORIGINS` 必須明列 `https://` 來源。

## Aiven Free 建立與 TLS CA

1. 在 Aiven Console 的專案中建立 **MySQL** 服務並選 **Free**。Free 無法指定雲端供應者或區域。從 Overview 的 Connection information 記下 host、port、database、username、password。
2. 在服務 Overview 下載 **CA Certificate**。這個專案 CA 不要貼進程式碼或 Docker 映像。
3. 在 Render Web Service 的 **Environment** 加入 `DJANGO_SECRET_KEY`、資料庫帳密與主機等環境變數；把 CA 以 **Secret File** 上傳，檔名設為 `aiven-ca.pem`。
4. 設定 `MYSQL_SSL_CA=/etc/secrets/aiven-ca.pem` 及 `MYSQL_SSL_MODE=VERIFY_IDENTITY`。Dockerfile 將應用使用者加入 group 1000，讓容器可讀取 Render Secret File。
5. production 強制 TLS CA 與伺服器 hostname identity 驗證；`MYSQL_HOST` 必須填入 Aiven Console 顯示的精確 hostname，不能填 IP 或自行改寫的 alias。Debian `libmariadb3` 上的實際 hostname 驗證必須先由本文件的 Linux TLS probe 通過，之後仍需以實際 Aiven endpoint／CA 執行部署連線驗收。
6. Aiven 會輪替專案 CA。收到通知後，先下載新 CA bundle 並更新 Render Secret File，再等 Aiven 完成第二次維護切換。

TLS 依據：[Aiven TLS/SSL 憑證與 CA 輪替](https://aiven.io/docs/platform/concepts/tls-ssl-certificates)、[Aiven MySQL 連線入門](https://aiven.io/docs/products/mysql/get-started)、[Render Docker Secret Files](https://render.com/docs/docker-secrets)。

## Render Free Web Service 控制台設定

1. 將專案推到你自己的 Git provider 私有 repository。確認 `.env`、資料庫憑證與 CA 不在 repository。此交付沒有建立 GitHub repository 或上傳程式。
2. Render Dashboard → **New → Web Service** → 選 repository。
3. Runtime 選 **Docker**；Dockerfile path `/Dockerfile`；Docker context directory `/`；Health Check Path 設 `/readyz`；Instance Type 選 **Free**。保留單一 instance。Dockerfile 已含啟動指令，不需額外 build/start command。
4. 設定 `.env.production.example` 中的變數。把 `DJANGO_ALLOWED_HOSTS` 填成 Render 指派的精確 `your-service.onrender.com` 主機，把 `DJANGO_CSRF_TRUSTED_ORIGINS` 填成對應的 `https://your-service.onrender.com`。
5. `DJANGO_SECRET_KEY` 使用至少 50 字元的獨立隨機值；不要使用範例文字。`DJANGO_DEBUG=0`、`MIGRATE_ON_START=1`、`GUNICORN_WORKERS=1`。平台提供的 `PORT` 不需寫入 Secret。
6. 將 Aiven CA 檔用 Render Secret Files 上傳，檔名 `aiven-ca.pem`；環境變數指定 `MYSQL_SSL_CA=/etc/secrets/aiven-ca.pem`。
7. 啟動時查看 Logs。應看到 migration 成功後 Gunicorn 啟動；不要執行 `load_demo`。首次進入後確認 `/healthz`、`/readyz`，再搜尋股票與手動試算。`/healthz` 不查 DB；`/readyz` 會執行資料庫檢查。

Render 官方說明：[免費方案](https://render.com/docs/free)、[Web Service 與 PORT 綁定](https://render.com/docs/web-services)、[HTTP Health Checks](https://render.com/docs/health-checks)、[Docker Secret Files](https://render.com/docs/docker-secrets)。

## 環境變數

複製 `.env.production.example` 的名稱到 Render Environment，依 Aiven 服務資訊填值；該範例不是可直接使用的 `.env`，不能提交真實值。

| 類別 | 變數 | 要求 |
|---|---|---|
| Django | `DJANGO_DEBUG` | `0` |
| Django | `DJANGO_SECRET_KEY` | 私密且隨機，至少 50 字元 |
| Django | `DJANGO_ALLOWED_HOSTS` | Render 指派的精確 host，不含 scheme |
| Django | `DJANGO_CSRF_TRUSTED_ORIGINS` | 精確 HTTPS origin，含 `https://` |
| MySQL | `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_HOST`, `MYSQL_PORT` | 依 Aiven Console；不要用本機 XAMPP 帳密 |
| TLS | `MYSQL_SSL_CA` | `/etc/secrets/aiven-ca.pem` |
| TLS | `MYSQL_SSL_MODE` | `VERIFY_IDENTITY` |
| Server | `PORT` | Render 自動設定；本機預設 10000 |
| 啟動 | `MIGRATE_ON_START` | 單一 instance 設 `1` |
| Server | `GUNICORN_WORKERS` | Free 預設 1；程式上限 4 |
| 行情 | `MARKET_DATA_AUTO_REFRESH` | `1`；使用 P4 既有盤後 Provider，不回退 DemoProvider |

## 備份與還原

Aiven Free 雖有平台備份，仍應在改 schema 前匯出一份獨立備份，並存到有權限控管、加密且不在 Render ephemeral filesystem 的位置。以下指令由管理者工作站執行；MySQL CLI 會提示輸入密碼，不要將密碼放在命令列或 shell history。

**匯出：**先在管理者 shell 設定 Aiven 連線環境變數，再執行：

```sh
mysqldump --host="$MYSQL_HOST" --port="$MYSQL_PORT" --user="$MYSQL_USER" --password \
  --ssl-mode=VERIFY_IDENTITY --ssl-ca="$MYSQL_SSL_CA" \
  --default-character-set=utf8mb4 --single-transaction --routines --triggers \
  "$MYSQL_DATABASE" > "stock-site-$(date +%Y%m%d-%H%M%S).sql"
```

**還原演練：**在 Aiven Console 建立新的空白暫存 database，使用具備該 database 權限的暫存帳號，確認備份內容及日期，再還原到暫存 database。不要把備份直接匯回正式 database，也不要先刪正式 tables。

```sh
mysql --host="$MYSQL_HOST" --port="$MYSQL_PORT" --user="$MYSQL_USER" --password \
  --ssl-mode=VERIFY_IDENTITY --ssl-ca="$MYSQL_SSL_CA" \
  --default-character-set=utf8mb4 --database="$MYSQL_RESTORE_DATABASE" \
  < stock-site-backup.sql
```

還原後先比對 `SHOW TABLES`、`django_migrations`、各表筆數、最早／最新行情日和應用唯讀查詢。確認完成前，不要切換 Render 的 `MYSQL_DATABASE`。2026-10-12 已在隔離 MySQL 8.4.11 本機演練：備份 `stock_p5_local` 並還原至新建的 `stock_p5_restore_20261012`，四張業務表的列數與逐列 SHA-256、migration、日期範圍及唯讀 API payload 相符。這是本機演練，不是 Aiven 備份證據；SQL 檔與連線設定不隨交付包提供。

## 冷啟動、配額與維護

截至 2026-10-12 查閱官方文件：

| 服務 | Free 限制與影響 |
|---|---|
| Render Web Service | 閒置 15 分鐘會 spin down；下次請求冷啟動約 1 分鐘。每 workspace 每月 750 instance hours；超額會暫停免費服務。檔案系統 ephemeral、不能用 persistent disk、不能 SSH、不能超過 1 instance。免費服務不建議正式商用。 |
| Aiven MySQL | 單節點、1 CPU、1 GB RAM、1 GB 儲存、`max_connections=76`、無 HA／SLA，無法選 region；長時間不活動可能被關閉。適合學習與小型 prototype，不適合高流量正式負載。 |

將 Render Free 健康檢查設 `/readyz`；首次因閒置喚醒時留意約一分鐘延遲。Aiven 和 Render Free 不保證同一區域，外部 DB 流量會經公開網路並使用 TLS。資料庫才保存應用資料；不要把備份或 SQLite 檔留在 Render 容器本機。

配額依據：[Render Free](https://render.com/docs/free)、[Aiven MySQL Free tier](https://aiven.io/docs/products/mysql/concepts/mysql-free-tier)、[Aiven MySQL pricing](https://aiven.io/pricing/mysql)。Free 限制可能改動；建立資源前重查來源頁。

## 部署、migration 與回退

- 正式服務只能部署一個 Render Free instance；entrypoint 在每次啟動執行受控 `migrate`，成功後才啟動 Gunicorn。
- 每次部署保留既有 DB 與資料；migration 僅增量套用。`load_demo` 是手動 fixture 命令，部署與啟動都不會呼叫。
- 變更欄位採 expand/contract：先新增可相容欄位／索引，再部署兼容新舊 schema 的程式；確認完成後才另行移除舊欄位。不要把刪表或不可逆資料轉換放入一般發佈。
- Render Free 只能 rollback 到最近兩次 deploy。回退程式碼不會自動回退 schema；因此前向 migration 必須可被舊版程式容忍。若必須回復被破壞的資料，先在新 database 還原備份、比對，再更新連線設定；不要對正式 DB 執行 `flush`、drop 或手動倒退 migration。

## One-time first official-data import

全新資料庫必須先由管理者手動執行官方主檔／盤後行情同步。搜尋 API 只查資料庫，空資料庫的 quote 會回 INSTRUMENT_NOT_FOUND；服務的 /readyz=200 只表示資料庫可連線，不表示已有股票資料。不要把同步加進 Gunicorn worker 的啟動流程。

Render Free 沒有 SSH，因此使用可連到同一 Aiven MySQL 的管理者工作站，在第一次開放服務前完成同步。若 Aiven 設有 IP allowlist，先允許該工作站的出口 IP。這個流程不使用 XAMPP MariaDB 10.4.32；P5 使用 Django 5.2，資料庫需是 MySQL 8.0.11+ 或 MariaDB 10.5+。建議使用已下載 CA 的 Aiven MySQL 8.4、精確的 MySQL host，並設定 `MYSQL_SSL_MODE=VERIFY_IDENTITY`。管理者工作站的實際 mysqlclient／TLS runtime 也須能完成 hostname 驗證。

### 管理者工作站 PowerShell

在專案根目錄使用 Python 3.12 的 venv。先在工作站安全設定以下環境變數；將資料庫名稱、使用者、主機與連接埠換成 Aiven 控制台提供的值，CA 路徑指向下載的 CA 檔：

~~~powershell
$env:PYTHON_DOTENV_DISABLED = '1'
$env:DJANGO_DEBUG = '1'
$env:DJANGO_ALLOWED_HOSTS = '127.0.0.1,localhost'
$env:MARKET_DATA_AUTO_REFRESH = '0'
$env:MYSQL_DATABASE = 'AIVEN_DATABASE'
$env:MYSQL_USER = 'AIVEN_USER'
$env:MYSQL_HOST = 'AIVEN_HOST'
$env:MYSQL_PORT = 'AIVEN_PORT'
$env:MYSQL_CONNECT_TIMEOUT = '5'
$env:MYSQL_SSL_CA = (Resolve-Path 'C:\secure\aiven-ca.pem').Path
$env:MYSQL_SSL_MODE = 'VERIFY_IDENTITY'

$securePassword = Read-Host 'Aiven MySQL password' -AsSecureString
$passwordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
try {
    $env:MYSQL_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordPointer)
}
finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPointer)
}

$python = '.\.venv\Scripts\python.exe'
& $python manage.py check
if ($LASTEXITCODE -ne 0) { throw 'Django configuration check failed.' }

& $python manage.py migrate --noinput
if ($LASTEXITCODE -ne 0) { throw 'Migration failed; do not proceed to first sync.' }

& $python manage.py sync_market_data
if ($LASTEXITCODE -ne 0) { throw 'Initial official-data sync failed; see retry guidance below.' }
~~~

Proceed only when the command says the after-hours data was synchronized, or says it is already up to date and the database was previously initialized. The sync command uses the official TWSE listed-company master and daily after-hours CSV, writes them transactionally, and does not load DemoProvider data, drop tables, or replace unrelated application rows.

If it reports a provider error, it exits with an error code and error identifier; the apply step is transactional and retains last-known-good rows. Fix the network, database, source, or CA problem and rerun the same command after the cooldown. The default retry cooldown is 30 minutes; an upstream Retry-After longer than that is respected. A “busy” result means another sync owns the lease; wait for it to finish. A “cooldown” result is not a successful initial import: wait for the stated time, rerun, and verify the API below. Do not loop rapidly.

### 本機服務與資料確認

同步完成後，以同一組資料庫與 TLS 設定啟動本機服務。auto refresh 在此驗收中維持關閉，避免驗收請求另外呼叫上游：

~~~powershell
& $python manage.py runserver 127.0.0.1:8000
~~~

在另一個 PowerShell 視窗確認搜尋和盤後報價。價格、日期依官方來源更新，不能寫死預期值：

~~~powershell
$search = Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/instruments/?q=2330'
if ($search.count -lt 1 -or -not ($search.results | Where-Object { $_.symbol -eq '2330' })) {
    throw 'Official instrument search did not return 2330.'
}

$quote = Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/quotes/2330/'
if ($quote.source -ne 'OpenDataProvider' -or
    $quote.data_mode -ne 'after_hours' -or
    -not $quote.trade_date -or
    -not $quote.price) {
    throw 'A dated OpenDataProvider after-hours quote was not returned.'
}
$quote | Format-List symbol,price,trade_date,source,data_mode,service_status
Invoke-RestMethod 'http://127.0.0.1:8000/readyz'
~~~

這一步是正常 config.settings、相容資料庫、官方同步與 API 的連線驗收；BrowserFixture 或 SQLite fixture 不能替代實際資料庫驗收。本機 MySQL 8.4.11 已完成整合；實際 Aiven host、TLS CA 與雲端連線仍未驗。若部署 Render，管理者工作站先對 Aiven 完成 migration 與同步，再部署 Render Web Service。Render entrypoint 仍只負責受控 migration 和 Gunicorn，不會在每個 worker 啟動時執行同步。

### 固定 CSV 首次初始化測試

tests/test_initial_sync.py 在新的暫存 SQLite 資料庫、真正 API/middleware 下重現空資料庫：搜尋為空、quote 為 INSTRUMENT_NOT_FOUND、readyz 為 200 且沒有上游呼叫。接著以 tests/fixtures 內固定的官方 CSV 欄位格式資料呼叫 sync_market_data，驗證可搜尋測試普通股 0123、取得 1235.00／2026-10-08 OpenDataProvider 報價，並在下一次同步確認 upsert 不重複新增資料。測試另驗第一次上游失敗會回傳明確錯誤，30 分鐘冷卻後可用同一命令重試。

CSV fixture 僅驗證首次匯入與 API 控制流程，不是真實上市公司或當前行情，也不證明 MySQL 8.4、Aiven TLS 或雲端整合。

## R01–R10 P5 驗收狀態

| 編號 | P5 狀態 | 結果與尚缺證據 |
|---|---|---|
| R01 | 前階段完成；P5 fixture 與正常網站回歸通過 | BrowserFixture UX 路徑及 MySQL 8.4.11 正常網站的 2330 搜尋／選股均已驗證；正常網站來源為 OpenDataProvider、盤後資料。 |
| R02 | P4 行情元件已驗；P5 來源提示回歸通過 | 行情卡與買價旁皆顯示來源、資料模式、交易日或未提供日期及擷取時間；選股／刷新不會覆寫自訂買價。 |
| R03 | 計算核心已驗證；P5 整股／零股 UI 通過 | 1、2 張轉成 1,000／2,000 股；零股 1／999、上限提示與錯誤分支通過。本階段未改金融公式。 |
| R04 | 計算核心已驗證；P5 預算 UI 通過 | 嚴格千分位、0 股、可買最大量及超過專案上限錯誤均實測；SQLite fixture 不代表 MySQL 8.4 整合。 |
| R05 | 計算核心已驗證；P5 費用提示通過 | 費用與稅額計算沿用核心；UI 顯示手續費整元四捨五入及交易稅捨去規則。 |
| R06 | 計算核心已驗證；P5 結果 UI 通過 | 第一個損益兩平候選仍由原核心搜尋；本機瀏覽器結果、空賣價與舊結果標示已檢查。 |
| R07 | 本機 MySQL 8.4.11 整合通過；production 強制 identity；Linux TLS probe 待執行 | MySQL 8.4.11 migration、CRUD／API 整合 pytest、OpenDataProvider 真實同步與重啟後 API 檢查通過。production 僅接受 `VERIFY_IDENTITY`；Aiven endpoint／CA 及 Docker Linux probe 尚未實測。XAMPP MariaDB 10.4.32 未連線、未寫入。 |
| R08 | collectstatic 通過；外部環境預檢完成；映像與雲端未驗 | collectstatic --noinput 和 DEBUG=False manifest CSS／JS／Chart 回應已驗；專案有 Dockerfile／entrypoint／環境範例，但 PATH 與常見位置無 Docker／Podman runtime，未 build/run。專案設定未提供 Aiven TLS CA／endpoint 或 Render service／URL，沒有遠端資源可查。 |
| R09 | 核心與 P4 Provider 已驗；P5 手動／套用 UI 通過 | BrowserFixture 及正常 OpenDataProvider 網站均已實際操作。行情明確套用後保留來源交易日，換股／刷新不改買價，手動修改改標手動；沒有自動回退 Demo。 |
| R10 | 本機備份還原與重啟檢查通過；雲端前置預檢完成，雲端維運未驗 | 本機 MySQL 8.4.11 `mysqldump` 還原至隔離 DB，四表逐列 hash、migration、日期範圍及唯讀 API 相同；MySQL 與網站重啟後首頁/API 全回 200。缺 Aiven 暫存 DB／連線權限及 Render deployed service，故雲端 backup／restore、cold start、redeploy、quota／rollback 未執行。 |

本機測試入口 `127.0.0.1:8000` 使用 BrowserFixture；2330 回傳 605.00、`data_mode=demo`、`trade_date=null`，是固定測試值，不是當前行情。P5 正常 `config.settings` 的 MySQL 8.4.11 網站另在 `127.0.0.1:8123` 實際檢查，真實行情與 API 結果見 `TASKS.md`、`REVIEW.md`。UX01–UX06 的本機操作紀錄見 [`p5_acceptance_cases.md`](p5_acceptance_cases.md)。計算核心已驗證與整體功能已驗證分開追蹤；本機資料庫驗收不代表 TLS、雲端或整體產品已完整驗證。

## 尚待控制台／外部環境

1. 使用者建立 Git private repository 並推送不含密鑰的來源。
2. 使用者登入 Aiven 建立 Free MySQL、建立專用資料庫使用者並下載 CA。
3. 使用者登入 Render 建立 Docker Web Service、設定 Secret Environment 與 CA Secret File。
4. Docker image build 成功後查看首次 migration／Gunicorn logs、`/readyz`、搜尋、報價與手動試算。
5. 先在 GitHub Actions 專案 repository 執行 disposable TLS identity probe 與 MySQL workflow；再使用實際 Aiven endpoint／CA 驗證 `VERIFY_IDENTITY`，執行安全的 `test_` schema 整合測試，並另做備份與暫存 database 還原演練。
6. 記錄公開 URL 及 TLS；本次未部署，無公開 URL。
