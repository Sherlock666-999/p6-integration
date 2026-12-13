# TWStock CORE V2 P2 新聞研究驗收

基準提交 `95086f2dd082ddf63b13b776d2d11b4d6656ad0a` · 原分支 `codex/p5-2330-126d` · 台北時間 2026-12-06

## 來源與結果

| 來源 | 本輪狀態 | 金融資訊與用途 | 頻率及延遲證據 |
|---|---|---|---|
| Federal Reserve Board FOMC | 貨幣政策 RSS 實測 HTTP 200。官方 2026-09-16 聲明另實測 HTTP 200，解析實際調升 25 bp、區間 3.75–4.00%。 | 已接入獨立 NPA 特徵。採聲明的實際調整幅度，沒有市場預期時保留空值。舊聲明用於解析驗收。 | 盤前及盤後每 15 分鐘檢查。RSS 有發布時點。試跑未遇新決議，因此發布至 NPA 可用的實測樣本為 0。 |
| TWSE 上市公司每月營業收入 | 沿用政府開放來源。HTTP 200，回應有 HTTP 驗證標頭，解析出 2026-10 台積電申報。 | 台積電單月年增率已接入獨立 NPA 特徵。同一期去重，修訂保留歷史、排除於新訊號。 | 既有每日檢查。開放資料的出表日期沒有確切發布時刻，模型只使用實際確認後的觀測。 |
| SEC EDGAR Submissions API | 已使用核准的本機識別。台積電 ADR、NVIDIA、AMD、Apple、Broadcom、ASML、Qualcomm 七個端點均實際 HTTP 200 且公司 CIK 解析成功。 | 公司申報、8-K 重大項目、適用定期財報及明確標示的 6-K 內容類別。保存申報事實與關係證據；目前沒有足夠證據將申報類別換算成 2330 的 NPA 特徵。未下載附件或保留原始申報。 | 盤前及盤後按台積電 5 分鐘、供應鏈 10 分鐘檢查。七個回應約 0.31–0.56 秒，均未提供 ETag／Last-Modified。API 提供受理時間，確切對外發布時間維持未知。隔離實測無符合當下七日窗及篩選條件的新申報。 |
| BLS CPI／非農 | 保留既有公共資料。 | 延續既有總體研究特徵。 | 08:30 每交易日查詢。序列 API 未提供首次發布時刻。 |
| MOPS、NVIDIA 新聞室、中央社 RSS | 保持閱讀隔離。 | 僅保留原先可顯示內容與連結。 | 原 5／10／15 分鐘檢查。 |

