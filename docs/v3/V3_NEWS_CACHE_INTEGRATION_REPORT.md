# V3 台灣與海外新聞研究保存、跨來源關聯驗收

2026-11-20（台北）。狀態：IN_PROGRESS／研究資料接線已驗收，歷史增量預測驗證仍受阻。未部署至 8125、未更動首頁、行情、原新聞來源或正式 MySQL。

## 本輪完成

新增 `archive_research_cached_news`，唯讀既有官方公告、Yahoo 及 Fed／ECB／BOJ／NVIDIA 快取，存入獨立研究 SQLite。公司使用現有公司主檔、正式名稱、別名與產業，不限原四檔硬編碼對照。公司版本與全體別名版本穩定識別，改變同批股票清單不會替未改變輸入的股票新增版本。

來源使用範圍見 `V3_NEWS_SOURCE_POLICY.md`。Yahoo、BOJ、NVIDIA 及未符合 ECB 原始發布路徑的內容只存 metadata，不讀／重評 Yahoo 摘要或既有分數。官方公告與可核對範圍的官方原文才進入本輪規則。研究庫沒有保存文章全文或標題，只有來源識別、原文／證據雜湊、發布及研究取得時間、公司關聯、主張狀態、證據及規則版本。

匯入以實際研究取得時間作 available_at，未把本機今日讀到的快取當成幾個月前已知資料。快取時間若在執行時點之後會跳過並記原因。資料寫入只發生在獨立 SQLite；匯入命令沒有 HTTP 抓取或來源同步。

## 跨來源事件帳本

新增 `research_news_identity` 與 `research_news_story_link`：

- 依同公司／市場的同一原文資源，或同發布日、相同實質內文雜湊建立關聯。不用標題相似度猜測同案，不把不同公司合併。
- 關聯有獨立 available_at，今天才發現的同稿不會改寫昨日的分組。歷史查詢採同一讀取交易快照。
- 保留原始 story_id 與所有修訂，不改寫既有事件。A→B→A 內容恢復仍是新版本。
- 以固定首見節點連結，每份新稿至多建立必要的連線，避免十份轉載產生全部兩兩配對。
- 新關聯改變特徵的 input_sha256／source_cutoff，但不提高事件權重。

本次真實資料 **沒有找到符合保守條件的跨來源同稿對，story_link 為 0**；未製造新聞來示範合併。跨來源十份同稿合為一件、權重不增加、過去時點不變，均以隔離資料驗證，沒有混入正式快取或真實研究庫。

## 新聞特徵與更正

最終版本 `news-story-baseline-v3-linked-corrections`，舊 v1、開發中 v2 快照保留：

- `candidate_story_groups` 為全部候選群組；全部證據不足的 metadata 群另列 `unverified_identity_groups`，不冒充可核實獨立事件。
- 方向只採直接相關、強／中證據及可用規則分數；有事實但沒方向與「中性」分開，缺方向仍為 null。
- 同一事件只取一份權重，轉載數不能灌高分數。來源數只是描述，不是信心或上漲機率。
- 可信否認／撤回會移除舊方向，較晚取得的舊稿不能恢復。只有較晚、強證據的正式新確認才可重新評估。
- 可信否認即使缺發布時間，只要已取得且與原事件可追溯，也撤回原方向；不因日期缺漏繼續採用舊利多。
- 無可信關聯的更正不憑關鍵字硬併；未知發布時間本身不能產生新方向。

## 實際本機資料

2026-11-20 10:22:10 台北完成六檔上市股匯入，處理 197 筆、新增 197 筆；10:22:12 重跑新增 0。10:22:14 上櫃 6488 另處理／新增 20 筆。這些是研究取得時間，來源發布時間分開保留。

六檔上市觀測包括官方公告 11、Yahoo 公司範圍 metadata 66、海外文章按六檔映射 120。海外實體原稿為近七日 20 篇，分別 Fed 1、ECB 6、BOJ 6、NVIDIA 7；加入第七檔後多 20 個個股範圍觀測，不代表新出現 20 篇新聞。

