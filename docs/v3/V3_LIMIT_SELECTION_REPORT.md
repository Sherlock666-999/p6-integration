# V3 條件式限價效用選擇與重現驗收

2026-11-20（台北）。狀態：RESEARCH_ONLY；未發布到 8125。此報告接續 V3_LIMIT_ORDER_COMPARISON_REPORT.md，補上當時尚未實作的研究效用選價與模型登錄。

## 固定規則與時序

執行前記錄於 `V3_LIMIT_SELECTION_PROTOCOL.md`：分位數候選只用標籤早於 2026-04-01 的資料；選擇器用 2026-04-01 起、標籤早於 2026-07-23 的資料；較晚訊號自 2026-07-23 驗證。切點當日才成熟的標籤排除。該驗證期間已在先前研究中觀察，明確標示 reused period，**不是未看過的 final holdout**。

條件為個股與當時已知 ATR 區間寬度／前收是否達 1.5%。候選為 ATR 上緣、固定折價 .5%、早期訓練的低點分位數。以同股同狀態估計假設成交頻率、成交後平均淨報酬及每訊號風險；缺完整條件樣本才退回同股全部狀態，不因完整群組表現不好而換組。

`U = E(每訊號成本後淨報酬) − 0.5 × E(每訊號下行幅度界限)`

未成交保留現金 0，未知結果用 null；風險使用全日低點相對假設買價的保守界限。至少 30 個訊號日期、10 次假設成交及完整結果，10 個條件觀測的移動區塊、500 次、seed=20261120。效用抽樣區間下限需嚴格高於 0。依下限、平均效用、名稱固定排序，否則等待。這些是事前固定的研究門檻，不是經證明的最優參數。

## 實際結果

沿用本機 25 檔未調整日 K，資料 SHA：

`0e1a58d335440dd859a6901ae45eb5ddcbafdd16d9684dac2ef93d4ba5df7577`

選擇器訓練 1,859 筆，訊號自 2026-04-01，最晚成熟標籤 2026-07-22。共 25 檔、63 個條件／回退群組、189 個候選統計：151 個效用區間下限未高於零、38 個完整樣本／假設成交數不足，**沒有候選合格**。

較晚的 1,837 筆訊號全部輸出等待：選出候選 0、假設成交 0、實際券商成交 0；等待現金基準報酬 0。沒有成交後收益、勝率或進場機率可報告。這不能解讀為獲利模型、避險能力或成功預測續跌，只代表固定門檻拒絕下單。未依結果降低門檻重跑。

嚴格模式也不發布預測：目前歷史行情仍缺實際 available_at、官方逐日價格限制、停牌與公司行動。明確允許未知條件的情境不是可執行性驗證。

## 可重現性與登錄

模型 SHA：`fc90d760716090db8f8f1dfa82c82e68920ddf192d27d5a558be6cc483d111b8`。

`research_limit_selection.py` 的決策函式不接受目標日結果。已測試修改較晚收益及低點：凍結模型與先前選擇不變，事後績效會變。另測模型 JSON 重載、雜湊損毀、條件回退、非法價位、股別／時間、非整型成交指標與不一致成本／下行標籤。

實際 `validate_limit_order_model --recompute` 從保存 JSON 重新訓練、重播全部 1,837 筆：模型 SHA、決策及摘要均一致。此驗證證明重現性，沒有證明歷史資料當時可得或策略可獲利。

模型已保存至獨立 `work/v3-model-registry.sqlite3`：model_id=`conditional-limit-utility`、version=`20261120-r1`、horizon=1、kind=`limit_selector_json`。首次新增 1 筆，重跑新增 0。原 12 份日線 fold 模型與 2 份評估報告保留。不同模型種類各有載入方法，不能把日線 fold、限價選擇器或報告相互冒充。

由登錄庫重載後，對 25 檔各重播一筆保存輸入，全部與原決策一致。包含 2330、2881、2603、2618 與上櫃 4102 等；此資料集沒有 1216／2882 的可用日線系列，未冒稱全市場驗收。模型固定 research_only、servable=false，進場信心待驗證，真實成交機率 null。

## 指令

```powershell
.\work\v3-qa-env\Scripts\python.exe manage.py backtest_limit_order_model `
  --cutoff 2026-04-01 --selection-cutoff 2026-07-23 `
  --cost-version ordinary-wholefee-selection-v1 `
  --valid-from 2025-01-01 --valid-through 2026-12-31 `
  --commission-rate 0.001425 --discount-tenths 10 --minimum-fee 20 `
  --sell-tax-rate 0.003 --slippage-bps 0 `
  --source-reference 'Explicit ordinary-stock research scenario; historical broker contract unverified' `
  --allow-unverified-constraints --include-samples

.\work\v3-qa-env\Scripts\python.exe manage.py validate_limit_order_model `
  --report work/v3-selector-scenario-88a371d6088e4c8db35c807014ab04b9.json --recompute

.\work\v3-qa-env\Scripts\python.exe manage.py register_limit_selector `
  --archive work/v3-model-registry.sqlite3 `
  --report work/v3-selector-scenario-88a371d6088e4c8db35c807014ab04b9.json `
  --model-id conditional-limit-utility --run-version 20261120-r1 --execute
```

拿掉 allow-unverified-constraints 執行嚴格模式。register 預設乾跑；乾跑與寫入前都重算模型及決策。execute 僅寫獨立研究 SQLite，不接正式 MySQL 或發布 API。

## 檔案及實際檢查

- 程式：`research_limit_selection.py`；調整 `research_limit_comparison.py` 支援選股當時特徵及 JSON 金額字串重現、`research_registry.py` 支援限價模型種類；三個管理命令 backtest_limit_order_model／validate_limit_order_model／register_limit_selector。
- 測試：`tests/test_research_limit_selection.py`、`test_research_limit_comparison.py` 及既有 registry 回歸。
- 全套 **385 passed、51 skipped、10 warnings，13.07 秒**；日誌 `work/pytest-v3-selection-final-c49a4319ab934da98168177aba9bfcd4.log`。51 項為需一次性 MySQL 的 opt-in 測試，未對正式庫執行。
- 完整情境 `work/v3-selector-scenario-88a371d6088e4c8db35c807014ab04b9.json`；嚴格版同識別字首 strict。
- 最終重現 `work/v3-selector-final-reload-d703e812b8e74657849516d880f0f63a.json`。
- 登錄 `work/v3-selector-register-bf556bf5a72b46bab2855af8f9cf563f.log`；25 檔重載 `work/v3-selector-loaded-ad1f39d1d0ac45ac9c6558ac4e311ad2.log`。
- 可攜模型 JSON：`work/v3-registered-limit-selector-20261120-r1.json`。只含可審查 JSON 參數，沒有 pickle、密鑰或實盤帳戶資料。

## 未完成與下一步

這是簡單條件式經驗效用基準，尚無經校準的成交機率、委託簿／分鐘執行、資金與等待機會成本、全市場跨期穩定性、封存 holdout 或 PIT。實際選候選的程式分支僅在隔離測試驗證；真實資料結果全部等待。原網站報價、新聞與首頁未更動，8125 未部署本模型。

V3 整體未完成。後續仍需新聞／基本面研究資料整併、長期模型工程、前瞻影子推論與發布治理；正式資料庫或外部排程變更仍遵守確認關卡。
