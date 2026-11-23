# V3 狀態 API 與 Python 3.12 實站驗收

2026-11-20，台北。P6 狀態 API 工程已驗證，整體 P6 仍 IN_PROGRESS；新模型未發布，前端新四區塊、完整發布／回退狀態機、前瞻影子與自動作業整合仍未完成。

網站：**http://127.0.0.1:8125/**。可直接核對 [模型狀態](http://127.0.0.1:8125/api/v3/model-status/)、[研究庫覆蓋](http://127.0.0.1:8125/api/v3/data-coverage/)、[2330三日狀態](http://127.0.0.1:8125/api/v3/predictions/2330/?market=TWSE&horizon=3d) 及 [6488長期狀態](http://127.0.0.1:8125/api/v3/long-term/6488/?market=TPEX&horizon=6m)。這些是唯讀 JSON，尚未增加首頁新卡片。

## 程式修改

- `research_release.py`：從既有登錄報表重算研究門檻，不信任通過布林值。統計摘要通過與正式發布明確分開，未有完整證據就不可服務。現有固定歷史fold不當可用於今天的推論模型。
- `v3_status.py`：唯讀版本狀態、所選股票長特徵缺項、研究庫覆蓋與歷史metadata。特徵校驗公司／時間與內外cutoff；長特徵不套入短期／盤中。沒有抓來源、建立資料表或計算新評估。
- `v3_views.py`／`v3_urls.py`、`config/urls.py`：七個獨立V3 GET端點，市場＋股票篩選、期間驗證、未來／重複／不支援參數拒絕；原v1語意保留。
- `research_registry.status`：時點created_at篩選、同讀取交易的列數／大小預檢與checksum。
- `research_predictions.history`：依公司／期限直接查詢，只有實際建立時間已到的歷史重播可見，最多100列，不公開其機率。
- `ApiPolicyMiddleware`：v3共用現有v1的限流與JSON錯誤護欄，CSRF仍保留。`config/settings.py`只新增本機研究庫root設定，未更動正式環境TLS／密鑰規則。
- `audit_release_candidates`：可重現的唯讀審查命令；不發布、不寫模型或MySQL。

## 真實研究狀態

實際登錄 **15 artifact**：2評估報告、12歷史fold模型、1限價選擇器。兩評估報告未通過既有報表統計門檻；其餘artifact沒有可供本入口判定的完整連結評估，不混稱為13個已通過／失敗的獨立績效研究。總發布模型0，全部不可服務。

資料覆蓋API讀到價格6,239版本列、財報9、新聞419（含修訂，不是419件獨立事件）、公司1,987、日曆2、長特徵14（含舊v1試組裝7及v2七筆）。公司行為、完整證明及成熟長標籤均0。這些是研究庫列數，不能當合格訓練樣本或正式網站全部歷史覆蓋。

## 8125 HTTP 實測

共23個GET檢查：health／ready、模型／覆蓋、原搜尋、重播metadata，七檔各三日及長期狀態，再測隔日與盤中端點及未來查詢。22個預期200、未來查詢預期400，全部符合；另GET首頁200，下載的app.js與工作區SHA相符。

| 股票 | 市場 | 三日／長期HTTP | V3結果 |
|---|---|---|---|
| 2330 台積電 | TWSE | 200／200 | 待驗證，無核准模型；長期列出已保存缺項 |
| 2881 富邦金 | TWSE | 200／200 | 同上，價格／機率／推薦均null |
| 2882 國泰金 | TWSE | 200／200 | 同上 |
| 2603 長榮 | TWSE | 200／200 | 同上，代號及名稱各自正確 |
| 2618 長榮航 | TWSE | 200／200 | 同上，未借用長榮資料 |
| 1216 統一 | TWSE | 200／200 | 同上 |
| 6488 環球晶 | TPEX | 200／200 | market=TPEX，未跨到上市代號 |

14個股票狀態請求中位 **52.4135 ms**、最大 **81.593 ms**。這只是本機HTTP時間，不是瀏覽器換股顯示時間或負載SLA；沒有藉此宣稱前端新介面／快速換股新功能已驗收。完整證據 `work/v3-http-status-acceptance-20261120-151222.json`。

正式MySQL在這些新端點只讀Instrument；重播／報表／覆蓋只讀獨立SQLite。原新聞worker照舊運作，本輪沒有指示它新增回補或重建任務。原報價、熱門股、歷史圖以全套既有回歸測試驗證；沒有另外呼叫會觸發正式行情刷新／寫入的實站端點，也沒有以HTTP首頁GET冒充瀏覽器互動驗收。

## Python 3.12 補驗與環境盤點更正

