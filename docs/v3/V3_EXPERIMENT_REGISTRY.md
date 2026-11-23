# V3.0 實驗登錄

## EX-20261120-V3-STATUS：唯讀狀態與門檻重算

ENGINEERING_ONLY，v3-reported-gates-v1。讀實際15 artifact、兩評估的舊門檻均不通過，其餘未有本入口完整連結評估；發布0。七股8125HTTP狀態驗收、14請求中位52.41ms／最大81.59ms，非畫面延遲。3.10／3.12.14各476 passed，未新增策略績效。報表摘要測試全過的案例是隔離fixture，仍不授權服務；完整狀態機未完成。見 V3_STATUS_API_ACCEPTANCE_REPORT.md。

## EX-20261120-OFFICIAL-FEEDS：官方研究資料接入

ENGINEERING_ONLY／P5 BLOCKED_DATA。解析版official-research-open-data-v1；四個已核對特定政府開放feed，HTTP200共119觀測，重跑0請求。105預告／參考、14 TR收盤；open與完整行動證明均未造，真實長模型0。452 passed，含原子run及stale worker防護。來源、時間、SHA與6488未來預告例子見 V3_OFFICIAL_FEED_INTEGRATION_REPORT.md。不登錄為已驗證預測模型。

## EX-20261120-LONG-PIT：時點特徵接合

ENGINEERING_ONLY／真實訓練BLOCKED_DATA。版本long-pit-components-v2-diagnostics，1,987快取公司、兩官方年度日曆、七檔不可覆寫快照；首次6+1、重跑0。七檔均缺價格窗口與公司行為完整性，向量null，真實長標籤／長模型0，沒有報酬或機率結果。新聞獨立解釋，未加入baseline向量；局部完整性撤回有版本與可得時間。13項新測試，全套438 passed。詳見 V3_PIT_FEATURE_ASSEMBLY_REPORT.md及work/v3-long-pit-summary-20261120-143442.json。

## EX-20261120-LONG-CORE：長期核心及資料準備

ENGINEERING_ONLY／實際訓練BLOCKED_DATA。版本 long-total-return-raw-cash-v1、long-sector-ridge-v1，126／252交易日分開；現金權益不再投資，raw價不得重複加調整股利。公司行動完整性不可推定，未成熟／不可執行／零碎股缺價會停止。Ridge L2=1，50列／30訊號日／3不重疊窗口、成熟標籤purging及7曆日緩衝；殘差下行代理未校準。

只有隔離資料訓練測試，沒有真實模型或績效。實際26股6,239價格journal首見為本次取得，重跑0。126日名目1,277條／1時間窗口，但PIT0；252日0。真實action／coverage／long labels皆0；財報9列缺正式公告時間。詳細口徑及產物見 V3_LONG_MODEL_PROTOCOL.md、V3_LONG_RETURN_CORE_REPORT.md。

## EX-20261120-NEWS-01：多來源快取及有效時間關聯

工程驗收，無預測績效。官方公告11、Yahoo scoped metadata66、海外20原稿按七股映射140，共217最新觀測；修訂419、身份224、實際關聯0。十稿合一、標題不變、否認與未知發布日等以隔離資料驗證。來源未核實分析權限者metadata-only，七股eligible_events=0、news_score=null。v3特徵首次新增6+1，固定as_of重跑新增0，v1/v2保留。規則、查核及產物見 V3_NEWS_CACHE_INTEGRATION_REPORT.md／V3_NEWS_SOURCE_POLICY.md。未做price-only與news消融，不宣稱新聞權重或勝率。

## EX-20261120-LIMIT-02：凍結條件效用選擇器

RESEARCH_ONLY。規則先寫 V3_LIMIT_SELECTION_PROTOCOL.md，候選 cutoff=2026-04-01，選擇器驗證 cutoff=2026-07-23；risk penalty=.5、30 日期／10 假設成交、10 條件觀測區塊／500 draws／seed20261120、效用下限>0。訓練1,859列；63群組×3候選=189統計，151效用不過、38樣本不足；較晚1,837列全等待。沒有獲利率可報告，也不是未看過的 final holdout。

模型 fc90d760716090db8f8f1dfa82c82e68920ddf192d27d5a558be6cc483d111b8，登錄 conditional-limit-utility／20261120-r1／horizon1。全部重訓／決策重播一致，登錄新增1、重跑0、25檔重載一致。來源、產物及命令見 V3_LIMIT_SELECTION_REPORT.md。未修改門檻重用測試以求通過。

