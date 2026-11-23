# 重大修復與模型資料接線整合驗收（2026-11-23）

## 結論與範圍

本輪承接使用者「修復重大問題後持續完成專案，主要確保資料接通訓練與演算法最佳化」的目標。
以 `main@e82c40cbe2f51e0a3ba4a625c4249c770c8abbc8` 為基準，完成已確認的資料／時序完整性修復，
並補齊2330盤中3／5日的獨立訓練與評估入口、長期126／252交易日的標籤生產入口。
新增流程已由真正的合成SQLite／原始收據資料，走到實際數值fit與不可變模型／評估登錄。

**本輪列明的工程範圍已通過整合驗收；整體Goal仍為IN_PROGRESS。**
本環境沒有使用者Windows的真實研究SQLite與授權來源，因此沒有在該電腦補資料、執行真實行情fit或驗證自然排程。
不以合成QA通過推論真實樣本已合格，也不將新入口誤標成有預測優勢或可正式發布。

## 已關閉的重大工程問題

| 問題 | 影響 | 修復與驗證 |
|---|---|---|
| 推論沿用較早的context時間 | 資料載入／鎖等待後，可能超過5分鐘窗口仍保存回填時間；並發停用可能被漏讀 | 使用新鮮UTC時間、最後寫入前後檢查，治理與預測交易依固定順序鎖定；19個時序／並發案例 |
| 公司行動修訂把日期移出持有窗 | 會遺失「已移出」更正的取得時間，造成歷史label污染或最新查詢錯選舊值 | 保留完整相關修訂證據，納入availability與hash；Composite adapter同步接線 |
| 長期特徵讀入截短日K或未建模持有人事件 | 不完整資料可能產生ready向量 | 消費archive時驗完整同日開收盤範圍、交易日及事件語義；舊特徵版本不進新訓練 |
| 中性公司行動與配息的輸入順序 | 相同經濟事件可能只因排列不同而被誤擋 | 先分類純發行人中性事件，再檢查真正重複持有人事件；正反順序均驗證 |
| 來源指紋漏掉已提交WAL | SQLite主檔未變時，訓練期間來源更正可能漏過檢查 | 同時計算主檔、非空WAL／journal；保留200MB總預算、空sidecar唯讀相容；真正fit期間變更會丟棄候選 |

長期標籤與特徵版本分別提升為
`long-total-return-raw-cash-v2-revision-aware`與
`long-pit-components-v3-verified-evidence`。
舊紀錄保留，不能只改版本文字冒充重新驗證。

新長標籤入口審查另發現並修好恢復邊界：A→B→blocked→恢復A時，
reader必須精確使用最新journal綁定的immutable SHA，不能只看ready狀態後讓可得時間較晚的B搶回結果。
該反例先失敗，再以真實store回歸通過；不是只改測試預期。

## 盤中3／5日：資料到模型已接線

新命令：`run_intraday_research_training`。

輸入直接來自既有M1原始收據、PIT快照與成熟現金觀測，重新核算後才交給六維模型。
日線七維模型與M1種類分開；不接受把歷史研究CSV重新標版當成合格盤中資料。

固定角色依序為training→calibration→validation→test。同台北交易日的訊號分在同一段，
依各段cutoff重建版本，實際label結束、來源可得與觀測時間皆須在cutoff之前，
段間至少5個留存官方TWSE交易日。training與calibration可先訓練，不被尚未成熟的test阻擋。

training最低100列／40日；其餘每段30列／10日。這是工程最低門檻，沒有把同日／持有期重疊樣本當成獨立統計證據。
模型固定為Logistic、報酬Ridge、不利走勢Ridge及Platt；standardizer只由training估計。
評估比較同批raw／calibrated機率與training-frequency baseline的Brier／LogLoss，
以及Ridge與training-mean baseline的RMSE，不自動選模型或搜尋參數。

預設dry-run不建立registry／jobs、不fit。train與evaluate分開；evaluate缺已凍結模型時只會blocked。
相同訓練意圖重跑0fit，專用registry不可覆寫。模型記錄實際訓練完成時刻；
回看評估明標歷史研究，沒有冒充當年已存在的前瞻預測。

合成E2E實際建立288個PIT快照、576筆雙期限成熟觀測，再走過收據驗證、訓練、評估、
來源變動拒絕、真正追加撤回及重跑。這是工程鏈通過，沒有金融績效含義。

## 長期126／252日：缺少的標籤生產入口已補齊

新命令：`build_long_research_labels`，與既有`run_long_research_training`接合。

範圍固定TWSE2330、1000股、126／252交易日；一次1～200個明確訊號日期。
讀取既有價格、官方日曆、公司行動、成交限制及總報酬benchmark，
使用明確已審查的成本profile。缺資料／未成熟／未知成交條件保留blocked或pending，
不自行補價格、交易日、benchmark開盤或來源授權。

新journal與ready label同一交易追加。單一輸出archive綁定一組來源與target契約，
相同證據重跑新增0；來源在批次期間改變則整批rollback。
較晚撤回不能被早期ready覆蓋；恢復精確綁定原label SHA；沒有適用journal的歷史cutoff仍保留合法來源PIT重建。

合成E2E由現版builder產生111個特徵，再保存222個雙期限label與journal，
執行4個Ridge fit、保存2個期限模型，evaluate及重跑0fit。
訓練沒有改寫來源或label檔案，既有最少50筆／30訊號日／3個不重疊窗口門檻維持。

