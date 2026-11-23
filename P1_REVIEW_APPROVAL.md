# P1 複核與 P2 批准

日期：2026-10-11（Asia/Taipei）

## 結論

P1 計算核心通過本次審查。原交付的計算模組沒有修改；本次修正規格文件與 API 請求範例，新增一項契約範例測試。以這份審查修正版作為開發基準，批准開始 P2：Django、MySQL 8.4、HTTP API 與明確標示的 DemoProvider。

P2 尚未開始或驗證。本次批准不代表 Django、MySQL、行情、UI 或部署已完成；P2 結束後須再次交付實際程式及測試結果。

## 實際複驗

| 項目 | 方法 | 結果 |
|---|---|---|
| 原交付測試 | Python 3.12.14、pytest 9.1.1，執行 `python -m pytest` | 56 passed in 0.07s |
| 依賴版本 | 隔離 venv 安裝 `requirements-test.txt`，比對 `pip freeze` | 6 個鎖定套件版本相同 |
| 原 API 文件請求範例 | 解析 JSON 後實際呼叫 `calculate()` | 發現 `UNKNOWN_FIELD`：舊折數欄位不受支援 |
| 修正後的契約範例 | 文件請求呼叫核心，與文件成功回應逐欄比對 | 完全一致 |
| 財務數值及兩平價 | 以整數「分」及 `fractions.Fraction` 獨立計算；固定隨機種子 20261011，包含費率、折數、最低費及級距邊界 | 700 組通過 |
| 預算股數 | 以獨立費用公式枚舉模式內所有股數，核對最大值、剩餘預算、上限及超限錯誤 | 100 組通過 |
| 下一合法價格 | 使用獨立整數價格階梯核對邊界及最高輸入價格的下一報價 | 12 組通過 |
| 審查修正版測試 | 原 56 項＋新增文件範例一致性測試 | 57 passed in 0.07s |

覆核程式隨包交付於 `review_checks/independent_audit.py`，可在專案根目錄執行 `python review_checks/independent_audit.py` 重現 700／100／12 組檢查；只需要 Python 標準函式庫。

獨立覆核包含：買進總支出、賣出淨額、淨利、每股成本及報酬率量化、第一個合法兩平價、整股與零股預算結果。Fraction 算法沒有呼叫計算模組的費用、價格級距或搜尋 helper 來產生預期答案。兩平價以獨立價格階梯逐一檢查；預算以枚舉驗證。

## 修正事項

1. `docs/api_contract.md` 的通用說明與請求範例仍保留 `buy_discount_tenths`／`sell_discount_tenths`，但 P1 核心及後續規則使用 `buy_discount`／`sell_discount` 十進位字串。已統一為字串折數；10 折傳 `"10"`，2.8 折傳 `"2.80"`。
2. 原 `PROJECT_PLAN.md` 與 P1 補充指令在折數欄位及進位方式配置上不同。已同步原計畫第 6、9 節，以 P1 已固定的字串折數與固定進位規則為準。P0 當時的複製／雜湊記錄屬歷史證據，不能拿來宣稱本次更新後的計畫仍與最初副本同雜湊。
3. 新增 `tests/test_api_contract_examples.py`：不只解析 JSON，而是執行文件中的請求，核對文件中的完整成功回應。
4. 原 `REVIEW.md` 的 P1 迭代敘述曾寫「最終 55 項」，與原交付實際 56 項不一致。歷史紀錄保留；本次複驗數字以本文件為準：原版 56，修正版 57。

## 修改清單

- 更新：`PROJECT_PLAN.md`、`docs/api_contract.md`、`TASKS.md`、`REVIEW.md`。
- 新增：`tests/test_api_contract_examples.py`、`review_checks/independent_audit.py`、本文件、`P2_HANDOFF.md`。
- 未修改：`market/services/calculator.py` 及原 `tests/test_calculator.py`，未改動費用、預算或兩平算法。

## 本次審查限制

- 獨立覆核為有限案例與程式碼審查，不能當作全部可能輸入的形式化證明。
- 沒有 Django、MySQL、HTTP 服務、行情連線、瀏覽器或雲端驗收；它們屬後續階段。
- `T10–T15` 維持未完整驗證；`R03–R06`、`R09` 的計算核心已驗證，整體產品需求仍進行中。
- 沒有建立網站或試算示範啟動入口；獨立覆核程式僅供驗證，已標示 `# 主程式`。P2 建立 `manage.py` 時須加入同一註解。

## 使用方式

將審查修正版的同名檔案合併回 VS Code 專案，保留自有環境、Git 記錄與密鑰設定。請 LUNA MAX 先讀 `P2_HANDOFF.md`，只執行 P2；完成後停止並交付程式、migration、測試及審查紀錄。
