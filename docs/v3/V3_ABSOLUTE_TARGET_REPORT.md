# 獨立絕對淨報酬標籤與真實資料窗口查核

日期：2026-11-22，Asia/Taipei。此項依使用者允許新增版本化 absolute_net_return 的指令實作，不改寫原本超額報酬研究目標。

## 實際修改

- `market/services/research_absolute_labels.py`：新增 `build_absolute_net_return_label`、`absolute_cash_target_contract`、`validate_absolute_cash_target`、`build_absolute_realized_inputs`。
- `research_total_return.py`：共用既有現金、公司行動、費稅與風險路徑；只有明確的新短期版本可不使用市場基準。
- `research_settlement_inputs.py`：原讀取器預設仍為原目標。新增明確的 absolute 分支，只讀股票、日曆、公司行動與交易限制；不得把使用者提供的基準靜默丟掉。
- `tests/test_research_absolute_labels.py`：18 個隔離案例，涵蓋 3／5 日、完整舊結果雜湊、原版仍要求基準、新版仍拒絕未知限制／鎖死漲跌停／缺行動／無量／未成熟，以及兩契約互斥。

| 項目 | 原版 | 新增版本 |
|---|---|---|
| label_version | short-total-return-raw-cash-v2 | short-absolute-net-return-raw-cash-v1 |
| target schema | exact-cash-target-v1 | exact-absolute-cash-target-v1 |
| 含息基準 | 必須，仍計算超額報酬 | 不使用；相關結果為 null |
| 股票現金流／費稅 | 原規則 | 相同原規則 |
| 未知行動／交易限制 | 阻擋 | 同樣阻擋 |
| 正式發布 | 關閉 | 關閉 |

淨報酬 =（賣出扣費稅後現金＋持有期間股息權益－買進含費現金）／買進含費現金。分配依原契約採除息日取得的稅前現金權益，不再投資；未模擬個人稅、實際到帳前再投資或券商保證成交。風險仍包含日低點財富下界與終端淨報酬。所有 Decimal 精度及成本計算沿用既有核心。

新結果保留相容的 `net_total_return`，另明確給 `absolute_net_return`、`target_kind`；`benchmark_total_return` 及 `net_excess_vs_frictionless_total_return_index` 為 null，沒有補零。新目標有獨立 schema、label_version 與輸入雜湊標記。舊目標驗證器拒絕新契約，新目標驗證器也拒絕舊契約。

## 真實資料實跑

`work/v3_absolute_retained_probe.py` 使用既有真實 Fugle 歷史日 K 與研究收據，不連網、不寫任何 archive、不碰 MySQL。

| 股票 | 訊號 | 期限 | 持有期真實股價列數 | 新目標結果 |
|---|---|---|---:|---|
| TWSE 2330 | 2025-03-03 20:00 | 3 日 | 3 | blocked_data |
| TWSE 2330 | 同上 | 5 日 | 5 | blocked_data |
| TPEX 6488 | 同上 | 3 日 | 3 | blocked_data |
| TPEX 6488 | 同上 | 5 日 | 5 | blocked_data |

四窗均不再讀取或要求基準，但仍缺進出場限制與完整公司行動 coverage。原時點特徵另被當時可得日曆／21 日暖機等證據阻擋。費率使用明示的 coverage 診斷情境，**不是已認證可供訓練的歷史券商成本**。

證據：`work/v3-absolute-retained-probe-20261122.json`。四窗的 adapter 結果為 blocked_data；這是診斷窗口，不是新增四筆已保存 blocked 標籤。新增正式標籤 0、PIT 特徵 0、訓練 0、獨立 OOS 0，既有 SQLite 雜湊全部相同。

## 相容性與使用界線

原 3／5 日隔離案例在修改前保存完整結果雜湊，修改後逐一相同；並非只比對四捨五入後報酬。原超額目標、原模型、原負報酬結果沒有重寫。

目前交付的是純核算核心與唯讀來源 adapter。舊 `ResearchObservedLabelStore`、dataset／model 驗證器仍只接受原目標，**沒有把新目標偷偷接入舊 archive、舊模型或既有再訓練排程**。新目標若要正式進入研究訓練，須另接獨立 archive／dataset schema／模型驗證分派，並保留獨立 OOS；目前真實合格特徵與完整核算皆為零，不能以新契約掩蓋缺口。

回退：先停用相關研究排程；新模組與新測試可移除，兩個共用檔新增分支可依變更清單回退。沒有 migration、正式資料修改或既有研究結果重算；既有超額目標預設呼叫不變。

測試原始紀錄保留於 `work/v3-absolute-*.log`。初次誤用不存在的測試檔、預設 Temp 權限失敗及字串金額格式斷言失敗均保留；已改用實際測試檔、專用 work basetemp，並以 Decimal 數值驗證精確現金，沒有為配合測試修改成本輸出。