| 股票 | 最新來源觀測 | 候選群組 | 符合證據門檻的去重事件群 | 可採方向事件 | news_score |
| --- | ---: | ---: | ---: | ---: | --- |
| TWSE 2330 台積電 | 40 | 40 | 1 | 0 | null |
| TWSE 2881 富邦金 | 38 | 38 | 7 | 0 | null |
| TWSE 2882 國泰金 | 37 | 37 | 3 | 0 | null |
| TWSE 2603 長榮 | 23 | 23 | 1 | 0 | null |
| TWSE 2618 長榮航 | 24 | 24 | 1 | 0 | null |
| TWSE 1216 統一 | 35 | 35 | 4 | 0 | null |
| TPEX 6488 環球晶 | 20 | 20 | 1 | 0 | null |

各股的一件海外事實來自同份 Fed 發布，只列全球背景，不代表七件全球新聞。其餘符合事實證據者是公司公告，當前內容沒有通過方向條件。新聞篇數多不等於利多或高進場信心。

可核對實例：[Fed 公布 2026-10-27–28 FOMC 會議紀錄](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261118a.htm)。原始頁本輪開啟成功、標題相符；發布 2026-11-18 14:00 EST，即台北 11-19 03:00。這是會議紀錄發布事實，目前未建立對七檔公司需求、成本或融資的具體傳導，故不給個股方向。匯入本身只讀既有快取；另行原文查核不等於新排程同步。

研究庫保留 419 個修訂列，最新公司範圍觀測為 217，識別列 224、實際關聯邊 0、特徵快照 19（含舊版）。419 不是 419 件獨立新聞。開發中先行匯入與穩定公司版本修正保留為不同版本，沒有刪除或覆寫。

最終七檔 v3 特徵首次新增 6+1，固定同一 as_of 重跑上市六檔新增 0。先前五份 v1 及七份 v2 快照仍在。

## 可重現命令

```powershell
.\work\v3-qa-env\Scripts\python.exe manage.py archive_research_cached_news `
  --archive work/v3-news-observations.sqlite3 --exchange TWSE `
  --symbols 2330 2881 2882 2603 2618 1216 --execute
.\work\v3-qa-env\Scripts\python.exe manage.py archive_research_cached_news `
  --archive work/v3-news-observations.sqlite3 --exchange TPEX --symbols 6488 --execute
```

預設乾跑不建立研究檔案，--execute 才寫入；每批最多 50 檔、10,000 個觀測，超限明確拒絕。以 `build_research_features` 的 --as-of 指定含時區、六位微秒時間，可保存並重跑驗證去重。

## 實作與證據

新增 `research_news_links.py`、`research_news_import.py`、`archive_research_cached_news.py`；調整研究儲存及特徵模組，未修改 Django schema。新增三份測試，涵蓋十稿去重、關聯知悉時間、原子回滾、跨股、長榮／長榮航、標題不變性、來源權限、否認、日期缺漏、版本恢復及批次範圍不觸發重算。

- 全套 **396 passed、51 skipped、10 warnings，14.17 秒**。
- 日誌 `work/pytest-v3-news-current-11a37d172e784df88207f537df630d3a.log`；51 項一次性 MySQL opt-in 測試未執行。
- 最終匯入 `work/v3-news-cache-final-13b7a97247254bc8bdd25377e964d078.log`。
- 最終特徵 `work/v3-linked-features-final-24ffee5c01da42099d18359ad7dd5b23.jsonl`。
- 稽核 `work/v3-linked-news-audit-final-2cd1e3c237f9470591e7bff7ff43d12b.json`。

## 未完成

本輪完成研究資料接線與明確可驗證的去重，不代表 P4 的 price-only／price+news 消融已完成。現存新聞首次取得仍太晚，無法支持夏秋 OOS 的當時可得資訊。尚需來源完整性／無新聞日紀錄、可追溯的跨網址更正引用、價量法人與新聞的完整特徵融合、合法較長 PIT 歷史及足夠樣本。僅以相同標題、同一公司／產業或相近日期猜同案未實作，以免錯併。

原網站 8125 的新聞與首頁未部署本研究規則，沒有做新的實站 UI 驗收，也未改模型權重、勝率或推薦。後續繼續安全工程，不能以目前 null 分數宣稱新聞沒有預測價值。
