# 2330 首次完整訓練驗收：資料接入完成增量，正式訓練仍 BLOCKED

查核時間：2026-11-22T21:47:52.491348+08:00。主控為根目錄 TW_STOCK_V3_CODEX_GOAL_MASTER.md；只處理 TWSE 普通股 2330，不含 ADR、TPEx，不發布交易建議。

## 實際結論

本輪確實把新增資料送入研究 archive，並執行既有特徵、結算與首次資料集入口，並非只有文件方案。但 **訓練 fit=0、獨立 OOS=0、合格 3 日／5 日訓練樣本各 0**。沒有可報告的模型勝率、Brier、LogLoss、淨報酬、最大回撤或 95% 信賴區間。原研究模型、失敗研究結果與 2026 留置集均未覆寫。

這次最重要的新資料：15 份指定檔全數存在且為真正 XLSX；不必再轉 CSV。另找到桌面「台股網站總資料」的 5 份官方年度 CSV，並逐筆對原始 wire bytes／SHA 驗證後，將其中 2330 寫入原研究價格庫。使用者另一個下載終端機沒有被停止、修改或重啟；只讀其輸出與報告。

## 路徑與原始檔

- 專案：`C:\Users\abcd2\Documents\ChatGPT\台股網站系統\work\p6-integration`。
- 原研究價格：`work/v3-cached-price-observations.sqlite3`；原暖機：`work/v3-twse2021-warmup-97dfe641f8ef.sqlite3`。
- 新 TEJ 隔離 intake：`work/v3-tej-2330-intake.sqlite3`，使用既有 ResearchPriceStore／ResearchFundamentalStore 與 research_job_run，未重建 Django 或增加正式 schema。
- 指定 XLSX：`C:/TejPro/TejPro/DataExport`。原 9 份 CSV：`C:/Users/abcd2/Desktop/台股2021資料`。
- 官方 CSV：`C:/Users/abcd2/Desktop/台股網站總資料/TWSE_2022_OHLCV.csv` 至 2026；原始 wire gzip 仍在 Downloads 原下載資料夾的 `daily_raw/<year>`。
- 15 份 XLSX 與原 9 份 TEJ CSV SHA 全部與本輪／前輪盤點一致；不改原檔。新增指定檔名的 TEJ CSV 未找到，但 XLSX 均可直接讀取，不列為需要重下載的缺件。

## 15 份指定檔實際清單

| 檔名 | 類型 | 資料列 | 欄 | 實際期間 | SHA256 |
|---|---|---:|---:|---|---|
| 20261122193317DataExport.xlsx | capital | 11 | 21 | 2022/03/01～2026/11/10 | 5eb644581bb4e87082c93c7b45fde3ad81dea63131aeff1205647ad466fdcccc |
| 20261122193505DataExport.xlsx | capital | 11 | 74 | 2022/03/01～2026/11/10 | 5877b6202284dd7db9c0b21e918f3e9869816ae224438190f25fbae1d2ce872d |
| 20261122193715DataExport.xlsx | dividend | 24 | 54 | 2021/06/09～2026/11/10 | 0d24bf7f194df866db7a3a6b566a0b9e22e6c4b4b9a1cf404d6e9332c9e3a2b6 |
| 20261122193907DataExport.xlsx | capital | 11 | 21 | 2022/03/01～2026/11/10 | b7b2933094e2b29aeaa1fcd2a8a0ba0e7b8d118fb4de268a77f614262a1e2dee |
| 20261122194119DataExport.xlsx | capital | 11 | 74 | 2022/03/01～2026/11/10 | 5890fd927c7c9a4cc8cd064ffdff4d97b5989a78ec351c2b0fc61c804988722b |
| 20261122194302DataExport.xlsx | capital | 11 | 21 | 2022/03/01～2026/11/10 | 1802ee756da8fc8052736aa6887b92c5036c361e99aa56eed57946cab282cc63 |
| 20261122194453DataExport.xlsx | capital | 11 | 74 | 2022/03/01～2026/11/10 | 765439f9ee822b1cb98c97bf642dd65b54076a342552863596f7319693521108 |
| 20261122194724DataExport.xlsx | capital | 11 | 21 | 2022/03/01～2026/11/10 | 1f8cd4a2bbef09f56bd4732a47c8c2f40d7909ee3ab8eb680b175445d5273322 |
| 20261122194900DataExport.xlsx | capital | 11 | 21 | 2022/03/01～2026/11/10 | 4f07b08917d2b97606c405a89322cc765ac9edca6542fea90bc055cf02c08e22 |
| 20261122195515DataExport.xlsx | daily | 1427 | 34 | 2021/01/04～2026/11/20 | a9da9d52c9eb10b4bbf9277a136ebc8496b87609bb34c51ea94102a4b8f86f4e |
| 20261122195743DataExport.xlsx | valuation | 23 | 22 | 2021/03～2026/09 | 36ea533a908726454d0a64abffdcca57f9623ef00f871dd9175a3bbb3ae8c6b8 |
| 20261122195948DataExport.xlsx | financial | 23 | 281 | 2021/03～2026/09 | c67ab0fc8fadfbf22dc980e69975a7754bf5614d57ef1ec283e4e5ff7a2e4ab9 |
| 20261122200227DataExport.xlsx | monthly | 70 | 32 | 2021/01～2026/10 | 1fcd14e3751644cb59b83b0b89ab0ebdcbbc9ef7ea58dd8bad87cd6c8e6a086d |
| 20261122200413DataExport.xlsx | institutional | 1427 | 39 | 2021/01/04～2026/11/20 | 52a1f200cf5a1a15aaf71ec065a5b90005f422a4acb6a042f2d28716b0b6f8d8 |
| 20261122200722DataExport.xlsx | margin | 1427 | 53 | 2021/01/04～2026/11/20 | a0028cadf5a3402f6b1fef38014570ac11a84fed8bb0e3c4602966a14617f1ac |

