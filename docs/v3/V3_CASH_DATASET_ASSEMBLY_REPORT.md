# 前瞻結果自動組建重訓資料集

日期：2026-11-21（Asia/Taipei）。範圍為 V3-P2／P6 的研究資料接線，**只處理已有前瞻結果後的重訓資料**，不取代首次模型的無模型標籤累積與初始化流程。整體 V3 尚未完成。

## 已完成程式

- `research_cash_dataset.py::build_cash_dataset`：唯讀連結四個既有 archive；不抓行情、不 fit 模型、不建立來源資料庫。
- `ResearchShadowOutcomeStore.snapshot`：單一 SELECT 的一致快照、有界逐列讀取；筆數或位元組超限明確失敗，不靜默截斷。預設 1000 筆、20 MB，可明確調整至最多 10000 筆，資料集仍受原訓練入口 5 MB 限制。
- `build_cash_training_dataset` 管理命令：預設 dry_run；execute 才以不可覆寫、原子建立的 JSON 輸出資料集。既有同內容檔案沿用，內容不同須另建版本；輸出不能指向來源 archive。

## 選取及時間規則

1. 先在指定 as_of 內按原預測 SHA 選取最新觀測截止時間，再按實際計算時間選版本。晚到的較舊觀測不覆蓋較新的知識；同順位相矛盾版本停止組建。
2. 最新結果若撤回、缺資料或未成熟，不回頭挑舊的好結果。同一股票／市場／訊號／週期，即使由不同模型產生，也只計一個樣本；完全相同證據沿用最早可得結果，衝突證據整組排除，不挑高收益版本。
3. 核對原始 prospective_shadow 記錄、原特徵 SHA／輸入 SHA／source_cutoff、特徵實際保存時間在訊號到推論之間。歷史重播不能混入；特徵損毀或身份／雜湊不符是硬性錯誤，不當作方便的缺值剔除。
4. 從結果保留的原始輸入重建精確成本標籤，核對公司、週期、財務值、費稅、假設執行、時間及來源契約；再依當時可見的官方年度日曆確認持有日。臨時休市完整性的既有限制仍存在。
5. 一份資料集只能有一種完整成本／股數目標。未指定時只允許唯一目標；有多種則要求明確選擇，不依獲利高低自動挑費率。可預先用 since 與 qualified symbols（如 TWSE:2330）固定研究範圍，選取條件存入資料集。
6. 校準期固定取最後約 20% 訊號日期，至少 10 日／30 列；其餘較早資料作訓練，按真實出場日期排除跨入校準期的列。仍須至少 100 訓練列、20 訓練日期。這是研究工程最低門檻，不是統計充分性的保證，也不是最終 holdout。

## 舊 hash 與 UTC 重編碼

早期標籤的 input_sha256 可能包含原 datetime 的時區文字；結果 archive 的保留輸入則已正規化 UTC。兩者在語意相同時，重建 hash 仍可能不同。本流程不修改舊資料或假稱舊 hash 已由新表示通過重驗：資料集同時保留原 outcome SHA、原標籤 input SHA，以及重新計算的 label／input SHA，並記錄 reencoded_label_hashes 數量。

原結果完整內容先經外層 SHA 驗證；再以保留 UTC 輸入獨立重算，所有財務、現金流、時間與執行契約須相符，才產生研究衍生列。這是對已知值的可追溯重建，不是舊 hash 或外部來源的獨立認證。不得將重編碼差異隱藏成相同原始版本；正式研究來源完整性審查仍需保留這項差異。

資料列 label_available_at 採原結果實際計算時間，因數值在原記錄已存在；資料集組建與後續模型訓練都在現在執行，不倒填歷史模型。報告的 as_of 是資料截止，資料集的 data_as_of 是已採用輸入時間；每次執行時間不寫入訓練文件以免相同資料無故改 SHA。來源未變時 JSON 可完全重現，原訓練命令能沿用相同版本而不重新 fit。

## 測試與實際結果

新增 `tests/test_research_cash_dataset.py` 17 案。隔離測資有 140 個唯一訊號，依固定規則得到 107 訓練列、30 校準列、3 列 purging。這些數字是工程測資，**不是實際台股樣本或獲利紀錄**。

驗證：同資料重跑相同文件；最新撤回移除舊結果；較舊知識晚計算不覆蓋新版；同股同日不同模型只計一次；衝突標籤不挑有利版本；特徵損毀停止；超筆數／byte 上限失敗；缺 archive 不建立空庫；預設不輸出；既有輸出不覆寫；限定股票無資料明確阻擋；最後由組建 JSON 實際接入原訓練命令 fit 隔離研究候選，仍不發布。

初輪 red log 為缺新模組的 collection error；其後相關測試為 32、39、42 passed，完整保留於 `work/v3-cash-dataset-*.log`。最後新增統計欄位後，完整雙 Python 日誌為 `work/pytest-v3-cash-dataset-py312-*.log` 與 py310 對應檔，須以完成的原始 log 為準。

`manage.py check` 為 no issues；`makemigrations --check --dry-run` 為 No changes detected。沒有正式 migration。

## 真實環境預檢

`work/v3_cash_dataset_preflight.py` 實際執行 3／5 日管理命令預檢，結果記於 `work/v3-cash-dataset-actual-preflight-20261121.json`：兩者均 blocked_data，缺少 prospective feature、prediction、outcome archive。已存在的 12 份研究 archive SHA 前後相同，缺少的來源沒有被建立為空庫，沒有輸出訓練 JSON、沒有 fit 或發布模型。

這些是明確命名的預定前瞻 archive 路徑；不能把缺檔說成已存在且有零筆的正式資料表。先前七檔資料不足與現有 15 份舊研究產物的狀態仍分開保留。本輪不是首次真實模型訓練或真實前瞻績效驗收。

## 限制、還原與下一步

- 首次模型不能依賴「先有模型預測才有標籤」的循環；下一步需建立不依賴預測的觀測訊號／到期標籤來源，並接入初次訓練組建。
- 有界讀取超限就停止；大規模全市場歷史需預先定義分期／範圍，不得為通過門檻挑掉虧損樣本。此命令尚未接入四類作業排程。
- 成本與股票範圍一致不等於具備樣本外預測價值。輸出一直是 research_only，production_predictions_enabled=false。
- 無新網路調用、依賴或正式 MySQL 寫入；8125 的唯讀 Fugle 來源不變。
- 舊結果服務備份：`work/v3-cash-dataset-before-20261121-180310/research_shadow_outcomes.py`。還原此檔並撤回新組建服務／命令／測試即可還原本增量，沒有真實來源庫或模型版本需回退。


## 最終完整回歸

Python 3.12.14 與 3.10.11 各 667 passed、51 skipped、10 warnings。51 個為 opt-in MySQL 測試，本輪未對正式 DB 執行；10 個為既有 CheckConstraint.check 棄用警告。

- `work\pytest-v3-cash-dataset-py312-c3a8f53ed7d0411f95b9bc872a97e7c0.log`
- `work\pytest-v3-cash-dataset-py310-acc2f07f41014a3ab85b9e2903fd2fac.log`
