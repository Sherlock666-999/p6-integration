# 精確成本訓練與結算目標契約

## 2026-11-22 03:42 獨立 absolute 核算已實作，訓練仍受阻

新增 `short-absolute-net-return-raw-cash-v1`／`exact-absolute-cash-target-v1` 與唯讀 adapter，原目標完整輸出及雜湊不變。四個真實窗口已確認基準不再為新目標必要條件，但仍欠完整行動、成交限制、原時點特徵與合格成本情境，未產生標籤／訓練。新目標尚未接獨立 archive／dataset／model；原排程只接受原目標，不混用。詳見 V3_ABSOLUTE_TARGET_REPORT.md。兩 QA 各 842 passed／52 skipped 並不等於真實模型訓練或 OOS 通過。

## 2026-11-22 絕對目標與超額目標依賴審查

使用者已允許評估獨立版本 absolute_net_return。現有 shared return 路徑在計算股票絕對淨報酬前也要求含息基準，確認是一項可分離的依賴。新 absolute 應與舊 short-total-return-raw-cash-v2／超額目標有不同 label、target、dataset、model 版本，保留完整股票現金流、行動、成交及費稅，不能混訓或暗改舊結果。本輪只完成審查，尚未實作新目標。

新 P6 retrain 入口仍用原精確資料集／門檻。真實各期間樣本 0、fit 0、OOS 未執行；fixture fit 僅暫存庫。FinMind 原始事件收據不等於完整 action coverage，移除基準依賴也無法替代缺少的 PIT／限制／行動證據。詳見 V3_FINMIND_GAP_VERIFICATION.md／V3_P6_MAINTENANCE_REPORT.md。

## 2026-11-22 首次真實訓練狀態

真實 Fugle 歷史來源已小批驗證並接入現有精確標籤輸入 adapter，沒有變更 short-total-return-raw-cash-v2、exact-cash-target-v1、成本口徑、purging 或測試集。3／5 日首次資料集真實合格樣本仍 0，首次此目標訓練與獨立 OOS 未執行；沒有新增 Brier／LogLoss／淨報酬可回報。阻塞已拆解為歷史 PIT 特徵、交易限制、公司行動完整覆蓋與含息開盤等，不再僅籠統列為「缺資料」。既有負績效研究及 research_only／servable=false 保留；詳見 [本輪紀錄](V3_REAL_DATA_CHAIN_UNBLOCK_REPORT.md)。

日期：2026-11-21（Asia/Taipei）。承接 V3-P2／P6；本輪為研究管線工程，不是新績效或正式模型發布。

## 實作與版本

| 項目 | 實際程式與行為 |
| --- | --- |
| 精確目標定義 | `research_target_contracts.py`：exact-cash-target-v1，保存完整 CostProfile、成本 SHA、整股委託股數、短標籤 v2、股利及風險定義 |
| 資料列重建 | `research_cash_training.py`：從已保留的特徵原始證據、價格／公司行動／總報酬基準及持有日曆，重建 ForecastSample；不接受任意填入獲利標籤 |
| 訓練入口 | 原 `train_research_shadow` 新增 observed-shadow-training-cash-v1 JSON 契約，預設仍 dry_run；沒有新增 HTTP 訓練流程 |
| 模型產物 | daily-prospective-shadow-cash-v1、tw-stock-cash-order-v1；固定原 Logistic／Ridge／時序校準配方，3／5 日各自訓練，不動舊凍結 folds 或最終測試集 |
| 影子預測 | `research_shadow.py` 將目標契約綁入新精確模型的不可變記錄；重跑驗證原模型與目標一致，沿用結果不重算 |
| 到期比較 | `research_shadow_outcomes.py` 比較完整目標設定；相符且標籤完整才開啟 eligible_for_target_matched_research_evaluation，不把它稱為校準完成 |

原 daily-prospective-shadow-v1 與 observed-shadow-training-v1 保留，使用原比例費用估算。舊產物、資料集與既有模型訓練配方不改名或覆寫；新舊資料列、不同成本設定或不同委託股數不得混訓。訓練成功仍為 research_only，不觸發 publish。

## 時間與資料契約

新資料列完整重算既有 daily-shadow-input-v1 特徵，核對公司／市場、訊號時間、取得時間與 21 個已收完交易日。金額、價格、費率與標籤使用 Decimal 文字；既有技術特徵與模型參數允許 JSON 數值，不能將這項例外用於金融輸入。

標籤依 short-total-return-raw-cash-v2 重算，持有期日曆核對官方市場來源與已取得時間、休市表、進出場日及連續交易日。年度日曆仍有未即時收錄臨時休市的限制，不宣稱所有臨時變更已覆蓋。

label_available_at 使用原標籤實際計算時間；計算前尚無衍生標籤可供模型使用。訓練時逐列核對此時間不晚於 trained_at、標籤已成熟、資料與數值 SHA 相符，再以原本真正出場時間清除訓練／校準邊界重疊。來源證據及計算時間進入新模型 provenance SHA。這些完整性檢查不是對來源合法性或歷史時間戳記的獨立認證，可信來源 archive 仍是必要條件。