XML 為 OOXML UTF-8；數字保留 XML 十進位文字，不經 float。完整路徑、全部欄名、逐年筆數及 SHA 見 `work/v3-2330-final-inventory-20261122.json`。部分 Excel 數值本來帶二進位浮點轉文字尾數，不擅自宣稱它就是 TEJ 原始精度。來源日期為日期粒度時，不杜撰時分秒。

8 份資本形成檔為 5 份 21 欄、3 份 74 欄：各組內容相同，兩組跨欄位對應到同樣 11 個事件日期。88 列匯出不是 88 件經濟事件；只保留各來源檔稽核 journal，不新增重複 CorporateAction。11 件也不是已證明涵蓋所有公司行動。

## 2330 每年實際資料列（不是訓練樣本數）

| 年度 | 原官方暖機 | 新官方 CSV | 既有 FugleHistoricalProvider | 既有 cached-daily:Fugle | 新 TEJ 日K | TEJ 月營收 | TEJ 財報 | 法人 | 融資融券 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|2021|244|0|244|0|244|12|4|244|244|
|2022|0|246|246|0|246|12|4|246|246|
|2023|0|238|239|0|239|12|4|239|239|
|2024|0|242|117|0|242|12|4|242|242|
|2025|0|243|243|28|243|12|4|243|243|
|2026 至 11/20|0|213|19|212|213|10|3|213|213|

另有既存 TWSEOfficialDailyOpenData 2330 2026/11/20 一列。不同來源不可相加當成不同交易日。TEJ 2021～26 共 1,427 個唯一交易日期；2022～26 共 1,183 個。新官方 CSV 共 1,182 列，2023/12/08 下載報告記 DNS 失敗；該日另有既存 Fugle／TEJ，沒有混冒為官方下載成功。官方年度 audit 的 no_data_weekdays_UNVERIFIED 仍須用交易日曆分辨休市／缺日，沒有單憑 CSV 行數宣稱市場完整。

新官方資料逐年插入 246／238／242／243／213；整批重跑各年新增均 0。保留 source URL、原始 wire SHA、重新解碼並核對的 wire SHA、gzip SHA、payload SHA、實際 retrieved_at 與未調整價格口徑。單位是原始股數／新台幣元。本輪匯入自行發出 HTTP=0；原外部下載報告的 1,272 downloaded 不算成本輪程式請求。

## 各類接入與資格

