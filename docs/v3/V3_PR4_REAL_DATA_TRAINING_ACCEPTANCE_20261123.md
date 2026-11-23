# PR#4：2330 真實資料接線與模型驗收

驗收彙整：2026-11-23T20:37:33.778348+08:00（台北）。本輪為 Windows 真實資料驗收，修正Git資產換行、測試可攜性及事前／自然觸發的錯誤標示；未改金融計算、訓練演算法、模型或原始收據。

## 版本與執行邊界

已用 git status 確認起點乾淨，git fetch origin main 後，本機 main 與 origin/main 都是 `28164904462d10598e8ef8df7cbf283154b00676`，包含已合併的 [PR#3](https://github.com/Sherlock666-999/p6-integration/pull/3)。不需再 pull；本輪位於獨立分支 `pr4/2330-real-data-acceptance-20261123`，不合併 main。
完整讀取 PR#3 整合報告、最新進度及相關入口原始碼，先對實際命令執行 --help。PR#3 的 Linux 合成QA與本次 Windows 真實 archive、隔離QA分開。

## 六模型實際結果

| 模型 | 真實資料量 | 合格訓練樣本 | 真實fit | 驗證／阻塞 |
|---|---|---|---|---|
| 日線3日 | 日K日期聯集 1428；歷史1183訊號、A資格1148 | 實際訓練695、驗證183、校準40 | 既有C0/C1確已fit且可載入；本輪新增0 | 2025同樣本診斷略優頻率基準；B/C仍0，無新盲測 |
| 日線5日 | 同一日K；歷史1183訊號、A資格1146 | 實際訓練693、驗證181、校準38 | 既有C0/C1確已fit且可載入；本輪新增0 | 同上；不把歷史重建當當時自然預測 |
| M1盤中3日 | 舊分鐘 15951；稽核1、真實PIT0 | 0 | 0 | 原始收據／真實PIT及成熟現金標籤0；來源權限、凍結計畫缺漏 |
| M1盤中5日 | 同上 | 0 | 0 | 同上；未改Guard、allowlist或配額 |
| 長期126日 | 同一原始日線；現版v3特徵0、真實成熟標籤0 | 0 | 0 | 財報／含現金暖機PIT、完整行動／限制／TR基準缺漏 |
| 長期252日 | 同上 | 0 | 0 | 同上；不能以短期absolute標籤代替 |

最新逐筆審計先後執行兩次（官方日線追加前、後），A資格皆1148／1146；合格價量特徵各1159、已核算成熟淨標籤1172／1170。2022～2024未purge的A樣本各703，清除重疊及5官方交易日embargo後為695／693。這些數字不是單一含義，不可混用。
原2026評估集合為168／164筆；目前資料資格審計有206／204筆，但**未把新增列併入原測試集、未重新評分2026、未調參、未聲稱新盲測**。

## 真正進入模型的資料已逐筆核對

重新用 `prepare_real_records(...,execute=False)` 重建原始來源特徵與精確現金標籤、重跑固定時間切分。訓練、驗證、校準三段日期／每列特徵／淨報酬／下檔標籤與原C0的來源audit完全相同，六段皆語義SHA一致；並非只比筆數。
四個已選C0/C1 runtime均通過原registry與artifact SHA／權重格式／有效期間檢查。由於沒有新的合格訓練或校準輸入，不為「有fit」而重複訓練同一資料。新增真實fit **0**、新增模型版本 **0**、既有模型／registry不改。
原始 OHLCV 仍以原來源及真實取得時間保留，當時實際觀測與有證據支持的公開價量歷史重建不混為一談。M1沒有相同歷史可得證明，不能套用日線重建認證。

## 2025 已曝光資料的固定模型診斷

以下重現相同2025驗證樣本，只用凍結權重，不fit、不選參數；**不是新OOS或額外獨立驗證**。RMSE以淨報酬的小數比例計，例如0.028約2.8個百分點。

| 模型 | n | Brier | LogLoss | Ridge淨報酬RMSE | 頻率基準Brier／LL | 訓練均值RMSE |
|---|---:|---:|---:|---:|---|---:|
| 3日 C0 | 183 | 0.249271 | 0.691801 | 0.028039 | 0.249979／0.693206 | 0.028252 |
| 3日 C1 | 183 | 0.249005 | 0.691240 | 0.028042 | 0.249979／0.693206 | 0.028252 |
| 5日 C0 | 181 | 0.247260 | 0.687576 | 0.036639 | 0.250732／0.694627 | 0.036937 |
| 5日 C1 | 181 | 0.247036 | 0.687128 | 0.036640 | 0.250732／0.694627 | 0.036937 |

C1分類點估計略好，但Ridge RMSE稍差於C0，不能稱所有演算法已改善。3日標籤正報酬率45.3552%、平均條件淨標籤報酬-0.2706%；5日48.0663%、+0.0794%。這些是全驗證樣本的條件現金標籤，**不是交易策略勝率、策略收益或可信成交回測**；未建立資金曲線或重疊交易獨立性。
保留的Platt方法回看3／5日Brier為0.264669／0.261051、LL為0.725228／0.718493，較raw差；其校準資料晚於此段驗證期間，僅列既有方法的回看診斷，不能宣稱事前校準驗證。日線仍維持先前已批准raw機率選擇，沒有重開校準搜尋。
本輪不提供新的顯著性或置信百分比；未改變既有獨立前瞻與發布門檻。正式交易優勢仍未證實。

## 真實來源與手動資料鏈

19:31:30台北由既有已核准 `run_public_daily_data` 作業，使用TWSE官方來源一次HTTP200：原始1394列、依原普通股主檔追加1087列至研究價格庫；範圍仍只驗收2330，其他背景資料沿用原作業範圍，不擴展模型。
2330當日收盤2030.00，bar完成13:30，first_seen_at／available_at都是真正19:31:30，原始response SHA為 `bcb1628a44da67ab8e9cc53c83c2697f7c15fcb612a753e63af943ae055d252a`。沒有倒填或拿新資料回寫過去預測。
當前已知最近21官方交易日，21／21都有原始行情，價格衝突0（主來源2日、既有官方raw補歷史20日，重疊不重算）。這是**20:00前輸入覆蓋檢查**，未提前保存20:00快照或推論。

| 2330原始來源 | 日K版本列數 | bar起訖（UTC） | 本系統真正取得區間（UTC） |
|---|---:|---|---|
| FugleHistoricalProvider | 1108 | 2021-01-04T01:00:00.000000+00:00 ～ 2026-11-20T01:00:00.000000+00:00 | 2026-11-21T18:02:38.876312+00:00 ～ 2026-11-22T09:11:53.190767+00:00 |
| TWSEOfficialDailyOpenData | 2 | 2026-11-19T16:00:00.000000+00:00 ～ 2026-11-22T16:00:00.000000+00:00 | 2026-11-21T12:56:25.749565+00:00 ～ 2026-11-23T11:31:30.579740+00:00 |
| TWSE_MI_INDEX_ALLBUT0999 | 1182 | 2022-01-03T01:00:00.000000+00:00 ～ 2026-11-20T01:00:00.000000+00:00 | 2026-11-22T10:46:11.000000+00:00 ～ 2026-11-22T12:58:40.000000+00:00 |
| cached-daily:FugleHistoricalProvider | 240 | 2025-11-21T01:00:00.000000+00:00 ～ 2026-11-19T01:00:00.000000+00:00 | 2026-11-20T02:46:00.761779+00:00 ～ 2026-11-20T02:46:00.761779+00:00 |

原始來源庫與價格庫因合法追加而SHA改變，不宣稱全庫位元不變；registry、既有研究結果與原始來源檔未被覆寫。研究SQLite允許的append與正式MySQL寫入分開。

## 自然排程的具體阻塞

9個owned Windows任務定義SHA前後一致，未註冊／修改／刪除。TWSE同步每日18:00起每15分鐘、20:00研究預測的定義已在機器上存在且Enabled，Schedule服務運作中；不能從LastResult=0推論今天有資料。
現場觀察BatteryStatus=1（電池放電），官方同步與研究預測任務皆 `DisallowStartIfOnBatteries=true`、`StopIfGoingOnBatteries=true`，構成明確的未滿足啟動條件。19:30機會點後LastRunTime仍為11/22，未宣稱自然執行。
本輪官方日線同步是**手動既有入口**，不是自然觸發。沒有為驗收偷偷解除電池限制；接上AC後才能在保留現設定下觀察既定任務。20:00自然預測及之後3／5日成熟結果仍須另外取得真實證據，不能用QA替代。

## M1及長期預檢細節

既有evaluate／retrain也實際執行純dry-run：19:45時evaluate為no_inputs（當時事前預測0）；retrain兩期限缺missing_features_archive與missing_labels_archive，fit0。20:00真實推論後再預檢：feature_signals=1、prediction_records=4；四筆預測全部pending_maturity、缺holding_period_not_matured_at_cutoff。獨立model-free觀測的兩期限另缺observed_cost_profile_not_configured，不把這個設定缺漏與未成熟混為一談；月度retrain此時只剩missing_labels_archive。
此月度入口讀的是前瞻exact-cash archive，不是歷史A研究的獨立重建庫；不能為求fit把歷史A資料改名搬入或混用target。它尚未由本輪證明能持續重訓C0/C1，也沒有自動把新候選替換既有模型。21:00逐筆target評估、獨立觀測的明確費稅／target設定與每月候選作業仍待合格真實成熟資料驗收，沒有擅自改Windows工作參數。

M1 `build_intraday_cash_dataset --root work --horizon 3/5`實際各exit0、blocked_data、eligible_examples=0。`run_intraday_research_training --dry-run`使用隨PR#3交付的未凍結模板，因null成本／日期placeholder（5日亦需正確期限）fail closed、exit1，列BLOCKED_PLAN_NOT_FROZEN，不捏造切分日期。資料本身也不夠，沒有進入fit。
舊15951根於11/23 10:37才進研究庫，10:30可用0；原始HTTP收據未綁定，不以快取SHA認證。分鐘端點未在Guard允許範圍，未探測外部分鐘API、未預約其配額。
長期producer使用真實保留來源、2330、2022-01-03訊號、126／252日、原核定費稅profile唯讀預檢，兩筆都blocked於total_return_benchmark_missing。真實TR endpoint證據目前只有2025-03-04一日，非2022持有窗。新標籤沒有寫入。
`build_long_research_features`現版v3對保留11/20 20:00截點回傳缺公司行動完整覆蓋與價量日曆窗口；庫內只有兩個舊特徵版本，不把舊版改名繞過。`run_long_research_training`預檢126／252可用訓練與評估皆0、fit0，維持原最低樣本與不重疊窗口門檻。

## 真實20:00推論驗收

實際20:00之後由既有入口執行：新增1筆真實日線PIT快照、4筆C0/C1×3/5事前研究預測；模式=manual_existing_approved_job。來源截至2026-11-23T11:31:30.579740+00:00，快照建立2026-11-23T12:00:51.629208+00:00；四筆推論皆在真實20:00～20:05視窗。同參數重跑沿用原結果、快照及預測新增皆0；本輪fit仍0、模型新增0。原始SHA與model/target綁定已核對，metrics=null、成熟結果0。這是新前瞻觀測，與已曝光2026歷史評估分開；不是新盲測績效或正式買進建議。機器證據work/pr4-2000-acceptance.json。Windows自然任務仍因電池條件未獲驗證，不把手動執行稱自然觸發。

因此本輪已實證「官方真實資料→合格當日特徵→已凍結真實模型→事前預測持久化」，尚未實證「成熟結果→新一輪持續重訓→統計增益」。這兩件事不合併成一個通過宣告。

## 實際QA與安全

首輪完整回歸：3.12為1222 passed／52 skipped／2 failed，3.10為1221 passed／52 skipped／3 failed，日誌保留。已逐一查明並最小修復：
1. Windows的core.autocrlf=true將v3-status.js轉CRLF，工作檔SHA a7d47b98ba5365ac與模板／Git blob的278ee048d304bfa0不一致。新增.gitattributes只固定第一方JS/CSS為LF；初次正規化時三個資產逐位元驗證與原Git blob相同，僅一檔需換行轉換，不改使用者全域Git設定。其後另做第4項分類文字修正並同步模板新SHA 3e9671b70182cf2d，首頁版型不變。
2. 真實symlink建立遇WinError1314。只在Windows且此特定缺權限錯誤時標示skip，其他錯誤仍拋出；Linux仍執行真symlink，Windows相對路徑alias案例仍完整驗證，不啟用Developer Mode或更改權限。
3. 初步Barrier修正後，第二輪仍暴露時鐘相依：並發cutoff只比剛讀取的壁鐘晚1微秒，在粗時鐘下可能仍屬未來；合成訓練命令又將valid_from固定為當日20:00，測試過20:00後自然被模型生命期規則正確拒絕。最終只在測試中固定合成時鐘、將兩並發cutoff置於時計之前、用Barrier控制保存邊界並完整收集兩worker例外；訓練fixture時鐘固定19:59。唯一一筆保存、禁止重fit及所有金融斷言不變，產品的未來時間／生命期拒絕規則未放寬。
4. 真實手動推論入庫後，8125兩期限API竟以prospective_shadow數量輸出first_natural_prediction_status=OBSERVED，UI亦稱自然事前觀測。新增反例先紅，再修正只讀reader與文字：新增first_prospective_prediction_status／first_prospective_mature_result_status；保留legacy自然欄位但沒有獨立排程證據時仍PENDING_OBSERVATION，明列natural_trigger_provenance=not_recorded_in_prediction_archive。UI改為事前研究觀測、觸發方式未驗證，不把手動推論稱自然任務。沒有改四筆預測原件或其mode。實站修復前後JSON在work/pr4-live-trigger-before.json及after.json。
最終修正針對性雙環境各32 passed／1明示skip，原資料接線針對性56 passed保留。只增加1個直接重現錯誤自然分類的永久案例，不以無關案例灌高通過數。第二輪失敗仍保留：3.12為1221 passed／53 skipped／2 failed，3.10為1222 passed／53 skipped／1 failed。

先針對性56 passed／10 warnings，再執行本次完整Windows回歸：

| 環境 | pytest | 時間 | Django check |
|---|---|---|---|
| Python 310 | 1224 passed／53 skipped／10 warnings | 920.19秒 | 0 issues／exit0 |
| Python 312 | 1224 passed／53 skipped／10 warnings | 943.98秒 | 0 issues／exit0 |

53項skip包含52項需顯式啟用的拋棄式MySQL整合測試，以及1項缺權限的Windows真symlink案例；都未當作通過。10項既有CheckConstraint棄用警告保留。QA只用空行情憑證、外網封鎖、127.0.0.1:65534及唯一work basetemp；合成fit不計入真實fit。
Node語法檢查、market 13套及V3 12套回歸通過。最初針對性命令曾引用一個不存在的測試檔，exit4；檢查實際檔名後更正，原日誌保留，沒有改測試預期。
正式MySQL native read_only=1，29表聚合筆數前後相同；沒有migration、資料更新或權限變動。Fugle Guard／allowlist、Windows排程及API Key未改；不輸出任何憑證。
8125修復前後GET皆HTTP200。先以stop-plan核對兩個網站程序歸屬（無新聞worker），保留既有啟動記錄與日誌後，使用p6-local restart／ReadOnlyAcceptance／fugle更新已驗證歸屬的服務；沒有停止不明程序、遷移或改排程。重開後新PID13468，真實FugleRestProvider於20:19:25重新成功取得2030.00，交易日11/23、最後成交13:30、closed，非fixture備援。兩期限各2筆事前紀錄仍在，自然狀態改為PENDING_OBSERVATION；沒有新增瀏覽器視覺驗收。重啟日誌ready與實際API結果為證，服務啟動會話可能持續附屬運行，不以其退出碼證明結果。

## 重現與檔案

CLI完整參數、stdout／stderr及資料品質明細留在本機work；原始TEJ、模型JSON與逐筆研究資料不提交GitHub。
- 本機真實預檢：`work/pr4_real_preflight.py`（純dry-run／讀取，會保留未凍結M1模板的拒絕紀錄）。
- 逐筆資格：`work/v3_2330_qualification_audit.py after --stage full`，產生新時間戳目錄，不覆寫舊紀錄。
- 固定資料重現：`work/pr4_verify_retained_cohorts.py <本輪summary.json>`，只比較2026以前樣本及固定權重診斷，fit0。
- 本次原始log：`work/pr4-target-312-r2.log`、`pr4-final-target-310.log`、`pr4-final-target-312.log`、`pr4-full-310-r3.log`、`pr4-full-312-r3.log`、`pr4-official-daily-execute.log`、`pr4-2000-first.log`／repeat.log、`pr4-long-feature-preflight.log`、`pr4-real-preflight-20261123T112505/`；初輪與第二輪失敗日誌亦保留。
所有自有Python入口均有「# 主程式」。提交包含.gitattributes、只讀observation_status、JS分類文字／模板cache SHA、對應回歸及本報告／聚合證據／進度文件；沒有金融計算或訓練演算法修改、私有研究原件、.env或模型權重。以獨立PR供審查，不自行合併。回退只需反向還原本PR來源修改並沿用唯讀啟動；保留新事前快照與預測，不回滾或刪除研究資料庫、模型。

## 下一輪最值得投入的三項

1. 接上AC，沿既有20:00／21:00工作確認自然執行與逐筆target成熟結算，再核定獨立model-free觀測的費稅／target設定，完成月度重訓資料鏈；不把本次手動4筆推論宣稱自然驗收。
2. M1先取得最小來源範圍／研究保存許可，再保留訊號前的真實分鐘原件、暖機及快照，明確凍結獨立研究plan，累積合格成熟樣本後才fit。
3. 長期優先補能通過v3契約的PIT基本面／完整公司行動及對齊的TR起訖，沿既有producer核算，不重抓已具備的日K或降低標準。

原V3 Goal仍IN_PROGRESS；本階段明確結果為：日線已接通真實訓練且本輪證據重現、當前21日輸入恢復；M1與長期依真實缺口保持blocked；發布關閉。