## 最終整合驗證

- 完整Python回歸：**1173 passed、103 skipped、10 warnings，513.14秒，exit0**。
- 103個skip：52項MySQL opt-in、51項Windows PowerShell；未當作通過。10個warning為既有Django棄用警告。
- 新增103項永久回歸案例，包含真實數值fit的合成端到端。
- Node前端：13套market＋12套V3，共25套通過。
- Django系統檢查：0 issues。
- 413個受驗證專案檔案SHA256前後一致；非loopback網路嘗試0。
- 本次環境：Linux、Python3.12.14、Django5.2.18、pytest9.1.1；未冒稱Windows或另一Python版本已驗收。

驗收程式凍結後執行；受驗證專案檔案的雜湊前後一致。上述計數為同一最終快照，
沒有把各分工不同輪次結果相加。QA只使用合成臨時SQLite及空行情金鑰，
MySQL設為未監聽的127.0.0.1:65534；未連接正式資料庫。

主要日誌：`qa-training-final-python.log`、`qa-training-final-frontend.log`、
`qa-training-final-v3-frontend.log`、`qa-training-final-django-check.log`。
機器結果：`qa-training-final-result.json`與JUnit XML；可審查摘要保存於[model-training-integration-20261123.json](evidence/model-training-integration-20261123.json)。
最終QA後只追加本總報告、機器驗收及canonical進度文件，生產碼、測試與模板沒有再修改。
逐項紅綠回歸與契約細節見本節末的專項報告。

## 真實模型狀態：與本輪合成QA分開

| 資料鏈 | 既有真實驗收紀錄 | 本輪完成 | 尚待實際證據 |
|---|---|---|---|
| 日線2330，3／5日 | 先前已實際fit；A合格樣本1110／1106；後續有限C0／C1研究已執行 | 修復共用來源、公司行動與前瞻時序邊界；保留原模型與結果 | Windows目前registry、自然推論與成熟觀測，不能由網站ready推定 |
| 盤中M1，3／5日 | 2026-11-23 12:38:58台北檢查點：真實PIT、合格標籤、可訓練樣本皆0 | 六維訓練／固定評估入口與完整合成E2E | 合法原始分鐘收據、訊號當下快照、成熟結算及足夠分割樣本 |
| 長期126／252日 | 既有紀錄：真實特徵候選blocked，成熟label0 | 新標籤producer／journal接上既有訓練與評估；合成E2E通過 | 目前Windows來源、有效費稅／限制／公司行動／TR端點與足夠PIT及成熟樣本 |

本表真實數字引用既有`V3_PROGRESS.md`檢查點，**不是本輪重新讀取Windows所得的即時數字**。
網站與MySQL能啟動，不能取代上述逐層資格。

已曝光2026年資料不重新標成盲測；本輪不新增對真實2026資料的調參或重評。
原C0／C1維持既定研究觀測契約。新M1與長期比較能衡量固定模型對基準的表現，
但沒有足夠新真實樣本時，不能聲稱演算法已最佳化或具穩定預測優勢。
M1自然推論runtime／Windows排程、真正的前瞻成熟及正式發布仍未由這份報告認證。

## Windows更新與最小唯讀驗收

本輪變更先交付GitHub修復分支／PR，沒有直接合併或改動使用者的Windows checkout。
審查合併後，在原專案根目錄更新並沿用既有唯讀網站模式：

```powershell
git pull --ff-only origin main
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\ops\p6-local.ps1 -Action restart -Port 8125 -IntradayMode fugle -ReadOnlyAcceptance
```

再確認目前模型登錄與M1合格資料：

```powershell
& .\work\v3-qa312-env\Scripts\python.exe manage.py model_registry_status --archive .\work\v3-model-registry.sqlite3
& .\work\v3-qa312-env\Scripts\python.exe manage.py build_intraday_cash_dataset --root .\work --horizon 3
& .\work\v3-qa312-env\Scripts\python.exe manage.py build_intraday_cash_dataset --root .\work --horizon 5
```

模型metadata存在只代表可查到登錄，不能單憑它推定目前資料、自然推論或績效已合格。
M1兩個檢查未指定`--output`，不fit、不寫資料集。以其counts／missing及實際證據判定下一個資料阻擋。

M1切分模板`ops/templates/intraday-split-plan.template.json`尚未凍結；
成本與日期不可任填以通過門檻。完成真實研究plan後才使用新training入口的dry-run。
長期producer沒有`--dry-run`旗標；省略`--execute`就是唯讀預檢。
既有long training同樣省略train／evaluate execute旗標即為預檢。
長期producer需明確來源身份、成本profile、訊號日期與來源cutoff；long training需四個archive路徑及訓練、驗證、評估時間界線。不能在缺少Windows配置時提供虛構的可執行範例。

## 專項報告

- [前瞻時間與治理修復](V3_PROSPECTIVE_TIME_CONTROL_FIX_REPORT_20261123.md)
- [長期輸入完整性修復](V3_LONG_INPUT_INTEGRITY_FIX_REPORT_20261123.md)
- [SQLite訓練來源修復](V3_SQLITE_TRAINING_SOURCE_FIX_REPORT_20261123.md)
- [M1獨立訓練adapter](V3_M1_TRAINING_ADAPTER_REPORT.md)
- [長期標籤producer](V3_LONG_LABEL_PRODUCER_REPORT.md)
