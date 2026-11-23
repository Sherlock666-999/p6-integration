# P5 Compose 與一次性 MySQL CI 準備

日期：2026-10-12（Asia/Taipei）  
範圍：只新增可重現的本機 Compose 與手動 GitHub Actions CI 設定；不改產品計算、既有測試案例或 Django 模型。

## 配置差異

- 新增 `compose.yaml`：使用既有 `Dockerfile` 建置 app，啟動 MySQL 8.4.11；MySQL 使用 Compose 專案具名 volume，設定 DB/app healthcheck 與 app→DB 健康相依。MySQL root host 設為 `%` 以支援隔離 stack 的 host-side disposable tests，但 DB host port 僅綁 loopback；app 使用 `stock_app`。沒有 host networking、XAMPP bind mount、DemoProvider 載入或雲端 credentials。
- 新增 `.env.compose.example`：只有可替換的本機佔位值。實際 `.env.compose` 由使用者本機複製建立；`.gitignore` 額外明確保留範本、不追蹤實際環境檔。
- 網站只綁 `127.0.0.1:8124`，MySQL 只綁 `127.0.0.1:33307`；容器內使用 service DNS `db:3306`。MySQL persistent volume 為 `stock-site-p5-local_mysql84_data`（Compose 依頂層 project name 與 volume key 命名）。
- Compose 使用 `DJANGO_DEBUG=1`、本機無 TLS DB，定位是本機開發驗證，不代表 production、Aiven TLS 或公開 HTTPS 通過。`MARKET_DATA_AUTO_REFRESH=0`；首輪行情由管理者明確執行 `python manage.py sync_market_data`，entrypoint 不呼叫 `load_demo`。
- 新增 `.github/workflows/disposable-mysql84.yml`，唯一 trigger 是 `workflow_dispatch`。它預備在一次性 runner 上 Compose build/up，輪詢 readiness、執行 health、instrument search 與 CSRF-protected calculator API smoke，再以 `test_stock_site_disposable` 執行完整 pytest。沒有 schedule、Aiven、正式帳密、真行情 sync、push、image publish 或 deploy 步驟。

## 現有工具的靜態核對

- `compose.yaml`、環境範本、workflow、README 和 deployment 說明均存在；原本沒有 Compose 檔與 `.github/workflows/`。
- `Get-Command docker,docker-compose` 沒有找到命令；容器 runtime 無法使用，故未執行 `docker compose config`、build、up、container health、HTTP/API smoke 或 workflow。
- 16 項本機靜態斷言通過：MySQL tag／volume／healthchecks／dependency、loopback ports、沒有 host network/seed、環境範本與 ignore 設定、Docker context 排除、手動 trigger、build/run/readiness/API/full-pytest 步驟及無 publish/deploy/volume deletion。執行環境沒有 Docker/YAML parser（PyYAML、Node `yaml`/`js-yaml`、`actionlint`、`yq` 均不可用），所以這些不是 Compose schema 驗證或 workflow parser 結果。
- `netstat -ano -p tcp` 顯示既有 listener：`3306` PID 8900、`33306` PID 16276、`8123` PID 32336。`33307` 和 `8124` 當時未監聽；新設定使用 loopback 上的這兩個空 port，不會改動現有服務。Compose 尚未啟動，這項檢查不代表未來 port 永遠空閒。
- 專案 `.dockerignore` 排除 `.env`、`.env.*`、`tests/`、`work/`、`staticfiles/` 與 `.git/`；Dockerfile 使用明確 `COPY` 清單，不會把 tests、`.env` 或 CA/金鑰複製到 image。`.env.compose.example` 只含 placeholder；未建立 `.env.compose`。
- Workflow 設定已靜態核對：手動 trigger、`contents: read`、只 build 不 push、Docker Compose DB 為 MySQL 8.4.11、先檢查 app readiness/API 後才執行完整 pytest，最後 `down --remove-orphans` 不使用 `-v`。workflow 未 push 至 GitHub、未觸發，不能標為 CI 通過。

## 狀態與限制

P5 本機 MySQL 8.4.11／127 tests／GUI／備份還原既有驗收保持通過；本次只準備未執行的 Compose/CI。R08 實際 Docker build/run、TLS、cloud URL/health；R10 雲端 backup/restore、restart/cold start/rollback 仍待具備授權端點與環境後驗證。整體產品未完整驗收，P6 未開始。

下次可再生 source bundle 時應略過 `staticfiles/`，讓 Docker/GitHub build 重新產生 manifest；歷史上已接受的 manifest bundle 保留，不拿舊 manifest 搭配新 source。
