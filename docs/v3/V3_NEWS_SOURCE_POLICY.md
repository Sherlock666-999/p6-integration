# V3 快取新聞研究使用範圍

核對日期：2026-11-20（台北）。本文件記錄本輪程式採用的範圍；不把匿名可讀或已存在快取等同可任意分析、再散布全文。既有網站來源及顯示流程本輪未更動。

| 來源 | 本輪可核對依據 | 研究匯入決策 |
| --- | --- | --- |
| 上市櫃重大訊息 | 沿用專案已核對的政府開放資料來源及授權紀錄，見 V3_DATA_SOURCES.md | 公司代號直接配對；沿用現有證據規則，只保存派生欄位及雜湊 |
| Fed | [官方 disclaimer](https://www.federalreserve.gov/disclaimer.htm)：網站自有資料原則公開領域，第三方標示內容例外並需註明來源 | 限官方 host 的 /newsevents/pressreleases/ 原始發布；派生分析與官方原文分開，不保存全文 |
| ECB | [官方 copyright](https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html)：使用需正確、註明來源與修改；具名作者出版品另有許可條件 | 限 /press/pr/date/ 原始發布；其餘如本次快取中的演講保留 metadata，未新增方向分數 |
| BOJ | [官方 copyright](https://www.boj.or.jp/en/about/copyright.htm)：引用／複製有來源、用途及特別標示等條件 | 本輪尚未建立逐篇適用範圍，僅保留識別、時間、連結雜湊；未新增內容方向分析 |
| NVIDIA | [官方 RSS 說明](https://www.nvidia.com/en-us/about-nvidia/rss/)將 RSS 用途限於個人資訊與非商業使用 | 保留來源 metadata；本輪沒有把資訊閱讀條款推定為通用研究分析或再散布授權 |
| Yahoo RSS | 本次兩次開啟 [RSS 說明](https://tw.stock.yahoo.com/rss-help) 均回應 404，搜尋索引仍有頁面；未完成內容分析用途的核實 | 只讀已保存 URL、item key、公司與時間，不讀摘要、原有分數或重新產生方向；這不是判定 RSS 抓取失效 |

來源識別、原文地址雜湊及發布時間用於本機研究索引。URL 只去除明確追蹤參數與 fragment，保留文章識別參數及順序；有帳密／token 的網址拒絕，首頁及共用 feed 不當成文章去重依據。沒有為核對條款下載新聞全文或啟動大量抓取。

如後續逐篇來源確認可納入分析，需以新 analysis_version 重新取得／分析，保存新的 available_at；不能將今天確認的權限或新版結果回填到舊訊號。無法確認時，metadata 仍可供核對，方向分數維持 null。
