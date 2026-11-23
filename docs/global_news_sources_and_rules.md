# 全球新聞來源、擷取與個股判讀

## 範圍與來源

截至 2026-11-18，以一般 HTTPS GET 匿名讀取以下官方 RSS；不使用 API key、付費服務、Django request、行情 provider 或瀏覽器端新聞抓取。擷取器限制原文連結至各來源 HTTPS 網域，逾時／錯誤以來源為單位記錄及重試。

| 來源 | RSS／Atom | 來源入口 | 使用條件與本機用途 |
|---|---|---|---|
| 美國聯準會 | `https://www.federalreserve.gov/feeds/press_monetary.xml` | [RSS 清單](https://www.federalreserve.gov/feeds/feeds.htm) | 聯準會網站材料一般可在標示來源下複製；第三方內容仍各自受權利限制。本服務保留官方文章連結及來源。 |
| 歐洲央行 | `https://www.ecb.europa.eu/rss/press.html` | [RSS 說明](https://www.ecb.europa.eu/home/html/rss.en.html) | 依 ECB disclaimer 標示 ECB，使用內容須準確；自動產生的繁中摘要屬本機整理，並連回原文。 |
| 日本銀行 | `https://www.boj.or.jp/en/rss/whatsnew.xml` | [RSS 入口](https://www.boj.or.jp/en/tips.htm) | BOJ 條款允許非商業用途複製並須明確標示來源；商業用途需先取得許可。本機個人非商業顯示標題、短摘要及原文連結，未複製完整文章。 |
| NVIDIA 投資人關係／新聞室 | `https://nvidianews.nvidia.com/cats/press_release.xml` | [投資人關係 RSS](https://investor.nvidia.com/investor-resources/rss/default.aspx) | NVIDIA RSS 條款限定個人資訊用途、非商業使用，並保留停止服務權。本機私人非商業使用；公開或商用前須另核授權。 |
| Yahoo 奇摩股市個股 RSS | `https://tw.stock.yahoo.com/rss?s={股票代號}` | [RSS 說明](https://tw.stock.yahoo.com/rss-help) | 官方說明允許個人私人非商業用途並要求標明 Yahoo 股市；服務條款要求 RSS 標題／摘要原樣展示、連回 Yahoo 完整文章且不得加廣告。本機只讀 RSS、不抓全文，保留原標題／摘要與 Yahoo 連結，情緒理由另列為本機規則註記。公共或商業使用前須另確認授權。 |

依各官方來源及使用條款頁確認入口、匿名可讀、原始文章連結和本機顯示用途。這不代表取得重新發布、商業使用或完整文章再散布權；若有疑義，應停用該來源或先取得權利人許可。無法直接連到 HTML 的 PDF 原文仍保留來源連結，不抓取 PDF 文字。

## 更新與保存

公司主檔使用官方上市／上櫃基本資料 CSV（`t187ap03_L.csv`、`t187ap03_O.csv`），由新聞 worker 每 24 小時更新。上櫃代碼由同一官方主檔建立為可搜尋普通股 Instrument；同步成功後才將已不在本次完整來源的舊上櫃 Instrument 標為 inactive，保留資料列及既有報價／新聞歷史。產業代碼與標籤參照[證交所產業別代碼表](https://www.twse.com.tw/staticFiles/product/broker/O-104-A10%20TWSE%E8%A1%8C%E5%8B%95%E8%B3%87%E8%A8%8A%E5%82%B3%E8%BC%B8%E4%BD%9C%E6%A5%AD%E6%89%8B%E5%86%8A%28B.11.16%29%28201902%29.pdf)及[櫃買中心產業代碼表](https://www.tpex.org.tw/storage/regular_system/%E6%96%B0%E7%89%88%E6%94%B6%E5%B8%82%E5%BE%8C%E4%BA%A4%E6%98%93%E8%B3%87%E8%A8%8A%E6%A0%BC%E5%BC%8F%E8%AA%AA%E6%98%8E%28V1.33%E7%89%88%29.pdf)。目前以 01–38 已定義產業詞組做間接關聯；分類不代表公司所有業務都受同一事件影響，理由會指出曝險未知。

- `ops/p6-local.ps1 start` 在網站 ready 後以隱藏的獨立 Python 程序啟動 `run_global_news_scheduler`；`ops/p6.ps1 start` 對既有 ready 網站也會補啟 worker。瀏覽器關閉不會停止 worker；停止網站服務時會停止所屬 worker。
- worker 啟動即檢查到期來源；未到來源的 15 分鐘間隔時遵守 `next_attempt_at`。預設每來源間隔 900 秒，輪詢最多每 30 秒檢查一次，因此主機休眠恢復時會在最多下一輪檢查後補抓到期來源。休眠恢復行為依持久化排程時間實作；本機驗收不會強制讓整台主機休眠。
- 每一個來源序列請求，採 12 秒 RSS timeout、最多抓 60 篇；短於 400 字元的 feed 摘要最多抓 3 篇同網域 HTML 內文，每篇 timeout 8 秒。同步程序與 Django 查價程序分離，不在 quote/search/history HTTP request 中等待外站。
- 成功後採來源 ETag／Last-Modified 條件請求；來源失敗採 60、120、240、480、900 秒退避，保留原有事件與文章，不清除 last-good。每來源狀態與每次同步結果均寫 MySQL，可辨識 200、304、失敗、抓取／新增／重複筆數。
- 文章以來源 key + 原文 URL SHA-256 做來源層去重；有足夠長內文的新事件以正規化原文 SHA-256 合併同文異標題／轉載，僅有標題時才以標題雜湊識別。事件列表與輸出最多 60 則，排程最多讀取每來源 60 篇。語意相近但內文不同的改寫文仍可能無法自動合併。
- Yahoo 個股新聞對已辨識的董事會擴產案另採公司代碼＋廠區＋產品／廠別＋階段作為事件身份；例如南亞彰濱玻纖布五廠的兩篇不同標題報導合併為一項事件，兩條原文仍保留。身份不使用投資金額，並會把「董事會決議被媒體報導」和「產能仍在規劃」分開說明。這是特定、明確專案的規則，不表示所有語意改寫都會被去重。
- Yahoo 個股 RSS 在使用者選股後才排入背景更新：每股票最短 15 分鐘，全站最短 5 秒；請求不等待外站。每檔最多快取最近 20 則、7 日，逾期清除。快速切換先顯示本機快取和更新狀態；未明確命中公司／產業關聯的泛市場稿不配給股票。

## 繁中摘要與個股情緒

判讀是明確規則，不呼叫生成式 AI，也不將摘要推測寫成原文事實。全球來源由 `market.services.news_analysis` 判讀；Yahoo 個股 RSS 由 `market.services.yahoo_stock_news.assess_yahoo_article` 判讀。標題只辨識事件、公司與產業；方向事實只從 RSS 摘要或可取得的原文內文辨認。政策利率詞若只出現在標題，或文章只是談到未來可能變動，不算已發生決策。Yahoo RSS 摘要證據有限，信心最高「中」；模糊用語或多空訊號相抵時標「待確認」且不納入整體。

Yahoo 判讀只認可可追溯的營運詞組（例如營收／獲利／訂單搭配年增、下滑、創高或下修），卡片理由列出命中的詞組。直接事件需在 Yahoo 摘要中出現方向性營運證據才可納入；產業間接事件還需命中產業標題詞，並明示公司曝險未知、信心低。沒有名稱或產業代碼依據不推定關聯；不以股價紅綠、外資買賣超或一般「看好」文字代替營運證據。

| 個股 | 可辨識關聯 |
|---|---|
| 2330 台積電 | NVIDIA 原文提及先進製程／CoWoS 並已量產出貨時標「偏多」，中信心；提醒沒有台積電訂單金額，不推算營收。 |
| 2317 鴻海 | NVIDIA 原文提及鴻海、次世代 GPU／網路平台合作時標「偏多」，中信心；不將合作推定為已公告訂單。 |
| 3189 景碩 | 原文提及專用 ABF 載板擴產時標「偏多」，中信心；區分多年擴產及當期營收。 |
| 3711 日月光投控 | 原文明確提到 SPIL 先進封裝擴產時標「偏多」，中信心；不推算訂單金額。 |

原文內文明確陳述政策利率下調／上調／不變，可按低信心列為間接政策背景；公司／產業曝險未量化時理由會明說。會議日程、演說、統計資料不等於利率決議；例如聯準會更新會議時間不推論升降息。標題只命中「營收創高」等詞，或 RSS 摘要只照抄標題時標「待確認」並排除方向彙總。公司展望保留預估期間、低信心；市場傳聞不計方向，若公司否認，同一原文 URL 的舊分數會撤回並留下更正版本。沒有公司、客戶、供應鏈、產業或政策傳導證據時標「與本股關聯不足」。情緒只代表海外新聞影響判讀，明確與外資實際買賣超分開。

新聞發布時間依來源原始日期轉為 Asia/Taipei，最近成功同步時間依 MySQL UTC 時間轉為 Asia/Taipei；回應包含 `+08:00` offset。前端逐則分開標示兩種時間。

## JSON API

`GET /api/v1/news/?market=TWSE&symbol=2330&limit=30` 先讀取按市場＋代碼保存的評估，並只在個股 RSS 到期時建立來源同步佇列；請求不連外。首次無評估會顯示「待評估」並共用一筆背景工作；舊結果遇新輸入會先顯示並標 stale。待辦時頁面短輪詢；穩定後每 60 秒檢查新證據。

- `market`、`symbol`、`instrument_name`、`overall_sentiment`、`overall_explanation`、`relevant_count`。
- `period_days`、`unique_event_count`、直接／間接／全球事件數、`evidence_strength`、`yahoo_sync_status` 與 `yahoo_sync_pending`。
- `latest_successful_sync_at`，台北時間；`sources` 列出每來源入口、條款、週期、最近嘗試／成功、HTTP 狀態、錯誤碼與新增筆數。
- `sync_runs` 列出最近 16 筆同步結果，供查驗兩次排程與新增零筆。
- `evaluation.news`／`evaluation.entry` 各含狀態、version、計算次數、資料截至時間、評估時間、變更原因；新聞另含 stale／錯誤碼，進場保存「暫不評級」與缺項。`results[]` 含事件標題、`summary_zh`、發布／首次取得時間、分類、個股 `relation_status`、`sentiment`、`confidence`、`score`、命中證據詞、可追溯理由、是否納入綜合評級及文章原文 URL。Yahoo 標題／摘要原樣顯示並連回 Yahoo 完整文章。

`symbol` 必須是可用普通股代碼；`limit` 為 1–60。格式錯誤回 400 `INVALID_SYMBOL`／`INVALID_LIMIT`，資料庫不可用回 503。外站網路讀取只由常駐 worker 執行，News API 只查 MySQL 並排入待辦。Yahoo 頻率及私人非商業使用限制見上表。

## 驗收案例

| 案例 | 期望 |
|---|---|
| 官方 RSS 匿名 GET | 4 個 feed 不要求 Authorization；保留來源標題、同來源 HTTPS 原文 URL、發布時間；異常 XML／外站連結拒絕。 |
| NVIDIA 台積電／鴻海真實事件 | 原文內文可追溯出貨、製程／CoWoS、鴻海合作事實；2330 與 2317 均給出各自理由及中信心「偏多」，且不宣稱已揭露訂單。 |
| 政策行程／無關消息 | 聯準會排程不得偽裝成利率決定；無傳導關係為「與本股關聯不足」並排除。標題提及公司但無證據為「待確認」並排除。 |
| 背景排程 | 網站啟動後首次到期即同步；15 分鐘後第二輪有新的 MySQL log；瀏覽器關閉期間 worker 仍運行。若沒有新文章，允許 `inserted=0`，但必須有第二次成功／304 記錄。 |
| 行情回歸 | 即時報價、股票搜尋、換股與歷史日線仍由既有端點／快取執行；新聞 API 故障不得使這些操作失效。 |

計算核心新聞以外不影響 P1 的「計算核心已驗證」歷史紀錄。本項新聞測試、8125 與行情 smoke 屬局部整合驗證，不能宣稱「整體功能已驗證」。

## 選股評估快取與版本（2026-11-19）

`StockEvaluation` 以 Instrument 唯一列存最近新聞／進場評估、來源輸入 snapshot/hash、資料截至時間、評估時間、版本及實際計算次數。API 先比較輸入指紋；相同時不重算，首次、來源事件新增／內容更正、統計窗成員變更或規則版更新才排入共用待辦。worker 在開始及提交前重新核對 hash；新輸入抵達時保留原結果並排下一版，舊工作不得覆寫新 hash。`StockEvaluationRevision` 保存原因與最近 50 版。

本機規則版 `news-evidence-v6`。全球利率事實與個股方向均需內文證據；標題農場改寫本身不調高方向、事件數或證據等級。事件證據逐件評級（強／中／弱／不足），原始來源支持清楚的一份正式公告即可為強，不要求多家轉載。相同原文 URL 更新會替換舊內容；「否認／澄清」撤回同 URL 先前方向分數；更正內容依新正文重算並保留 revision 原因。使用者提供的詞庫只協助定位支持句／事件主題，不直接加分。進場評估獨立保存；現有行情沒有確認分鐘 K、樣本外回測或校準，故只回缺項、「暫不評級」與進場信心「待驗證」。完整欄位見 [`news_evidence_rules.md`](news_evidence_rules.md)。