精確模型的 JSON 資料列由 feature_evidence、label_inputs、holding_calendar、label_computed_at 組成。`encode_cash_row` 與 `parse_cash_row` 可往返；後者拒絕額外任意 sample、浮點價格、未成熟計算及未知執行約束。資料集仍有 5 MB 上限，超限回報錯誤，不截斷。

## 推論與結算的限制

推論先核對模型期限與成本效期；即使以最短日曆日計算都無法涵蓋持有期，也拒絕輸出。不用簡單週一至週五推算真正出場日。精確模型輸出保留 **cost_calendar_preflight_required=true**，仍須後續自動 adapter 使用官方未來交易日曆核對完整持有期成本覆蓋；這項尚未接線，不能把目前核心視為正式可交易模型。

完整目標相符的到期結果標 matched_exact_cash_v2，允許「同目標的研究比較」。舊比例費用預測與精確費用結果、不同成本版本或委託股數，仍標 not_verified，排除於此比較。

**eligible_for_model_calibration 仍為 false、servable 仍為 false。** 目標相符、工程測試通過與已訓練，都不能取代真實樣本外評估、預先固定樣本選擇或機率校準檢驗。同一原預測的多個結算修訂不能當成多筆獨立樣本。

## 實際測試與失敗保留

新增 `tests/test_research_cash_training.py` 20 案，另在原結果測試新增 2 案目標相符／不同設定比較。測試包括：獨立現金算式、3／5 日分開、重跑可重現、任意改標籤／特徵／時間／日曆拒絕、舊新或不同股數混訓拒絕、JSON 金融型別、目標缺漏／更名／雜湊錯誤、訓練命令預設不寫及重跑不 fit、候選研究 shadow 的目標保存與重跑。

相關測試最終 **74 passed、10 warnings**（`work/v3-cash-training-release-targeted.log`）。測資均為明確隔離來源，沒有以其模型分數或勝率充當真實研究結果。

保留初輪失敗：新模組尚未存在的 collection error；fixture 暖機窗口跨入缺少年度日曆；特徵小數被誤送入僅接受 Decimal 金融資料的序列化器；整合測試誤用治理動作／先審查為拒絕後再要求 candidate→shadow。修正測資與接線後通過，**沒有放寬資料可得時間、治理狀態機或正式發布護欄**。

完整回歸日誌 `work/pytest-v3-cash-training-py312-*.log`、`work/pytest-v3-cash-training-py310-*.log`，以最後完成日誌為準。`manage.py check` 為 no issues；`makemigrations --check --dry-run` 為 No changes detected，未執行正式 migration。

## 真實資料與安全狀態

本輪 `work/v3-cash-training-real-readiness-20261121.json` 重新核對 2330、2881、2882、2603、2618、1216、TPEX 6488：ready_inputs=0、registered_prospective_models=0，本輪真實訓練及新預測寫入均為 0。五檔的已觀測可得日線窗口不足，2882／1216 缺已保留日線。價格／日曆／模型登記 archive SHA 前後不變。這不推翻先前 P2 已執行且未過關的歷史研究結果，兩者分開保留。

尚缺保留資料自動組建訓練集與到期結算 adapter、完整公司行動／基準／交易限制來源、未來持有期日曆 preflight，以及 evaluate／retrain 作業整合。未將 JSON 介面包裝成要求使用者每日手工填行情的產品流程。

無新依賴、網路抓取、正式 MySQL 寫入、模型發布或背景排程啟用。8125 保留明示唯讀 Fugle 模式，不修改 .env 或原行情／圖表／新聞功能。資料表筆數與唯讀 session 檢查輸出於 `work/v3-cash-training-db-20261121.json`；筆數一致只是輔助證據，不是所有資料列的值雜湊。

## 還原與下一步

本輪改動前四份來源保留於 `work/v3-cash-training-before-20261121-142947/`，包含影子模型、訓練命令、影子預測與結果服務。還原這四份並撤回新增 research_cash_training.py、research_target_contracts.py 與對應測試，可撤回本增量；沒有真實模型或正式資料表需要回退。

下一步是從可信保留 archive 自動組建／重建資料集，核對可得時間、完整持有期日曆與執行限制，接入有界 evaluate 批次。資料不足時繼續回報缺項，禁止人工指定勝率或修改既有負績效。整體 V3／P6 仍 IN_PROGRESS。


## 最終完整測試

Python 3.12.14：650 passed、51 skipped、10 warnings，173.68 秒；Python 3.10.11：650 passed、51 skipped、10 warnings，175.42 秒。51 個略過為明確 opt-in 的 MySQL 測試，未對正式 DB 執行；10 個為既有 CheckConstraint.check 棄用警告。

- `work\pytest-v3-cash-training-py312-ea72f2eaf42c4e28964009c85f2cedcf.log`
- `work\pytest-v3-cash-training-py310-23c5b73d368848bc88aad5f51a94e529.log`