- TEJ 日K：1,427 列研究價格，原價與 2021 官方 244 列、Fugle 重疊 1,108 列及舊快取重疊 240 列 OHLC 全相符。UTC 時間先轉台北交易日期後比較，避免把 UTC 前一日當成交日。千股成交量與精確股數不完全相等，因此精確 volume_shares 留 null，另保留原工作簿。source 明示 ADJUSTMENT_UNCONFIRMED，沒有讓它冒充已審核 raw source 或用它取代官方精確股數。
- 月營收：70 期間，15 個允許欄位／期，共 1,050 個 FundamentalRelease 指標值。法人：1,427 期間、15,697 個值；融資融券：1,427 期間、39,956 個值。**56,703 個值不是 56,703 個獨立樣本**。保留千元、千股、張、百分比原單位；不將四捨五入的千股當成精確股數，不把自營商合計再加分項。預估營收不提升為已實現事實。2026/11 營收尚未到正常公布期，不誤判缺檔。
- 上述指標在既有 fundamental 表中用 tej_reported namespace 保存，避免單位／口徑未完成審查時被既有 feature extractor 誤用。announced_at 未捏造，日期粒度發布證據存 journal；first_seen／available 是本次實際取得時間。並未把它們偽裝成當年特徵。
- 財報／估值各 23 期間：保留來源路徑、SHA、列 SHA、發布日期與 journal；**沒有完成模型語義提升**。Q 標記和年初起算期間欄的意義、金額單位及單季／原累計口徑待核對，不能將其直接按月底併到日K。原始累計財報是否完整存在仍待驗證，不宣稱已自動反推成原始累計。
- 股利政策 24 列：董事會日期是 date-only 證據，包含超過 2026/11/20 除息的未來事件，沒有混入已實現報酬。既存官方 CorporateAction 19 筆維持不變；本輪沒有重建一套股利事件。董事會日期不能冒充原始公開公告的精確發布時點。
- 資本形成的員工限制股註銷不等於全體持有人現金減資；總發行股數比也不等於每位股東持股調整係數。0／空白不被認定為「確定無行動」。因此完整 ActionCoverage 仍缺證據。
- 次日漲跌停價只保留候選，不錯放到同一天；信用交易暫停不等於全股票停牌。TEJ 離線來源還不能冒用官方 HTTPS 憑證通過 SessionConstraint 的來源契約。

## 真正帶入原管線的結果

命令：`work/v3-qa312-env/Scripts/python.exe work/v3_2330_training_preflight.py`。

1. 逐一對 1,183 個真實訊號日執行 `build_shadow_input`：ready 0，blocked_data 1,183。1,182 日的官方日曆當年可得證據未通過；其錯誤碼還包含 fewer_than_21_scheduled_sessions／non_scheduled_signal_date，這是 **as-of 視窗未建立**，不是聲稱那 1,182 天本來都休市。剩餘一日缺當時已可得的完整日線窗口。
2. `build_realized_inputs` 實際抽核 2022/01/03、2025/03/17，3／5 日都擋在進出場交易限制、完整公司行動覆蓋、含息基準 endpoints。2026/11/20 的 3／5 日均正確 pending_maturity，沒有使用之後的假價格。
3. `build_initial_cash_dataset` 分開執行 3 日／5 日，均 blocked_data；原始合格 feature／observed label archive 仍未建立，沒有初始化空檔再假稱有有效樣本。
4. 已保存 label archive：ready/pending/blocked 各 0（archive 不存在）。這與抽核的 4 件 blocked、2 件 pending **診斷結果**不同，不把診斷當成持久化標籤。
5. 現行 `trading_costs._validate_order` 另硬限已驗證 tick-rule 視窗 2025～26。即使解決目前資料阻擋，2022～24 仍需有來源證據的歷史規則／成本版本，不能只改 valid_from 跳過。

結果原檔：`work/v3-2330-actual-training-preflight-20261122.json`。沒有改寫原 short-total-return-raw-cash-v2 目標、切成單純漲跌分類，或改用另一個 absolute-return 目標來製造成功。

## 最小下一步，不要求重下載既有資料

**先解決有獨立證據的歷史 as-of 重建接線**。目前 PriceObservation.available_at >= first_seen_at；只把當天下載的歷史行情搬進 archive，本來就不會通過 2022 年的事前 cutoff。需以獨立的版本化歷史發布證據表示重建資格，保留真實取得時間，不能直接回填 available_at 或把報表期末當公告時間。這是契約／證據工作，不是再下載同一批 TEJ 就會解除。

