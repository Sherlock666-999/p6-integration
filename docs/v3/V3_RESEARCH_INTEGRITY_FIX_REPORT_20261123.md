# 研究資料完整性修復驗收紀錄（2026-11-23）

## 範圍與基準

基準為 `main@1b5d6b8816ef5faa768e1eb5072719e0fb7b11c8`。
本輪依會錯誤接受資料、低估風險或污染研究樣本的影響，優先修復三項已重現的高嚴重度缺陷。
這是程式與隔離研究流程修復；真實交易績效、正式推薦資格與自然排程驗收不由本報告認證。

## 1. 進場後缺分鐘資料仍可得到有效M1標籤

**原問題：**現金標籤只要求進場日有13:30末根，卻以剩餘分鐘的最低價計算進場後最大不利走勢。
缺少中途低點時，仍會輸出 `ready_research_label`。

**修補前實際重現：**同一合成案例保留11:00、low=40時，`max_adverse_wealth_bound`約為−60.0571%；僅移除此分鐘、日日K低點仍為40時，舊版仍ready，數值卻約為−1.1414%。這些數值來自合成工程測試，並非2330真實績效。

**修補：**選定原契約允許的條件式入場分鐘後，要求至13:24及13:30的應有分鐘資料完整。缺段回傳 `blocked_data / post_entry_minute_coverage_incomplete`，收益、勝負與風險數值保持空值。13:25～13:29既有集合競價排除規則與兩分鐘內第一根已提供有量分鐘的入場選擇保持原契約。

此條件只收緊現金標籤的進場後風險窗口；未把PIT特徵原本允許的稀疏觀測改成完整全日門檻。

## 2. 結算收據可接受矛盾市場或資產識別

**原問題：**結算使用的 `IntradayMinuteReceipt.candles()`只沿用parser的symbol/timeframe驗證。合法2330收據加入 `exchange=TPEX`、`market=OTC`或`type=INDEX`後，舊版仍可產生ready標籤。

**修補：**entry與exit共用的收據入口，拒絕已提供但與TWSE／TSE／EQUITY矛盾的metadata。與既有原始收據lineage規則一致。歷史回應省略這些可選欄位時，仍以原固定來源URL、symbol及timeframe條件驗證。

沒有呼叫新來源、變更Fugle允許清單或放寬原始收據SHA檢查。

## 3. 日曆或來源撤回後，舊日線結果仍可被當成有效樣本

**原問題：**日曆修訂將原訊號日改為休市後，`build_realized_inputs()`回傳 `label_options=None`，評估器直接跳過。當次報告雖顯示blocked，持久層仍保留舊ready為有效最新版本；合成資料集樣本數仍為1。

此外，原全歷史證據key去重會讓「A→撤回B→恢復A」取回第一次A，留下B作為最新狀態。僅按計算時間選取的查閱端，也可能讓晚算的舊cutoff蓋過較新撤回。

**修補：**

- 對既有範圍內樣本／結果追加明確撤回版本，清除收益、勝負與可評分資格；原始紀錄保留。
- 缺少既有樣本時不建立假觀測；dry-run不寫入。
- 只重用目前有效且證據相同的版本；證據恢復時追加恢復紀錄。
- 在SQLite交易內分配追加序號，處理相同時間戳與兩個工人反向完成的情形。
- 初始資料集、預測資料集、前瞻監控與觀察室一致按 `(as_of, computed_at, revision)` 選有效最新版本。Weekly既有snapshot排序也經核對。
- 舊紀錄缺少revision時視為0，原觀測／結算key作為其證據key。SQL schema與舊紀錄SHA均不改寫。

隔離案例確認樣本數可依真實證據狀態形成1→0→1，撤回期間不會被記成零報酬或虧損。

## 測試與獨立審查

### 環境

Linux、Python3.12.14、Django5.2.18、pytest9.1.1、mysqlclient2.3.0、Native Connector/C3.3.17、Node24.22.3。
使用專案固定Python依賴；原生client只供driver載入，沒有啟動或連接正式MySQL。
QA使用不存在的單元測試資料庫名稱、127.0.0.1:65534、空行情金鑰、關閉MySQL opt-in，並由repo外的Python audit hook阻擋非loopback DNS與socket（含子程序）。

### 已取得的結果

- 舊版加上新M1缺陷回歸：9 failed，分別重現6個entry／exit識別錯誤與3個進場後缺段案例。
- 舊版加上日曆撤回回歸：1 failed；實際 `labels_inserted=0`，應追加2個期限的撤回。
- 修補後日線相關6檔：88 passed，10項既有Django棄用warnings，非loopback網路嘗試0。
- Django `manage.py check`：0 issues。
- Node前端：13 suites通過；V3狀態：12 suites通過。
- 最終完整Python回歸：1070 passed、103 skipped、10項既有Django棄用warnings，78.61秒，exit0。
- 103項略過分為52項MySQL opt-in與51項Windows PowerShell；沒有將略過算作通過。
- 最終完整回歸與Django check的非loopback網路嘗試皆為0；回歸前後378個程式／測試／必要來源檔的SHA256完全一致。

本輪新增23個參數化後的測試案例；同一組五個新增案例所在測試檔，原版收集74項、修補版收集97項。另修正一個既有收據刪除測試：改刪該樣本PIT快照確實引用的收據，避免依賴Linux檔案列舉順序；測試意圖仍為缺原始證據必須拒絕。

獨立審查另以實際函式檢查三個盤中訊號時刻、允許的延遲、UTC／台北時區、已知零量／未知量，以及舊cutoff晚完成、空cohort與恢復版本，未發現阻擋交付的缺陷。這些額外probe不計入pytest通過數。

### 中間失敗紀錄

初輪日線測試53 passed／1 failed暴露反向完成的並行去重問題，已加入明確回歸並修復。
M1首輪47 passed／2 failed：一項是上述原版也失敗的檔案列舉順序；另一項發生於平行修改來源期間，週報指紋正確變更。最終回歸固定來源後重新驗證。
首次整套1069 passed／1 failed／103 skipped，失敗原因為隔離來源快照少了repository既有的 `.env.production.example`；已補回原檔，未更改正式設定或測試斷言，完整重跑另記最終結果。

14個程式／測試變更檔的SHA256 manifest指紋：
`44563e3bbcd65320c533288a8f75b177b5f52f9ac96a4d98fa2987b4bd67fd02`。
不含本報告；最後回歸前後已核對來源無變化。

可重跑的測試入口（先使用隔離測試環境並停用正式MySQL opt-in）：

```text
python -m pytest -q
python manage.py check
node tests/frontend_regressions.cjs
node tests/v3_frontend_regressions.cjs
```

## 合併與套用範圍

修補以獨立分支及PR交付，由使用者依既有流程審核合併。

- 日線結果在既有、有界的evaluate cohort下一次被處理時，追加撤回或恢復；本輪沒有自動擴大歷史掃描期間。
- M1計算碼包含於既有 `calculation_fingerprint()`。舊版保存結果需明確重新觀測才取得新計算版本，不會自動覆寫歷史證據。
- 本輪沒有操作使用者正式MySQL、研究archive、Windows服務或排程，沒有來源請求、真實模型fit或發布。
- Windows PowerShell與MySQL opt-in整合須在相應隔離環境另行驗收；Linux結果不能當作使用者電腦已部署完成。
- `research_only`、`servable=false`、來源授權及正式推薦門檻持續由原有guard約束。
