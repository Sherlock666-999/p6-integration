# 前瞻預測到期結算核心：實作與驗收

日期：2026-11-21，Asia/Taipei。範圍為 V3-P2 標籤契約與 V3-P6 前瞻觀測工程增量，不表示整體完成或模型已驗證。

## 已完成

1. `research_shadow.py::prediction_by_sha`：只能讀取已保存且在指定 cutoff 可見的 prospective_shadow 記錄；核對內容 SHA、資料欄位、3／5 日週期、20:00 訊號與實際推論在其後 5 分鐘內。歷史重播、損毀內容與身份不符均拒絕。這是本機 archive 完整性檢查，不是抵抗可改寫整份 archive 攻擊者的簽章認證。
2. `research_shadow_outcomes.py::ResearchShadowOutcomeStore`：獨立 SQLite、不接 Django ORM、MySQL、網路或模型訓練；預設 dry_run 不建立結果 archive，execute 才建立專用結果表。與原預測 archive 分離，保留原預測不覆寫。
3. 三種狀態：pending_maturity、blocked_data、settled_research。前兩者沒有 label_win 或淨報酬數字，不能被當成敗率、零收益或成熟樣本。
4. 完整保存預測 SHA、模型／股票／週期、來源輸入、成本版本、標籤輸入 SHA、計算時間及觀測 cutoff。computed_at 是實際當次時間；as_of 可較早，但不得晚於實際計算或早於原預測，且不能用 label_options 藏入不同 cutoff。
5. 冪等鍵含預測、標籤版本、輸入與狀態／缺項。重跑沿用首次結果；BEGIN IMMEDIATE 與唯一鍵保護並行。成本或資料修訂新增版本，不改寫先前結果。歷史查詢不把較早 as_of 的新計算假裝當時已有結果。
6. 短標籤升版為 **short-total-return-raw-cash-v2**，增加假設進出場時間與完整買賣現金流（執行價格、金額、佣金、稅額、滑價設定）。原長期公開函式維持原輸出，透過共用核心的 opt-in 取得新欄位，未改舊長期標籤或覆寫 archive。

## 契約與限制

既有 prospective shadow 模型的訓練目標仍為比例費用估算；本次標籤是整元費稅與最低費的精確成本假設，尚未完成目標對齊。因此每筆結果明示 `prediction_target_compatibility=not_verified`、`eligible_for_model_calibration=false`、`research_only=true`、`servable=false`。不能以此直接計算並宣稱該模型的有效校準、獲利機率或正式績效。

原 v1 短標籤交付保留，不覆寫舊交付；目前呼叫產生 v2。長期 126／252 日版本不變。報價來源 Fugle 的真實性與模型可服務性仍為兩個關卡。

結算仍是假設開盤／收盤執行，不是券商實際成交；原始價、合法級距、成交量、停牌／鎖死限價、除權息完整覆蓋與總報酬基準都必須足夠。沒有記錄的公司行動不等於確認沒有除權息。

保存的候選修訂不可當成多筆獨立交易。首版只提供版本紀錄，不會自動選取最有利的修訂、不彙總勝率；後續報表需固定 as-of／修訂政策，同一原預測只計一次。history 為最多 1000 筆的有界查詢，不宣稱已有全量監控或分頁作業。

尚未接入背景排程、訓練資料集或正式 HTTP API。缺少自動從保留價格／公司行動／基準 archive 建立結算輸入的 adapter 及模型目標版本契約；完成此核心不能替代這些未完成工作。未新增需要使用者每日手動填價的產品流程。

## 真實資料檢查（非隔離測試）

`work/v3-outcomes-real-readiness-20261121.json`：實際重新檢查 2330、2881、2882、2603、2618、1216 與上櫃 6488；ready_inputs=0、registered_prospective_models=0、predictions_written=0、models_trained=0。2330／2881／2603／2618／6488 的已觀測可得日線窗口不完整；2882／1216 沒有保留的日線序列。價格、日曆與 registry 的三份來源檔 SHA 前後一致。

以上是本機資料就緒診斷，不是歷史回填的前瞻訊號，也不是七檔模型績效。沒有以合成資料填入真實 archive，本輪沒有真實到期交易可結算。現有來源缺項及完整公司行動／可比基準資料仍阻擋真實成熟結算。

## 測試與實際命令

- 新增 `tests/test_research_shadow_outcomes.py` 23 案：dry_run 零副作用、重跑、並行、未成熟、缺價、成本修訂、股票／市場／週期不符、回溯／未來 cutoff、歷史重播、內容與欄位完整性、獨立 archive，以及 UTC 時間／現金流；False、0、文字及無時區 cutoff 也不得被默認成現在，零淨報酬與負淨報酬均為非獲利。
- 與短標籤、長標籤、影子模型一起執行：86 passed、10 warnings（`work/v3-shadow-outcomes-reviewed.log`）。
- 此為補入最後非法 cutoff 及零／負報酬案例前的中間測試；最終針對本模組為 23 passed（`work/v3-shadow-outcomes-delivery-targeted.log`），最終完整測試請以 `pytest-v3-outcomes-delivery-*` 日誌為準。結算 archive 內標籤的時間欄位也正規化為 UTC，前端再轉台北時間。
- 先寫測試再實作：初輪因缺新模組而 collection error，保留 `work/v3-shadow-outcomes-red.log`。增加現金流後一項測試誤要求字串 100 而實際合法 Decimal 文字為 100.0，改用獨立數值比較後通過；未修改成本公式或真實資料。
- 完整雙 Python 測試日誌：`work/pytest-v3-outcomes-py312-*.log` 與 `work/pytest-v3-outcomes-py310-*.log`。只以實際結束日誌為準，未結束前不能宣稱通過。命令為隔離 venv `python -m pytest -q -p no:cacheprovider --basetemp=<獨立 work 目錄>`，`INTRADAY_QUOTE_MODE=disabled`、`RUN_MYSQL_INTEGRATION=NO`。

所有測試中可獲利、可成熟的資料均為隔離 fixture，不列為真實績效。沒有新依賴、正式 migration、正式 MySQL 寫入、API 呼叫、模型訓練或發布。

## 還原與後續

原 `research_shadow.py`、`research_total_return.py`、`research_short_labels.py` 備份位於 `work/v3-outcomes-before-20261121-141235/`。還原三檔、移除新增結果服務與其測試即可撤回本增量；尚無真實結果 archive 需遷移或回退。

下一步：將成本／標籤版本寫入訓練及模型契約，建立 retained-input adapter 與有界批次結算，再接入獨立 evaluate 作業；資料缺少時持續如實回報。8125 的唯讀 Fugle 模式維持，正常 MySQL 快取／背景寫入範圍仍待使用者確認；不能擅自解除保護。


## 最終完整回歸結果

Python 3.12.14 與 3.10.11 各 628 passed、51 skipped、10 warnings。51 個為 opt-in MySQL 測試，未對正式 DB 執行；10 個為既有 CheckConstraint.check 棄用警告。前端／API／原模型測試含在完整 pytest 中。最終日誌：

- `work\pytest-v3-outcomes-delivery-py312-81034cbaa4014878832a58f4718024bd.log`
- `work\pytest-v3-outcomes-delivery-py310-c75a5b0522bf48c1bbeb9df3d5a1ec7d.log`