## EX-20261120-LIMIT-01：固定單日限價共同樣本比較

RESEARCH_ONLY。25 檔，2026-07-23 cutoff，1,837 筆共同 OOS；資料 SHA 0e1a58d335440dd859a6901ae45eb5ddcbafdd16d9684dac2ef93d4ba5df7577。成本 ordinary-wholefee-limit-v1（整元費用／稅、1,000 股）。比較開盤、舊 ATR、新 ATR、固定折價 .5%、cutoff 前訓練的 25% 低點分位數；未選用 OOS 調參。10 訊號日區塊、500 次、seed=20261120。所有假設情境平均收益負；嚴格模式缺交易限制資料。參數／來源／逐筆證據與實際檔名見 V3_LIMIT_ORDER_COMPARISON_REPORT.md。未建立已驗證模型或替換原研究。

更新日期：2026-11-19（Asia/Taipei）

## EX-000：legacy minute-entry-v1 摘要

- 狀態：ARCHIVE_ONLY
- 樣本：49 列，訓練 34、保留 15；2330；2026-10-29 至 2026-11-18。
- 限制：存在分鐘 K 時間切點錯位、未扣完整成本、逐列 PIT available_at 未知。不得當作樣本外模型績效。
- 對照：本輪修正後尚未以同一資料重跑；沒有前後績效差異可報告。

## EX-001：P0 時間邊界與成本程式迴歸

- 狀態：PASSED（程式/隔離測試）
- 測試：10:30 決策排除 10:30–10:31 未收 K；next entry 必須是決策後第一根正成交量 K；共享比例成本套用。
- 不能推導：投資獲利、勝率、交易策略改善。

## EX-002：3/5 日價格特徵 Logistic/Ridge

- 狀態：RESEARCH_ONLY，2026-11-19 初次重現。
- 資料：本機 MySQL 8.4.11 聚合快照中的 25 個未調整 Fugle 日 K series，2025-10-14 至 2026-11-19；完整資料品質與 OOS 結果見 V3_P2_REPORT.md，聚合 JSON 為 work/v3_p2_research_20261119_r5.json。
- 訊號：收盤後計算 1/5/20 日報酬、20 日波動、SMA20 gap、量比及量缺旗標；假設次一可用 session open 買進，signal_date+h 收盤退出；先扣 P0 的比例估算成本。
- 分割：擴張訓練，最近 30 個 signal session 校準，下一個 20 session 測試；訓練與校準標籤需於下一區段前成熟。每個 horizon 有 6 個測試 fold。
- 結果：3 日 Brier 0.24467 對訓練基準率 0.23529；5 日 0.26069 對 0.24265。樣本外淨平均報酬均為負，校準 ECE 均超過 5%，未通過發布門檻。
- 限制：未調整日 K、逐列 available_at 缺失、開盤價成交未模擬排隊/容量/漲跌停，成本不完整。不能發布個股獲利機率。

## EX-003：新聞增量價值

- 狀態：BLOCKED（歷史 PIT 新聞不足）
- 比較：同日期、同股票、同成交假設下的只用量價與量價加新聞模型。以 point-in-time 新聞版本建立特徵；報告樣本數、期間、淨報酬、尾端風險及不確定區間。
- 證據：截至 2026-11-19，本機新聞首次取得集中於 2026-11-18 至 19，不能還原 P2/P3 早期 OOS 日期的事件集合。見 V3_P4_REPORT.md 及 DATA_COVERAGE_REPORT.md；不得按 published_at 倒填。

## EX-004：next-session-zone-v1 隔日區間

- 狀態：RESEARCH_ONLY，2026-11-19 初次共用日期切點回放。
- 規則：前一日 14 日 ATR，買入區間為前收盤價減半 ATR 至前收盤；合法 tick 向下量化。開盤低於區間視為觸及但取消，不當作成交；開在區間內用開盤價，從上方穿越區間用上界作 plausible fill。
- OOS：25 檔，267 個觀察交易日，固定共同切點 2026-07-23；1,837 個隔日計畫、1,510 次觸及、1,427 次 plausible fill。10-session moving block 95% 區間及每檔期間見 V3_P3_REPORT.md。
- 結果：plausible fill 成本後平均報酬 -0.804%，區塊 bootstrap 95% 為 -0.969% 至 -0.486%；沒有支持此規則可獲利的證據。
- 限制：日 OHLC 無法證明排隊、成交量容量、漲跌停可成交；日 K 未調整，缺逐列 PIT available_at，成本模型不完整；既有產品顯示不因此標為 V3 已驗證。

