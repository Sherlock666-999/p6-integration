# V3 長期報酬、公司行動與 Ridge 基準核心驗收

2026-11-20（台北）。狀態：工程 IN_PROGRESS／真實長期訓練 BLOCKED_DATA。未修改現有 holdings API、首頁、行情、正式 MySQL 或部署 8125。

## 已完成工程

1. `research_corporate_actions.py`：不可覆寫的公司行動、修訂與完整性證明。支援現金股利、純拆併、現金減資及明確複合事件。沒有事件列不等於期間完整；完整證明不能涵蓋尚未發生的未來日期。更正移動除權息日會移除舊日期，後來撤銷區間完整性會使查詢不完整。
2. `research_total_return.py`：126／252 交易日兩種固定持有期，raw OHLC＋公司行動＋明確總報酬指數。股利加到舊股權益、拆股改股數，避免調整價再加股利。採 Decimal precision=34，買賣各用單一成本核心，可處理拆股後股數增加。現金不再投資及個人稅務未建模，口徑詳見 V3_LONG_MODEL_PROTOCOL.md。
3. `research_long_labels.py`：保存完整研究標籤、來源輸入 SHA、標籤版本、可用時間、首次計算時間與 checksum；重跑去重，衝突拒絕，未成熟標籤不進入時點查詢。
4. `research_long_horizon.py`：長期、分產業的 Ridge 基準與較晚期間評估核心，按標籤成熟時間 purging，加七曆日操作緩衝；只用訓練資料縮放。成本／標籤政策分離，保留零超額及訓練平均基準。金融資料不套製造業淨利率。下行殘差僅未校準代理，無獲利機率或正式推薦。

核心以三段不重疊時間窗口作最低研究門檻，避免把同日多家公司灌成長年期證據。此門檻不是統計顯著性，也沒有補足長期條件分位數、產業特定基本面、總報酬來源或真正樣本外績效。

## 目前資料的實際結果

新增 `archive_research_daily_cache`，只讀已保存日 K，沒有觸發供應商、控制表寫入或 MySQL 更新。2026-11-20 10:46:00 台北將 **26 檔、6,239 根**已完成日 K 保存至獨立 `work/v3-cached-price-observations.sqlite3`，10:46:03 重跑新增 0。

來源標示 `cached-daily:FugleHistoricalProvider`，與未來直接下載來源隔離。first_seen_at／available_at 是本次實際研究取得時間，**沒有把舊價回填成當年已知版本**。這也沒有替換舊 P2/P3 的 25 檔凍結研究資料或報告。內容恢復 A→B→A 保留修訂鏈，提交時檢查先前版本，避免競爭覆寫。

`audit_long_horizon_data` 對實際研究庫得到：

| 項目 | 126 日 | 252 日 |
| --- | ---: | ---: |
| 名目完整價格路徑，含 60 日前置觀察 | 1,277 | 0 |
| 名目不重疊持有時間窗口 | 1 | 0 |
| 決策當時已有研究價格版本的特徵窗口 | 0 | 0 |
| 真實訓練模型 | 0 | 0 |
| 真實長期回測結果 | 無 | 無 |

日 K 日期範圍 2025-10-14 至 2026-11-19，觀察日期聯集 267 日；這個聯集不是已核實的官方交易日曆。名目路徑不是可交易總報酬標籤，更不是 1,277 個獨立樣本。

財報研究庫仍只有 9 個派生欄位觀測，正式公告時間全為未知；首次研究取得為 2026-11-19 13:42:27 UTC，不能拿來配夏秋歷史訊號。現有股利快照（company_fundamentals.py 的 `_dividend_metric`）僅年度金額、擬議進度及出表日期，沒有完整除權息／拆併生效日，未偽造成公司行動事件。

已建立獨立 `work/v3-corporate-actions.sqlite3`、`work/v3-long-labels.sqlite3` schema，實際行動、完整證明及長期標籤均為 **0**。26 檔公司行動 coverage 全缺。總報酬基準來源適配器與完整 PIT 特徵組裝也尚未完成；這些既有資料缺項與工程缺項均在稽核報告列出。

## 隔離測試與實際驗收分開

總報酬單元測試以帶來源／時間的隔離樣本驗證：現金股利後下跌不變成假損失，拆股後價格減半不變成虧損，同日現金與拆股使用舊股數，除息日才進場不拿原股東股利。另測費用、TWD／總報酬基準、調整價拒絕、入出場量不足／鎖價／停牌、零碎股及不可建模事件、未知／未成熟資料、完整性撤回、修訂移日、checksum 與無關未來資料不影響已成熟標籤。

Ridge 核心僅使用**合成隔離資料**測試兩個期限、金融遮罩、訓練縮放、標籤成熟與 embargo、成本版本、重複列及 JSON 重載。這些合成資料沒有寫入真實研究檔案，也沒有把其 MAE、模型權重或收益當真實歷史結果交付。

全套 **425 passed、51 skipped、10 warnings，15.29 秒**。最終日誌 `work/pytest-v3-long-complete-0e38a0fac29049f0ace815fe3d88ae97.log`。51 項需一次性 MySQL 的 opt-in 測試未執行，未對正式庫建立測試 DB。另驗證極端標籤導致非有限誤差時明確拒絕，不輸出 Infinity 績效。

## 指令與產物

```powershell
.\work\v3-qa-env\Scripts\python.exe manage.py archive_research_daily_cache `
  --archive work/v3-cached-price-observations.sqlite3 --all-cached --execute

.\work\v3-qa-env\Scripts\python.exe manage.py audit_long_horizon_data `
  --price-archive work/v3-cached-price-observations.sqlite3 `
  --fundamental-archive work/v3-fundamental-observations.sqlite3 `
  --action-archive work/v3-corporate-actions.sqlite3 --action-source awaiting-source-verification
```

最後的 source 是未接線狀態標記，不是已取得官方資料。價格匯入預設乾跑，每批上限 50 組／100,000 根，超限不截斷；--source 可分批選擇。前者只有本機 SELECT／研究 SQLite 寫入，後者完全唯讀。

- 匯入證據：`work/v3-cache-price-archive-e72104cb137b4648aa815868084d2b34.log`。
- 實際資料稽核：`work/v3-long-inputs-1713c5b67b8d4673a8ebb0335e243d75.json`。
- 空 schema 筆數：`work/v3-long-schema-1713c5b67b8d4673a8ebb0335e243d75.log`。
- 測試：`tests/test_research_long_returns.py`、`test_research_long_horizon.py`、`test_archive_research_daily_cache.py`、`test_audit_long_horizon_data.py`。

## 尚未完成

尚未完成正式公司行動來源與覆蓋證明、可比總報酬指數、下市／合併與零碎股清算、過去可得的完整財報／估值、PIT 特徵組裝、自動標籤產生與訓練工作串接、模型登錄及真實長期驗證。本次價格來源篩選現有活躍普通股，納入已下市公司為0，無法估計其報酬偏誤幅度，不能外推全市場。現行交易成本級距驗證窗口也限 2025–2026，跨更早年代需另核實版本。

因此 P5 整體維持進行中、真實訓練 blocked_data。425 個工程測試不能支持長期勝率、目標價或持有推薦，也不能把問題全部歸因資料而宣稱工程已完整結束。後續繼續自動化與資料融合，原網站保持原狀。