接著依原門檻核實交易限制與 ActionCoverage，以及含息基準進出場時點。既有 TEJ Y9997 2021 CSV 的開高低為空，只有收盤，不足原 next-open 基準。Fugle 官方文件明示 IR 報酬指數無日K，分鐘歷史自 2023/05/23 起；不能拿它宣稱已補到 2022 年基準開盤，也不能以 IX0001 價格指數開盤冒稱含息指數。官方 TWSE MI_INDEX 報酬指數表目前可核對的是收盤值。此輪不再發數千次試探，也不請你重抓已提供股利／股價。**暫無新增手動 TEJ 下載要求**；若確認某項只能 TEJ 補足，先核實可提供的欄位及年限，再提出唯一最急需求。

來源依據：[Fugle Historical Candles](https://developer.fugle.tw/docs/data/http-api/historical/candles/)、[TWSE MI_INDEX 原報表](https://www.twse.com.tw/exchangeReport/MI_INDEX?response=html&type=ALLBUT0999)。官方資料可事後取得、當時可得的特徵證據、完整持有期結算證據是三件不同事情。

## 程式、命令與安全

新增 `market/services/research_tej_xlsx.py`、`research_2330_official_csv.py`，擴充 `research_twse_csv._raw_day` 接受並實際驗證原始 wire envelope。`research_settlement_inputs.settlement_price_source` 僅對 TWSE 接納已驗證的 MI_INDEX source，沒有把 TEJ 或 TPEX 混入；其餘可得時間、成本及結算檢查保持原樣。新增兩份 tests 共 17 案。無新 dependencies、migration、模型發布或正式 MySQL 寫入。

實際操作：`work/v3_2330_intake.py` 先 dry-run 再 `--execute`，再重跑；`work/v3_2330_official_intake.py` 同樣 dry-run／execute／repeat。原始檔不改，現有資料列不覆寫。兩筆早期 journal 整合錯誤保留 interrupted 紀錄，修正 status 欄位後完成；原本錯誤 log 不刪除。官方 raw 子目錄／新 wire envelope 的初輪 dry-run 失敗也保留，當時未寫研究價格。

還原方式：保留新增研究資料的來源／版本（不要破壞性刪除），停用新 intake 腳本即可停止新來源；來源未被自動納入正式網站或模型。`research_twse_csv` 的新 wire 正規化與 settlement 的 TWSE source 白名單可獨立撤回；不要重置舊 archive 或 registry。

8125 實際 /healthz、/readyz、2330 報價均 HTTP 200，source=FugleRestProvider，成交日 2026/11/20、收盤價 2000.00、market_state=closed，不是本週日的盤中成交。正式 MySQL native session transaction_read_only=1，29 表筆數與本輪前查核相同。它只證明唯讀 session 和總量一致，不宣稱逐列內容雜湊。模型 registry、公司行動、日曆、結果證據在 preflight 前後 SHA 相同。

## 最終測試結果

- 最後來源：Python 3.12.14 全套 **941 passed、52 skipped、10 warnings，203.23 秒**。日誌 `work/v3-tej2330-release-py312-20261122.log`。
- Python 3.10.11 在最終新增來源接線前的全套為 **940 passed、52 skipped、10 warnings，291.64 秒**；最終來源接線與相關結算／新增測試 **35 passed、10 warnings，6.45 秒**。沒有把這次 3.10 的局部測試宣稱為最終 941 案完整回歸。
- 3.12 最終相關測試另 **35 passed、10 warnings**。52 skipped 均為需 opt-in 的隔離 MySQL 測試，未針對正式庫執行。10 warnings 為既有 Django CheckConstraint 棄用警告。
- 初輪完整回歸因終端機繼承 DJANGO_DEBUG=0，HTTP 測試被 HTTPS 301 擋住，分別 37／38 failed；保留原日誌，明確設定 QA DEBUG=1 後重驗。沒有修改正式網站的安全設定來讓測試過關。
- QA 共用 transport guard 未記錄任何公開網路嘗試（blocked markers=0），正式 DB 指向不可用的 dummy port、MySQL opt-in 關閉，API Key 清空。`manage.py check`：0 issues。沒有執行 migration。
- 正式庫 session readonly=1、29 表總量與先前相同；15 份 XLSX、9 份原 TEJ CSV 原始 SHA 不變；registry／公司行動／日曆／結算證據在實際 preflight 前後 SHA 不變。

**工程測試通過不代表資料資格、回測或模型勝率通過。首次 fit／OOS 仍未執行，research_only、servable=false。**
