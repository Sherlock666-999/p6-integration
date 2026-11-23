# P5 R08／R10 外部部署唯讀預檢

查核日期：2026-10-12（Asia/Taipei）

## 結果

本機預檢完成；R08 的容器建置、TLS 連線與公開網站，以及 R10 的雲端維運尚未執行。這是環境前置條件不足，沒有觀察到產品程式錯誤。

檢查只讀取本機工具可用性、專案設定檔是否存在、設定變數名稱是否存在及憑證檔是否存在；沒有輸出任何設定值或密鑰，沒有呼叫外部服務，也沒有建立帳號／資源、接受條款、啟用付費服務或安裝 Docker。

| 項目 | 實際檢查 | 結果 |
|---|---|---|
| Container runtime | PATH 與常見安裝位置檢查 `docker`、`docker-compose`、`podman` | CLI 與 Docker／Podman 常見安裝路徑均不存在，無法執行 image build/run。 |
| Aiven／Render CLI | 檢查 `avn`、`render` | 兩者均未安裝。 |
| 專案部署檔 | 檢查 `Dockerfile`、`.env.production.example` | 兩者存在，範本不是實際服務端點或可用密鑰。 |
| TLS／雲端設定 | 只檢查專案 `.env` 與目前程序環境中 `MYSQL_SSL_CA`、`MYSQL_SSL_MODE`、`AIVEN_HOST`、`AIVEN_SERVICE_URI`、`RENDER_API_KEY`、`RENDER_SERVICE_ID`、`RENDER_EXTERNAL_URL` 等名稱是否有值 | 查核範圍內均未設定；未顯示或複製任何值。 |
| CA 憑證 | 查核專案目錄內 `.pem`、`.crt`、`.cer` 檔案，並檢查是否有實際本機 CA 路徑設定 | 專案內無 CA 檔，沒有可用的本機 Aiven CA 路徑。 |
| 雲端資源狀態 | 嘗試查詢 Aiven／Render 帳號與資源 | 未查詢；本機沒有已配置的端點與憑證，且未呼叫外部 API。 |

## R08 待具備條件

- 可用且已啟動的 Docker Engine／相容 runtime 及 `docker` CLI；本機環境目前沒有安裝。完成後才可執行 Docker build/run 與容器 health check。
- 可用 Aiven MySQL 8.4 端點：host、port、database、username、password，並提供可讀的 CA 憑證；production 設定 `MYSQL_SSL_MODE=VERIFY_IDENTITY`、`MYSQL_SSL_CA`，以及必要的來源 IP allowlist。憑證只存入受控本機／平台 secret，不貼在聊天或命令列。實際部署前須確認所用 MySQL client runtime 支援 hostname verification。
- 已建立且獲授權使用的 Render Web Service／repository，設定 `DJANGO_ALLOWED_HOSTS`、`DJANGO_CSRF_TRUSTED_ORIGINS`、`DJANGO_SECRET_KEY`、Aiven 連線與 CA Secret File，並提供服務 URL 以檢查 HTTPS、`/healthz`、`/readyz`。
- 目前沒有建立或操作上述帳號／付費資源；需由使用者先提供可用的環境或明確選定既有資源。

## R10 雲端維運待具備條件

本機 MySQL 8.4.11 的 `mysqldump` 備份／隔離資料庫還原，以及 MySQL／Django 重啟後資料保留已通過，詳見 `REVIEW.md`。Aiven／Render 版本仍需：

- Aiven 資料庫可連線憑證及權限，可建立隔離 restore database 並執行 dump／restore；不可直接覆蓋正式資料庫。
- Render 已部署服務及授權，供 cold-start、health check、重新部署後資料持續性與 rollback 驗收。
- 建立雲端資源前核對目前方案、配額、費用與 rollback 限制；本輪沒有登入控制台，也沒有讀取遠端資源狀態。

## 停止點

R08／R10 前置環境未具備，故沒有進行 image build、遠端 TLS／HTTPS、雲端備份、cold-start 或 rollback。P5 本機驗收已通過；整體產品仍未完整驗證。取得上述既有環境後再接續 P5；P6 尚未開始。

## 2026-10-14 TLS 身分驗證準備追記

P6 已完成並獲獨立核包後，P5 TLS 子項續作只補 deployment settings、隔離測試與文件；沒有進入雲端操作，也沒有讀取本機 `.env` 或操作本機資料庫。

- production `config.settings` 現在要求可讀 CA 檔且 `MYSQL_SSL_MODE=VERIFY_IDENTITY`；`VERIFY_CA` 僅能由開發模式明確使用。`.env.production.example` 與 Render／管理者工作站步驟已同步。
- 新增 `compose.mysql-tls-test.yaml`、臨時 CA／SAN=`DNS:db` 憑證產生器、`tests/mysql_tls_identity_probe.py`，並把四個案例加入手動 `.github/workflows/disposable-mysql84.yml`：正確 CA＋hostname、錯誤 CA、同 IP 錯誤 hostname、停用 TLS 對 `require_secure_transport=ON` server。probe 使用相同 Dockerfile，輸出實際 `mysqlclient`、Connector/C 及 `ldd` runtime library 指紋；容器網路 internal、不發布 port，Fugle/public flags 關閉，測試資料與憑證僅為 ephemeral。每個負向案例限定錯誤碼：錯 CA／hostname 為 2026，停用 TLS 為 server error 3159；連線、DNS、認證與 DB 錯誤不能誤算通過。各負向案例前後都重新驗證正確 CA+host encrypted session。Compose 使用 `--env-file /dev/null`，Django 設 `PYTHON_DOTENV_DISABLED=1`，不讀取工作副本 `.env`；盤後 auto refresh 設定值保留為 production 範例的 `1`，但 probe 不呼叫行情 API。
- 可用環境尚無 Docker CLI、專案 GitHub repository/runner、Aiven endpoint 或 CA。故本次不會聲稱 Compose YAML schema、image build、Linux runtime fingerprint 或四項 TLS 情境已通過。實際 workflow 必須在專案 repository 的 GitHub Actions 上執行後，才能提供 Linux runtime 證據；通過後仍需 Aiven hostname／CA 實連驗證。
- 最小後續操作：使用者先建立專案專用 GitHub private repository，推送排除 `.env`、憑證及資料庫備份的來源；手動執行 `Disposable MySQL 8.4.11 CI` workflow。若 TLS probe 通過，再由使用者建立／登入 Aiven、取得 MySQL endpoint 與 CA，依核准的獨立雲端驗收流程測試。沒有建立帳號、接受條款、傳送資料或建立付費資源。