[聯準會 RSS](https://www.federalreserve.gov/feeds/feeds.htm) · [聯準會權利聲明](https://www.federalreserve.gov/disclaimer.htm) · [2026-09-16 官方聲明](https://www.federalreserve.gov/newsevents/pressreleases/monetary20260916a.htm) · [TWSE 月營收](https://data.gov.tw/dataset/18420) · [政府資料開放授權](https://data.gov.tw/license) · [SEC 公開 API](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) · [SEC Fair Access 與公開申報重用](https://www.sec.gov/about/webmaster-frequently-asked-questions) · [SEC 揭露時段](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) · [BLS 署名與重用](https://www.bls.gov/bls/linksite.htm) · [TWSE RSS 規範](https://www.twse.com.tw/zh/terms/rss.html)

## 公司與供應鏈證據

| 公司及 CIK | 適用文件 | 與 2330 的關係及證據 |
|---|---|---|
| 台積電 ADR · 1046179 | 6-K、20-F | 同一發行人。可辨識有明確標籤的月營收與定期財報。 [SEC CIK](https://www.sec.gov/edgar/browse/?CIK=1046179) · [官方 6-K](https://www.sec.gov/Archives/edgar/data/1046179/000104617926000726/0001046179-26-000726-index.htm) |
| NVIDIA · 1045810 | 8-K、10-Q、10-K | 晶圓代工與先進封裝。 [NVIDIA 10-K](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm) |
| AMD · 2488 | 8-K、10-Q、10-K | HPC、FPGA、Adaptive SoC 晶圓供應。 [AMD 10-K](https://www.sec.gov/Archives/edgar/data/2488/000000248825000012/amd-20241228.htm) |
| Apple · 320193 | 8-K、10-Q、10-K | 台積電廠區製造 Apple silicon，後段封裝另有合作方。 [Apple 官方說明](https://www.apple.com/newsroom/2025/08/apple-increases-us-commitment-to-600-billion-usd-announces-ambitious-program/) |
| Broadcom · 1730168 | 8-K、10-Q、10-K | 前段晶圓製程外包。 [Broadcom 年報](https://www.sec.gov/Archives/edgar/data/1730168/000119312525044131/d886393dars.pdf) |
| ASML · 937966 | 6-K、20-F | 微影設備及 High NA EUV 光罩合作。 [ASML 共同公告](https://www.investor.asml.com/news-releases/news-release-details/asml-and-tsmc-announce-initiative-pioneer-industry-transition-large-format-photomasks-high-na-euv) |
| Qualcomm · 804328 | 8-K、10-Q、10-K | 數位、類比混合訊號及 RF 晶圓代工。 [Qualcomm 10-K](https://www.sec.gov/Archives/edgar/data/804328/000080432825000085/qcom-20250928.htm) |

申報資料擴大供應鏈研究覆蓋。8-K 的重大合約、解除、財務、併購、減損與財報不得信賴等標籤只描述申報事實。申報修正有不同 accession，且以修正狀態保留，不產生方向訊號。沒有可確認的具體訂單、資本支出、出口限制傳導或先進製程變動時，申報維持研究證據，避免把公司一般利多當成台積電利多。

## 發布、確認與資源

輪詢開始、收到資料、分析完成與資料庫提交後確認分開保存。首個模型可用時點必須晚於確認，且實際預測仍需在該次 cutoff 前看到資料。Fed 有發布時間可直接計算延遲；SEC 的受理時間只能衡量受理至本機確認，無法替代發布時點。週末的隔離 HTTP 與歷史解析均未寫入前瞻帳本。沒有發布至可用五分鐘內的自然事件證據。重要台灣公告五分鐘合法研究來源仍缺；目前 MOPS 五分鐘只供閱讀，上市櫃政府開放公告為每日更新。 [上市公告](https://data.gov.tw/dataset/18415) · [上櫃公告](https://data.gov.tw/dataset/18418) · [TWSE 付費派送](https://eshop.twse.com.tw/zh/mops/list)

既有窗口內每交易日新增例行請求上限為 EDGAR 31 次、FOMC 索引與聲明合計 6 次。依觀察回應大小估算約 5 MB／日，實際取決於開窗與當時有無聲明。重用事前保存的官方行事曆，月營收、FOMC 與 BLS 已知事件可在該來源第一個合法窗口提早檢查一次，逾時及限流仍使用既有退避。舉例 12/10 台積電營收排在 13:30，收盤後第一個合法新增檢查機會是 19:50。七公司、TWSE 月營收與 Fed 試跑合計 CPU 約 0.44 秒、Python 配置峰值 3.26 MiB，此數值未包含整個既有程序的記憶體。EDGAR 使用一個既有工作槽，送出間隔至少 0.30 秒；主機拒絕或限流時共用退避，至少 10 分鐘並尊重較長的 Retry-After。其他來源及正式價格不等候 SEC。

台積電 IR 月營收、季報、法說會、資本支出與產能公告用於查核事件和官方連結；網站使用範圍未確認允許自動研究入庫，數值優先用開放 TWSE 或 SEC。BEA API 需另外註冊，央行匯率為每日收盤更新，BIS 聯邦公報屬政策方向的後續候選，這三項未新增採集。 [台積電 IR 行事曆](https://investor.tsmc.com/english/financial-calendar) · [台積電網站規範](https://www.tsmc.com/english/legal_and_trademark) · [BEA API](https://apps.bea.gov/API/docs/) · [央行資料時點](https://www.cbc.gov.tw/tw/cp-1179-100102-5d889-1.html) · [BIS 政策公文實例](https://public-inspection.federalregister.gov/2025-00711.pdf)

## 部署與驗收

新版來源已部署至本機 8125。新增事實採獨立特徵契約，沿用成熟樣本凍結與前瞻驗證。啟用時既有 NPA 真實前瞻樣本為 0。NPA 修正係數仍無成熟證據，使用者只看到原始 CORE 正式機率與原參考買入價。現有五分鐘模型、正式 CORE 檔案與 MySQL 唯讀護欄維持原狀。22 項既有 Windows 排程定義比對一致。

12/07 已核對為 TWSE 交易日。08:30 既有新聞工作會補收合法來源，08:45 盤前研究可使用已確認證據，09:00–13:30 原盤中工作續行，19:50–20:10 盤後重啟可用來源。無新增夜間程序、喚醒或富果配額。實際自然日的請求與入帳、首則新事件及實際延遲待發生後量測。

用 `python work/audit_core_v2_news_latency.py --date 2026-12-07` 可唯讀核對台北交易日期的採集回執、首次 NPA 快照使用及各時點的延遲。SEC 受理至確認單獨列出，未知發布時間維持空值。2026-12-06 檢查時，12/07 的視窗還未開始，沒有將驗收試跑寫入前瞻帳本。

171 項相關回歸通過，覆蓋來源授權隔離、公司對應、未來資訊、重複事件、更正、限流、單來源超時、事件導向補收、跨日首次使用時效及 CORE 機率回退。隔離排程驗收讓 SEC 回應 429，確認聯準會資料仍可提交，且 08:45 停止盤前查詢。TWSE 公告來源故障時，健康來源的已確認證據仍保留於 NPA 研究，正式機率維持 CORE 原值。Edge 實開 1440 與 390 px 均回傳 HTTP 200，驗收首頁、新聞及研究入口。舊新聞快取缺少提交確認的紀錄，次一正常窗口只會為新觀測建立收據，不補發歷史收據。SEC 本機識別經明確授權、以本機存取權限保護，已確認設定檔不在版本庫。
