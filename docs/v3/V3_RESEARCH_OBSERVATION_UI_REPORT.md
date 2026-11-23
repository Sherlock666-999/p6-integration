# P6研究觀測介面驗收

時間：2026-11-23T04:12:36.072644+08:00；接續V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md，原V3 Goal仍IN_PROGRESS。

## 完成內容
沿用首頁投資決策研究／模型可信度卡片，在「近期研究觀測與歷史重播」展開處讀取既有3/5日API。顯示已讀自然事前觀測、其中已成熟數、歷史工程重播數、C0/C1凍結版本、成本/日曆預檢狀態及最近真實保存時間。有明確最近最多100筆提示，不冒充全歷史總數。每期限獨立、舊Ridge/模型不變，沒有顯示未驗證勝率或正式推薦。

目前自然事前觀測0，歷史重播各1；沒有製造新聞、模型或未來標籤。非TWSE2330立即清空本批次觀測，清楚標示尚無本股資料；不能拿2330套用其他股票。連結可查看原JSON。既有60秒讀取節奏、隱藏分頁暫停、上限快取及AbortController/generation保留，這不是新的訓練/抓取排程。

重複選2330十次不增加觀測請求；僅讀3日/5日各一次。延遲舊回應不覆蓋新股。實站發現刷新中的觀測請求中斷後，總覽快取仍新、但觀測未完成，切回2330可能空等；已修正保留既有觀測且標示較舊，無觀測時補讀，不影響行情/新聞。Node新增對應回歸。

## 修改與回退
- market/templates/market/_v3_status.html：沿用原details、44px操作區、文字及連結。
- market/static/market/js/v3-status.js：既有選股/快取/逾時生命週期內讀API、兩期限identity驗證、safe textContent呈現、舊回應拒絕與中斷補讀。
- market/templates/market/home.html：更新該JS內容hash，避免舊瀏覽器靜態快取。
- tests/v3_frontend_regressions.cjs與test_v3_frontend.py：9→11套Node行為組；合成回應只在測試程序，未入正式/研究庫。

備份在work/v3-observation-ui-before-20261123。若需回退，核對後恢復上述3檔，經既有ops/p6-local.ps1以fugle/ReadOnlyAcceptance重啟；不刪模型、結果或資料庫。不改CSS、首頁版型、移除成本試算狀態、API/來源選擇或分析算法。

## 實際8125驗收
- 使用本機Edge headless、真實http://127.0.0.1:8125/與真實唯讀研究API，無第三方外連或寫入請求；不是fixture網站。
- 1440、390、320px水平溢出皆0；桌面/手機PNG已視覺檢查，黑灰樣式與原卡片一致，長版本字串可換行。
- 鍵盤Enter可展開理由；無JavaScript時實際noscript段落可見。首輪使用noscript容器而非實際段落的文字選擇器失敗，已修正驗收器，備援文案未改來迎合測試。
- 故意延遲一筆2330真實回應，先切2881，舊回應被取消/拒絕；2881沒有2330 C1內容，切回2330恢復自己的最近結果。Node另測忽略abort仍晚回的分支。
- page errors=0。畫面是研究觀測，不表示已具正式模型實驗室/交易建議。

原始證據：work/v3-observation-ui-20261123T041103/acceptance.json與observation-1440.png、observation-390.png。失敗log保留work/v3-observation-ui-browser.log、v3-observation-ui-browser-final.log；最終成功log為v3-observation-ui-browser-verified.log。

## 測試與安全
此前完整後端快照雙Python各1017 passed、52 skipped、10 warnings；本次UI修正後雙版本相關pytest各40 passed、10 warnings，Node 11套通過、兩份JS node --check通過。沒有把最後UI修改說成已重新全套1017；資料/訓練核心未變，不額外重跑研究fit或2026評估。

正式MySQL session readonly=1、29表聚合筆數與原基線相同；本輪沒有migration/正式SQL寫入/模型覆寫。8125仍Fugle模式，新聞writer按既有唯讀政策暫停，不對此宣稱自動抓新新聞已通過。本輪不重新驗收所有行情互動；此前13項HTTP回歸及真實Fugle結果仍保留在上一報告。

覆蓋只讀盤點：主研究價格archive 11367個日K版本列、1969個市場+代號、2021-01-04～2026-11-20；2330獨立日期1427。2021全市場暖機另庫的數量不能加成同源獨立樣本。當前未新增日K或重抓TEJ。詳細年度來源統計在work/v3-research-coverage-checkpoint-20261123.json、docs/v3/DATA_COVERAGE_REPORT.md。

## 下一步與資格
研究接線及查閱可用，首筆自然20:00預測/成熟結果仍PENDING_OBSERVATION，不等它成熟才做其他工程。原P3限價研究、P4歷史新聞消融、P5長期模型、含息超額目標及完整執行資格仍各有明確資料/證據限制，沒有以absolute/C1結果替代。其他股票尚待使用者固定代號，不自行挑選。保持research_only/servable=false、正式推薦關閉；主目標未宣告完成。
