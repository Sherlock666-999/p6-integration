# P5長期研究作業接線與就緒驗證

時間：2026-11-23T10:31:19.367918+08:00；依Goal Master及補充路線圖繼續，主目標仍IN_PROGRESS。使用者本輪明確維持2330、不擴股；前端研究觀察已找到並解決，未再修改前端。這是長期研究工程，不是重新執行已完成的3/5日模型。

## 完成的工程
既有research_long_features、ResearchLongLabelStore、long_sample_from_snapshot、fit_long_ridge、evaluate_long_ridge均已存在，本輪沿用它們，新增research_long_training與run_long_research_training管理命令。沒有另造價格來源、資料庫系統、模型算法或降低門檻。

預設dry_run只組建有界資料與就緒報告，不fit、不建立archive。--train-execute只在資料資格/最低成熟樣本通過後fit並保存不可覆寫研究報告；--evaluate-execute只讀已凍結模型，不fit。相同training intent重跑fit=0；同評估證據不重登錄。兩階段均無發布能力，servable=false，歷史評估明示不是未觸碰盲測。現有registry/governance/正式發布guard不放寬。

126與252交易日分開代理約6/12個月，不冒稱精確曆月；金融/非金融分組，各至少50成熟樣本、30訊號日、3段不重疊窗口，原標準不變。原Ridge L2=1及下行殘差代理不變，沒有新校準或機率聲稱。標籤只接受long-total-return-raw-cash-v1（含息相對基準），不以short absolute現金標籤取代。

必填training_from/training_cutoff/validation_from/evaluation_as_of，2021暖機可以明確排除。依真實exit及label_available早於訓練cutoff作purging，另保留原7曆日操作embargo。訓練查自己的cutoff所見標籤版本；後來更正不能回灌原訓練matrix。實際快照created_at與來源available_at分開，事後歷史研究不偽裝成當年已運行預測。

資料與模型均有SHA/manifest：額外核對feature provenance內容SHA；長期標籤查詢改為串流，有限record/byte預算，校驗索引身份與payload，超限明確拒絕。每批來源若在組建/fit時改動則拒絕登錄。job lease/預先參數及input SHA/完成失敗日誌重用ResearchPriceStore，不在HTTP或AppConfig.ready跑fit。模型身分綁Python版本/實作、平台/機器與Django版本，環境改變不能默默套舊訓練身分。

修正build_long_research_features及audit_long_horizon_data的合併公司行動來源：指定2330IssuerDividendAndReviewedCapital-v1時使用既有Composite2330Actions，不能只看complete旗標卻漏掉19股利/11資本事件。沒有宣稱這個adapter等於歷史PIT/全種公司行動/實際成交已全通過。原事件、coverage及快照未覆寫。

## 真實2330執行結果
輸入現有v3-long-feature-observations.sqlite3、v3-long-labels.sqlite3及原registry。保留的2330快照為v1一筆、v2-diagnostics一筆（不是兩個獨立樣本）；本基線只選v2，候選1筆仍blocked：corporate_action_coverage_not_complete及price_calendar_gap_or_unexpected_session。沒有合格126/252日標籤。

實跑dry_run、train-execute、同參數重跑、evaluate-execute四入口：各status=blocked_data、fit_calls=0、registered_reports=0。金融與非金融各期合格訓練/評估皆0；這不是新的短期訓練失敗。原短期A合格1110/1106、Logistic/Ridge/C0-C1與原2026結果保留。沒有產生可供前端展示的新長期預測，不宣稱完成長期回測。

實際凍結參數：2022/01/01起、2025/01/01訓練cutoff、2025/01/08驗證起、2026/11/20 20:00觀測截至。此為資料資格/安全入口驗收，未評分任何2026長期測試列。原始記錄在work/v3-long-job-acceptance-20261123T022237，四個JSON/log保留。行情、公司行動、長期features/labels及模型registry五檔SHA前後一致；只有獨立long job journal新增實際嘗試日誌。

## 現有行情可支持多少名目路徑
沿用audit_long_horizon_data，加上明確market/symbol/source範圍與series/bar預算，避免將全市場archive一次載入RAM。真實只讀2330、各來源分開，沒有再下載日K。