先前報告寫「隔離測試僅3.10／3.12未安裝」並不足以描述整台主機。這次實際找到應用程式隨附 **Python3.12.14**，用它建立 `work/v3-qa312-env`，沒有修改系統Python、應用程式隨附runtime或原虛擬環境。依原requirements-test安裝：Django5.2.18、pytest9.1.1、mysqlclient2.3.0等；實際完整依賴見 `work/v3-qa312-actual-dependencies.txt`。

| 環境 | 實際結果 | 日誌 |
|---|---|---|
| Python3.10.11，既有隔離QA | 476 passed、51 skipped、10 warnings，52.76秒 | `work/pytest-v3-status-final-116530d0d7fe4c8cb4ba8ff9e6a5c07a.log` |
| Python3.12.14，新獨立QA | 476 passed、51 skipped、10 warnings，45.65秒 | `work/pytest-v3-status-py312-cad1b2ba28934337a9a48e33a0bade66.log` |

新增24個執行案例（含參數化），涵蓋無庫不建檔、原始門檻與假通過旗標、即使統計通過仍不發布、上下市／市場篩選、各端點nullable契約、未來／無時區／重複查詢、資料庫錯誤不洩密、損毀checksum、限流共用、歷史實際紀錄時間、長特徵時點／跨股檢查、覆蓋口徑及唯讀審查命令。51個一次性MySQL測試未對正式庫執行；10個為既有CheckConstraint棄用警告。

3.12的Django check無問題，隔離SQLite設定的makemigrations --check --dry-run無變更；node --check通過，全套pytest亦執行既有前端行為回歸。這是工程及API驗證，不是預測勝率或新模型發布驗證。

## 重載過程、失敗與恢復

8125原程序9336使用目前工作區、`--noreload --nothreading`，因此新路由初次404。以唯讀psutil7.1.3工具核對CWD、PID建立時間、參數及監聽端口後才停止該已確認程序；工具只裝在work/v3-inspection-tools，不是產品依賴，未停止或更動無關程序。

第一次照程序顯示的基礎Python執行檔重載，因原venv啟動器與基礎執行檔不同，缺dotenv而失敗；第二次改用通過測試的3.12環境，但.env的生產模式將HTTP轉HTTPS，本機開發server不支援而失敗。隨後用既有本機開發方式明確設DJANGO_DEBUG=1，保留CSRF與.env檔案，成功恢復HTTP8125。未修改生產TLS設定、未關閉任何全域安全規則；失敗日誌保留在work/v3-web-8125-20261120-071000.*及work/v3-web-qa312-20261120-151124.*。

目前網站launcher PID22212／listener PID24380，原新聞launcher PID12128／worker PID24232保留。`p6-local status`及`p6.ps1 status`均確認HEALTH=ok、READY=ready、原GLOBAL_NEWS_WORKER=running，MySQL8.4.11／33308正常。伺服器狀態紀錄更新為實際新PID，原紀錄備份；原新聞狀態JSON只修正PowerShell5可辨識的UTF8 BOM，內容與程序不變，避免錯判缺worker而重複啟動。

重現與操作：

```powershell
.\work\v3-qa312-env\Scripts\python.exe manage.py audit_release_candidates --registry work/v3-model-registry.sqlite3
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ops\p6.ps1 status
# 需要啟動網站時沿用原入口，或明確給已驗證的Python：
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ops\p6-local.ps1 start -Port 8125 -PythonPath .\work\v3-qa312-env\Scripts\python.exe -IntradayMode inherit
```

PowerShell旗標只用於既有本機腳本的該次執行，沒有變更系統ExecutionPolicy。程序檢查時的環境只在記憶體使用，沒有把密鑰值保存到報告、程序紀錄或對外API。

## 尚未完成

回復副本在 `work/v3-status-rollback-before-20261120/`：五個既有程式檔的本輪修改前功能版本，由已知小範圍變更反向重建；registry另與前次桌面交付比對未修改部分後取回。這不是宣稱有修改前的Git快照或所有檔案逐位元備份。沒有覆蓋目前程式；移除新路由即可先停用新API，正式回復須配合已確認的網站程序重載，不應把舊PID狀態檔當成仍存活程序還原。原資料庫及研究資料不需要刪除或遷移。

獨立研究／產品新UI、candidate→shadow→qualified→serving與稽核publish／rollback、真正前瞻影子預測及成熟結果、排程四類作業與監控、正式來源缺漏補抓、P4消融與P5完整資料／模型仍待完成。這次交付不把P6或V3整體標完成，模型數值維持null，後續持續做可獨立驗證的工程。