## EX-005：6/12 個月基本面模型

- 狀態：BLOCKED（PIT 基本面不足）。
- 現況：`holding_analysis.py` 顯示最新月營收、損益、估值及股利的描述摘要；MySQL 只有 1,986 筆 ready 現況快照，fetched_at 集中在 2026-11-19，無法建構過往訊號當時可得的財報版本。
- 不輸出長期報酬、勝率、目標價或推薦級別。解除阻塞條件見 V3_P5_REPORT.md。

## EX-006：產品發布閘門

- 狀態：BLOCKED（P2/P3 未達驗證門檻，P4/P5 無法驗證）。
- 決策：保留研究結果與規則摘要，不將模型預測或獲利機率接入正式產品 API/UI。發布前條件見 V3_P6_REPORT.md。

## 固定報告規則

EX-002 的 3／5 日實際評估報告已登錄於 work/v3-model-registry.sqlite3，版本 p2-20261119-r5，狀態 research_only。model_registry_status 可查報告及 manifest SHA-256。這些登錄列為 evaluation_report，尚未保存可執行的標準化器、模型權重與推論產物。

不因測試結果而臨時調參後重用同一測試期間。模型/特徵/標籤/成本/分割方法任何改變均新建實驗 ID。未達樣本數與校準標準時，預測信心標示「待驗證」。
# 2026-11-21 前瞻研究模型工程

新增daily-prospective-shadow-v1與固定舊Logistic／Ridge／calibration配方，來源／時間戳／manifest與凍結fold分開。**真實新fit=0、前瞻登錄模型=0、真實新預測=0**；實際七檔PIT輸入皆受阻，詳見 V3_PROSPECTIVE_SHADOW_CORE_REPORT.md。本輪合成fixture fit僅用於隔離工程回歸，不列入真實研究績效，不重開原P2 holdout、不調參。原模型registry與研究來源SHA維持不變。



## 2026-11-23 02:52 補充路線圖步驟1有限基準收尾

已完整逐節讀取補充路線圖2026-11-23.1（SHA b1e99f35763514052b134cc6a8def2d44112793d4759ab084056df3200b74261）。本輪實際執行 `work/v3_2330_baseline_acceptance.py` 兩次，最後exit=0；未fit、未修改模型或資料來源。第一次新驗收器曾把所有已知缺口一律排除，以及以未正規化UTC字串接成員資料；查明來源後修正驗收器，沒有改原結果迎合檢查。

**步驟1：DONE_VERIFIED，統計RESEARCH_ONLY。** 既有2366筆訊號／期限列唯一；合格A=1110/1106，訓練695/693、驗證183/181、真正校準40/38、已曝光2026歷史評估168/164。各層資格仍分開，B/C=0，predictive_edge_verified/servable=false。使用原逐筆資格、raw候選validation.json與registry，原API/新API全量結果逐筆與所指版本一致，原registry檔SHA前後不變。沒有再fit或開校準搜尋。

新增 `work/v3-2330-baseline-acceptance/qualification.csv`：symbol、signal、feature_asof、entry、label_end、label_mature_at（沿用現金標籤available_at，未證明券商款項交割）、分割成員、使用旗標、排除、purge原因、來源/特徵/標籤/模型版本與資格。比較表與資料manifest在同目錄acceptance.json，原模型/raw/訓練頻率/訓練動能同日期同標籤。

**差異處理：** 2023-12-08有42個特徵窗口列受官方收據缺日影響，這些未進A；8個持有窗口列使用完整Fugle來源結算路徑，保留來源與回補時間，不混接官方路徑，故可保留。2026-07-10涉及40個特徵窗口、8個持有窗口；10-23涉及38個特徵窗口、8個持有窗口，納入A皆0。上述窗口計數跨3/5期限且可重疊，不能相加當獨立股票日；原各1183分母保留。不猜休市、不補價。精確成員既有證據 `work/v3-2330-raw-candidate-20261123T012815/validation.json` 已覆核，未重跑校準比較。