|來源|2330日K版本／日期列|起日|迄日|
|---|---:|---|---|
|FugleHistoricalProvider|1108|2021-01-04|2026-11-20|
|TWSEOfficialDailyOpenData|1|2026-11-20|2026-11-20|
|TWSE_MI_INDEX_ALLBUT0999|1182|2022-01-03|2026-11-20|
|cached-daily:FugleHistoricalProvider|240|2025-11-21|2026-11-19|

126日名目完整來源路徑1581；252日1092，可跨來源重複及高度重疊，不能當獨立樣本。名目不重疊時間窗10/5；原始觀測available_at檢查的PIT訊號窗各0。這不否定短期已另行核定的歷史公開價量重建，而是長期尚未有等價完整資格；觀測日期聯集不是已認證官方交易日曆。原始明細work/v3-2330-long-nominal-coverage.json。

目前不是沒有任何價格，而是尚缺可通過P5契約的61日含現金動能/PIT基本面快照，接著需126/252日成熟個股總報酬、完整公司行動/交易限制與同進出時點含息基準。不能用空白表示無行動、用今日財報回填、以基準收盤冒充開盤或把短期absolute結果混用。先重用現有證據再補官方缺項，本輪未要求重抓TEJ或另找付費平台。

## 測試與安全
完整最終快照：Python3.12 1033 passed、52 skipped、10 warnings（172.13秒）；Python3.10 1033 passed、52 skipped、10 warnings（175.9秒）。work/v3-long-final-312.log及310.log。此前相關50 passed包含臨時SQLite完整train/evaluate/repeat、禁止dryrun/evaluate fit、後到更正不改舊訓練、環境變更、budget及身份錯置拒絕；全為隔離合成資料，未混入真實庫。

初輪fixture使用非正規化時區字串而manifest不符，正確被擋；第二輪把已在資料層排除的未成熟列誤要求計入額外purge，修正測試斷言而非放寬時點。原失敗log保留。52項MySQL opt-in本輪未跑，10項既有CheckConstraint警告保留。

正式MySQL native readonly=1，29表聚合筆數與基線相同，無migration/正式寫入。8125十三項HTTP回歸200，2330仍FugleRestProvider，10:17:59台北實收2005.00、交易日11/23，上游market_state=unknown如實保留，不擅自推定open；沒有Fixture備援。未再做視覺驗收，使用者已確認觀察室位置。

## 檔案與操作
修改8檔：market/services/research_long_training.py, market/services/research_long_labels.py, market/services/research_long_samples.py, market/management/commands/run_long_research_training.py, market/management/commands/build_long_research_features.py, market/management/commands/audit_long_horizon_data.py, tests/test_research_long_training.py, tests/test_audit_long_horizon_data.py。

管理命令：python manage.py run_long_research_training --features <研究feature庫> --labels <研究long label庫> --registry <原registry> --jobs <獨立job庫> --exchange TWSE --symbols 2330 --training-from <起點> --training-cutoff <訓練截點> --validation-from <驗證起點> --evaluation-as-of <資料截點>。預設只讀；train-execute與evaluate-execute互斥，均不發布。實跑可重現腳本work/v3_long_job_acceptance.py（# 主程式）。沒有註冊新Windows長期fit排程；既有短期每月作業不被偷偷改成長期訓練。

回退：新增命令停止使用即可，原短期/前端不依賴它。build_long_research_features、audit_long_horizon_data、long_samples的修改前副本在work/v3-*-before-*-20261123.*；long_labels只改只讀方法，原schema/append_label不變，可恢復原查詢實作。不要刪任何研究庫、job、模型或原始檔；本次沒有需回退的正式DB變更。

## 原Goal狀態
P5作業接線已可執行，真實長期訓練BLOCKED_DATA；P5及整體Goal未宣告完成。研究範圍依使用者最新指示固定2330，多股步驟暫不啟動，不再等待其他代號。下一步仍依原主線處理2330的來源/PIT/成熟標籤缺口與其餘可獨立工程；正式推薦關閉，不以通過測試冒充預測優勢。
