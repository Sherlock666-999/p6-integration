# AI 市場情報來源規則

| 來源 | 目前用途 |
| --- | --- |
| MOPS（TWSE 與 TPEx 既有採集） | 允許使用公司代碼、公告主旨、官方時間與連結。現有資料庫部分公告只附 MOPS 首頁，介面保留此限制。 |
| Federal Reserve 既有 RSS | 允許使用官方標題、發布時間與原始連結。 |
| Fed、BLS、BEA、Commerce、BIS、SEC、TWSE 開放介面、MOPS、TPEx、經濟部 | 限制網路搜尋的官方來源範圍。只保存連結、引用及衍生摘要。 |
| 其他原始新聞、收盤行情、既有 reader-only 來源 | 保留原有列表及其權限，排除於 AI 的本機傳送與事件統計。 |

24 小時內的可驗證消息標示當日範圍，24 至 72 小時標示延續事件。無法由官方來源時點證實的搜尋結果僅作背景。日期驗證只讀官方 HTML 發布欄位，限制次數與內容量。SEC 網頁透過 OpenAI 搜尋引用存取，本機不直接重抓 SEC。只採工具實際回傳且符合官方網域的 URL；以正規化連結、標題和事件識別降低重複。不同標題的語意重複仍可能需要人工查驗。

政策參考 [Fed 網站政策](https://www.federalreserve.gov/aboutthefed/website-policies.htm)、[BLS 著作權政策](https://www.bls.gov/bls/linksite.htm)、[TWSE OpenAPI](https://openapi.twse.com.tw/)、[SEC EDGAR 存取規範](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)。