**步驟2：IN_PROGRESS。** 已有研究結果API查閱；讀碼確認既有daily_prediction/shadow/governance/evaluate仍只允許先前prospective full-cash artifact。raw候選為evaluation_report，且absolute契約、價格限定的量缺值策略與full-cash/全量日量特徵不同，不能直接將其改名shadow或繞過guard。固定成本profile及tick版本目前僅核實至2026-11-20，不能默默套進未來持有期。下一項為最小版本化runtime/target接合及明確blocked/skip、歷史重播、既有job依賴接線；不解除原contract或正式發布門檻。自然20:00預測與首筆成熟結果仍PENDING_OBSERVATION。

**步驟3：尚未執行新fit。** 已先凍結有限實驗協議 `work/v3-2330-bounded-improvement-protocol.json`；C0原L2 .5/1、C1固定5/10，2023下半年/2024上下半年內部前推，真正label_end+5交易日embargo；C2無核准新增歷史特徵版本而BLOCKED_DATA，不新增抓取。判準、資料角色、相依區塊區間及最大組數已先記錄，2026不作選擇。待步驟2工程驗收即執行，不等待自然觀測成熟。

正式MySQL無寫入、migration、授權更動或新worker啟用；本輪僅本機研究只讀盤點、逐筆派生報告、API GET及協議封存。最近相關72 passed仍引用其原log，本輪沒有冒稱新全套回歸。主目標及補充步驟1→2→3持續執行中，不宣告P6或全部目標完成。


## 2026-11-23 03:11 補充路線圖步驟1～3實跑

步驟1基準收尾DONE_VERIFIED/RESEARCH_ONLY，2366列明細與API一致。步驟2真實資料歷史predict→save→evaluate、重跑0通過，已接既有shadow/absolute結算/查閱；自然推論仍因成本contract只涵蓋至11/20而BLOCKED_DATA、自然預測/成熟PENDING_OBSERVATION。既有20:00任務仍model-free，未暗中啟用raw配置。步驟3已執行預凍結C0/C1共36fit，3/5日三fold皆小幅改善，配對Brier/LogLoss區塊95%上界<0，可保留研究挑戰者；C2無新增合格PIT版本而BLOCKED_DATA。未新評2026、未發布、未覆寫模型。

完整QA兩Python各1004 passed/52 skipped，最後查閱guard改動各33相關passed；正式MySQL唯讀1、29表筆數不變，Fugle/研究API HTTP200。所有研究局限及真實命令在docs/v3/V3_ROADMAP_2330_BATCH_REPORT.md；證據work/v3-2330-minimal-observation與work/v3-2330-bounded-experiment-3ad8687c9bb8。整體Goal仍IN_PROGRESS，不以補充小批次取代原P0～P6。下一步未來成本版本與既有任務選擇接線，不再開新搜尋輪。


## 2026-11-23 04:02 未來成本、官方暖機與C0/C1並行研究接線

已核對留存TWSE/MOF原件，新增11/23～12/31研究成本/tick版本，原經濟參數與歷史target不變；兩期限preflight已無成本缺項。官方最新日線明確連接既有官方批次暖機，價差衝突拒絕；新取得TWSA事後休市證據只append真實取得時間，未重算舊2026。21日預覽現在只缺尚未發生的11/23日K。

固定C1 5/10在原訓練成員共6fit、0校準器，2025分類損失略改善但Ridge RMSE略變差；未新評2026。C0/C1×3/5共4研究runtime接入既有20:00配置，30天有限shadow、不發布。21:00接入原Composite action/conditional session證據，修正不能只讀coverage漏事件的adapter。任務定義未改、配置有備份；實跑waiting/no_inputs、0自然預測與結果，不能宣稱自然端到端完成。

兩Python完整各1017/1017 passed、52 skipped、10 warnings；正式MySQL唯讀1、29表筆數不變。8125十三項HTTP200，真實Fugle/搜尋/熱門/歷史/新聞/研究API保留，無新視覺驗收。詳見docs/v3/V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md、work/v3-parallel-live-evidence.json及v3-parallel-activation-evidence.json。原Goal IN_PROGRESS；下一步原P6自然資料到站/成熟證據與其他P3～P5獨立缺口，不追加校準或2026調參。
