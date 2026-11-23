# V3.0 決策紀錄

## 2026-11-22 10:44 唯讀共用配額與真實38根日K入庫

本輪已將唯讀網站與研究 Fugle transport 接到同一本持久控制檔：沿用既有配額／間距／活躍股設定、承接先前限制、完整60秒交接隔離及跨程序 request lease；缺檔或政策不符拒絕外連，不自動重建配額、不重試股利403。正式 ProviderControl 不寫入。兩個實際程序共3次出站（歷史2、報價1），8125十二項API最終全200／唯讀標頭，2330仍為FugleRestProvider，最後成交11/20，取得時間今天10:38:35。

兩檔2330／6488原10/23～11/20請求都HTTP200但缺10/23，父工作維持partial；將已取得、來源SHA／代號／市場驗明且完整的10/27～11/20十九日區段，各19根以原batch／游標離線入庫，額外HTTP0。沒有將子區段當成完整21日暖機。研究日K由8,250增至 **8,288筆、1,969檔、2025-03-03～2026-11-20**；本輪新增2025資料0、真實2026資料38，first_seen／available用今天實際處理時間，不回填歷史。直接Fugle來源各19根，仍缺10/23與尚未發生的11/23；其他價格來源分開，沒有拼接。

合格首次訓練特徵0、精確現金樣本0；3／5日已保存ready／pending／blocked各0／0／0，archive仍未建立。首次新契約真實訓練與獨立OOS未執行，舊負結果與15筆registry不變。完整公司行動、交易限制、成交成本與PIT證據仍欠缺；保持 **IN_PROGRESS／RESEARCH_ONLY／servable=false**。

Python3.12.14／3.10.11、Django5.2.18各 **870 passed、52 skipped、10 warnings**（596.47／622.68秒）；目標51 passed，公開網路guard marker0，MySQL opt-in本輪未跑。Django check通過、migration無差異；正式native readonly=1、29表筆數不變。保留初輪QA的301環境錯誤、交接期quote503、輔助程式誤讀日曆欄位而在HTTP前失敗的證據，沒有僅以exit0冒稱來源成功。

完整報告：`docs/v3/V3_SHARED_READONLY_CONTROL_REPORT.md`；機器證據：`work/v3-shared-control-final-evidence-20261122.json`。既有9個Windows工作保留，本輪未新註冊。**20:00工作仍選官方價格來源，未自動使用本輪Fugle資料；定時Fugle增量／明確來源接線仍未完成**。evaluate仍缺observed輸入、retrain仍blocked_data；不以手動38根入庫宣稱排程端到端通過。下一步優先完成同來源增量與20:00觀測接線、獨立標籤archive及必要結算證據，沒有擴大搜尋平台。

以明示唯讀模式的持久後端承接原ProviderControl配額政策，避免開啟正式寫入或另起空配額。原不完整窗口保持partial，只保存可獨立驗證的連續來源區段，且不將其用作合格21日特徵。來源不可用不改Fixture；不為研究成功改標籤或發布門檻。


## 2026-11-22 每週證據與 QA 網路邊界

週報只做營運／來源證據，不以版本列數推導訓練樣本或預測有效性；缺失／壞 archive 為 null／unavailable，不補零。相同週與輸入共用內容雜湊版本，原子發布、不覆寫；metadata 不輸出 job plan／result payload 或未核實狀態文字。沒有合格固定參考／成熟結果，漂移與紙上績效必須維持 not_evaluated。

發現舊隔離測試對固定冷卻的依賴會跨日失效，因此修復臨時控制時鐘並加入獨立子程序傳輸阻擋。金融 fixture 原時間／價格／標籤不改；失敗與兩次臨時來源請求如實保留，不計正式研究。最終全套另由 QA-only guard 阻擋外網，沒有對正式網站安裝 sitecustomize 或改 PYTHONPATH。

原生工作沿用登入／接電條件，沒有為驗收偷偷修改週日時程或機器時鐘。另用可移除的一次性工作驗證相同 action 自動落檔；把一次性計時、正式手動啟動、未驗收的正常週期與休眠分開報告。

未來暖機接線另須核對來源：20:00 worker 固定官方日線，現有 Fugle 快取身分獨立。不得藉改來源名稱或混接量能，將歷史或未完成資料變成合格特徵。

## 2026-11-22 最小依賴拆分與排程啟用

採獨立 absolute target 核心與 adapter，解開不必要的基準共同依賴，保留原超額目標／原研究結果；不因新版本而跳過完整行動、成交限制與 PIT。尚無合格樣本，未把新版本混入現有資料集或模型。

依使用者持續完成 P6 的指令，註冊四個本機唯讀維護工作，日結算／月候選檢查各市場分開、與查價及 20:00 保存分離。當前來源／成本明示未配置，缺資料記 journal 而不訓練；不能把工程執行 exit 0 宣稱模型驗收。原四工作不改。採 InteractiveToken、StartWhenAvailable，沒有保存登入密碼或變更機器服務安全政策；未登入及自然休眠恢復尚待驗收。

## 2026-11-22 最少來源與獨立 absolute 目標審查

採使用者新指令：來源足夠立即訓練、不因缺一類資料無限擴展網站。FinMind 僅兩筆免費 DividendResult 小範圍查核，PriceLimit／Suspended 文件要求會員且目前無憑證，不呼叫／不購買；未展開 TEJ／FinLab／CMoney。官方歷史頁面可見起點與 OpenAPI 實際覆蓋分開，403／工具缺件不代表官方無歷史。

同意評估新版本 absolute_net_return，保留舊含息超額目標；不得混訓或跳過公司行動、可交易性與費稅。現有 shared label 路徑確實把含息基準當絕對報酬的先決條件，但拆分不能消除另外三個缺口。本輪尚未改目標。公告金額顯示精度與 vendor 結果差異仍待核算口徑查核，不判錯或擅自抹平。

P6 先完成無 provider／ORM／publish 的 evaluate／retrain 入口，沿用原核心與不變門檻。不可變候選綁資料與程式 SHA，沒有獨立 OOS 不取得正式資格。Windows 自然排程啟用／來源與成本設定是另一關卡，目前未註冊新任務；真實 command run 的 job 記錄不等於市場資料或績效。

## 2026-11-22 用已授權分鐘指數補含息端點，不改精確標籤

官方目前提供的 TR feed 僅收盤，但 Fugle 文件明確列 IR 報酬指數可查歷史分鐘。已實測 IR0001／2025-03-04 回 271 根，將 09:00 open／13:30 close 作 TWSE 分鐘精度含息基準，保留原始回應與實際取得時間；這優於推估／前收替代，也不需要移除現有目標的含息要求。只開固定代碼及原始網址白名單，禁止把 TWSE 當全台灣或 TPEx。未把新取得歷史資料當過去可得特徵。

股利實際 403 後沿用共享冷卻至 03:24:16，不試資本變動或換帳號。私有配額合併前輪結束狀態，不重設未到期額度；並非可常駐重複初始化的配額替代品。公司行動與歷史 PIT 仍缺，首次精確目標訓練／發布繼續關閉。既有目標、成本與負績效不變。

## 2026-11-21 研究影子與正式模型分開

新前瞻schema維持獨立模型類型，不修改舊fold可用日期。沿用原七項價格特徵及固定Logistic／Ridge／校準參數，只抽共用特徵函式，保留原基準。新類型可在資料／時間守門後進research shadow；不以缺乏OOS合格為理由阻擋安全的研究收集，也不把research shadow當成已驗證。publish仍缺完整資格、正式serving runtime及批准，拒絕理由分別列明。

保留訊號與實際推論／資料收到／建立時間，五分鐘窗防止事後補寫。影子輸入必須從保留價格與日曆重算，裸向量或聳動摘要不能當證據；未知歷史availability不回填。7日生效延遲／31日模型存活／5分鐘訊號窗是運維防護，不是金融效果參數。SHA與時間校驗不認證資料來源、成交或成本標籤，發布仍須另審。當前七股缺資料，因此只交工程與blocked證據，不產生真實模型或預測。

## 2026-11-21 候選控制台帳與前瞻界線

候選審查採獨立SQLite append-only事件，不修改既有registry或將舊research_only旗標改validated。原政策文件及模型／manifest hash永久綁定，CAS與請求ID處理競爭／重試；API按紀錄時間as_of讀取。SHA鏈不等於簽章，外部清單保留chain head。現有fold只能做凍結期間回放，拒絕解除日期來假裝前瞻。當前shadow／publish受阻，review通過也不等於qualified；安全rollback只停用控制紀錄，恢復舊合格模型待後續完整runtime／審核。真實15產物全未獲完整發布資格，不改原回測或為達門檻重訓。今日服務不可連線不妨礙隔離工程，但不能引用昨日瀏覽器結果作今天實站證據。

2026-11-20狀態API：新增獨立/api/v3，不更改v1語意。舊研究fold不是可用於今天的模型，報表布林通過不能當發布許可；重算原門檻，即使摘要全過仍缺PIT／封存holdout及核可，輸出null。歷史metadata同時按訊號及實際紀錄時間篩選，長特徵不借給短期。查明隨附3.12.14並獨立補驗，雙版本476通過；只重載已核對的網站程序，保留原新聞worker。完整狀態機與UI另續做，不宣稱本輪已完成P6。

2026-11-20官方feed：只接已核對特定政府開放資料集，不把全站條款／可讀schema當所有資料授權。預告、參考價、實際公司行為分開；TPEx每股現金與息值欄位分開；raw配股率不猜股數因子。TWSE TR只有close，寧可blocked也不填成open。原始資料版本在獨立研究SQLite保存，成功12小時冷卻、不碰原行情帳號配額；Windows排程仍待核可。119真實觀測不當訓練績效。

2026-11-20 PIT組裝：先保存現在實際取得的公司與年度日曆，不把來源日期當研究已知日期。61根已完成日K與公司行為完整性均必需，缺日不補值；局部撤回證明亦保留版本依據與時間。月營收／TTM缺值用mask，金融不用製造業margin。新聞僅解釋，不偷偷加入凍結Ridge向量。實際七檔都blocked_data，維持不可服務；v1試組裝保留，最終採v2-diagnostics。

2026-11-20長期：先實作可測試的現金權益標籤與模型核心，不用未調整價格假裝總報酬，也不把當前年度股利擬議當已發生除息。126／252交易日代理與精確曆月分開。金融及非金融分組，成本／標籤政策不混用；下行殘差不叫已校準分位數。真實資料缺PIT及完整行動／基準，實際模型0。新增快取價格journal不回填取得時間，舊25檔研究保持凍結。

2026-11-20新聞接線：保留所有既有來源，研究層以逐項核對的權限範圍處理，未知者只讀metadata，不把既有分數當已授權分析。跨來源只用同資源或實質內文及發布日，關聯時間不可回填。否認後的舊稿不能恢復分數；缺發布時間的可信否認亦撤回。用新v3特徵保存語義變動，保留v1/v2。真實匹配0不造例子，七檔分數null不說成中性或利多。

2026-11-20 效用選擇器：用獨立較早候選訓練與較晚效用訓練，標籤須在驗證切點前成熟。選價不收未來結果；缺樣本或效用區間不高於零即等待，不能為展示掛單而挑負效用候選。實際1,837列全等待，保留結果，不降低門檻。新增 horizon=1／limit_selector_json 研究登錄，保留原日線模型及報告種類。JSON重現與登錄不是模型發布許可。

2026-11-20 限價：原 ATR 保留作比較，新建明確訂單契約與缺資料嚴格模式。日 OHLC 只作保守／樂觀／無成交情境，恰好觸價不算保守成交；全日低點只稱不利界限。分位數只用 cutoff 前成熟標籤，未因測試期結果改 q 或參數。全期含缺資料時不給可誤讀的整體收益；未成交現金 0 與未知 null 分開。比較均負報酬，不發布新推薦。

2026-11-20：保留舊比例成本模型，新增同入口設定版計算，先做固定 OOS 配對敏感度；不將新費用悄悄置入舊標籤或已訓練模型。因無逐日帳戶契約，只使用明確研究情境，限制價格級距版本於 2025–2026，未來更新需另行核實。所有情境平均負報酬，不以折扣選擇來宣稱模型有效。

更新日期：2026-11-19（Asia/Taipei）

## D-001：以實際程式碼判定現況

計畫書提供目標與階段順序；目前功能以工作區原始碼、設定、測試與可取得的執行證據判斷。README/TASKS 若與程式不一致，報告中列出差異，不據文件推定功能已實作或已驗收。

## D-002：不把舊績效當作 V3 證據

minute-entry-v1 的舊摘要有 49 筆樣本，且訊號切點及成本不完整。保存紀錄供比較，不用來聲稱勝率、期望報酬或模型可靠度。

## D-003：P0 成本為不完整估算

P0 共用比例成本假設為買賣手續費各 0.1425%、一般賣出證交稅 0.3%。未含券商折扣/最低費、法定整元捨入、價差、滑價及市場衝擊；只用於標示成本影響的估算，不作可交易績效。

## D-004：point-in-time 可得時間是模型門檻

K 線、公告、新聞及財報均需區分事件/發布時間和系統首次取得時間，且需保存更正版本。缺少可信 available_at 或版本時，不納入樣本外勝率主張。

## D-005：正式資料庫與外部排程受控

新增資料模型可先在隔離 SQLite 測試與 migration dry-run 驗證。正式 MySQL/MariaDB migration、資料回補、來源授權未明的抓取及 Windows 工作排程安裝，須先出具變更計畫並取得使用者確認。

## D-006：階段狀態使用證據標籤

PASSED 僅表示本階段定義的可驗收交付已達標；RESEARCH_ONLY 表示研究程式可重現但不足以支持預測效能；BLOCKED 表示外部必要條件無法安全取得；NOT_STARTED 表示尚未實作。部分完成不得標成 PASSED。
# 2026-11-20 狀態UI與驗收邊界

- 首頁V3採用獨立JS與一個overview聚合，沿用既有黑灰樣式與原生details；市場＋代號快取及請求世代防串股，保留原行情流程。
- 顯示狀態讀取、資料截至、歷史登錄等時間的真實含義；不以自動刷新時間冒充新模型評估時間，不發布未驗證機率。
- 8125瀏覽器驗收實讀V3與只讀搜尋；可能寫入正式資料的舊v1刷新由QA工具隔離並明示，不能宣稱完整真實行情回歸。隔離新版fixture測試與真實新聞／模型入庫分開。
- 新確認運維歸屬停止缺陷另列待修，不因UI驗收通過而將P6整體標完成。

# 2026-11-20 安全停止與證據保留

採用記錄PID＋精確建立時間＋執行檔，再以CIM驗命令／直接子程序與listener；不以「同埠Python」作歸屬證據。所有網站／新聞預檢完成後才停止，未歸屬保持紀錄，不自動新增worker掩蓋。CIM微秒精度與原record精確ticks分開處理；合法console host不終止。真實隔離Windows程序驗收補足mock無法識別的HasExited行為。8125本輪僅只讀預檢，沒有把修復測試轉成正式服務中斷。



## 2026-11-21 P6 Fugle 真實行情補充驗收

8125 已恢復 Fugle 真實來源，明確標示 MySQL 唯讀驗收；未發布 V3 模型。雙 Python 各 585 passed / 51 skipped / 10 warnings；真實瀏覽器 API 錯誤 0，1440/390/320 無水平溢出。休市日取得 2330 上個交易日 13:30 收盤價 2000 TWD。歷史／新聞保留舊時間，不假稱重新同步。正式背景寫入範圍待確認，整體 P6 尚未完成。詳見 [docs/v3/V3_FUGLE_SOURCE_ACCEPTANCE_REPORT.md](docs/v3/V3_FUGLE_SOURCE_ACCEPTANCE_REPORT.md)。


## 2026-11-21 前瞻到期結算核心與短標籤 v2

PASSED（隔離工程）：新增獨立、冪等、可追溯的影子到期結算；未成熟／缺資料不列勝負，成本修訂保留舊版，23 項新測試。短標籤 v2 補現金流與假設進出場時間；原長期版本保留。最終 Python 3.12／3.10 各 628 passed、51 skipped、10 warnings。真實七檔 ready_inputs=0、prospective model=0，本輪預測／訓練／真實結算均未執行，來源 archive SHA 未變。目標成本契約尚未對齊，結果 eligible_for_model_calibration=false；自動輸入 adapter／evaluate 批次尚未完成。正式 MySQL 未寫入，8125 唯讀 Fugle 模式不變。詳見 docs/v3/V3_SHADOW_OUTCOME_REPORT.md。整體 V3／P6 仍 IN_PROGRESS。


## 2026-11-21 精確成本模型目標與訓練接線

PASSED（隔離工程）：新增精確成本目標契約、來源證據重建資料列、JSON 訓練接線與影子／結算目標綁定。舊比例費用模型保留；不同成本或股數不混訓。新增 22 案，相關 74 passed；Python 3.12／3.10 完整回歸各 650 passed、51 skipped、10 warnings。真實七檔 ready_inputs=0、prospective model=0，本輪沒有真實訓練／新預測；來源 archive SHA 未變。目標相符只允許同定義研究比較，不是已校準或已通過 OOS。持有期成本／官方日曆 preflight 及自動資料 adapter 仍未接線。正式 MySQL 不寫入，8125 唯讀 Fugle 保留。詳見 docs/v3/V3_CASH_TARGET_TRAINING_REPORT.md，整體 V3／P6 仍 IN_PROGRESS。


## 2026-11-21 前瞻結果自動組建重訓資料

PASSED（隔離工程）：唯讀連結原預測、特徵、到期結果與日曆，自動形成精確成本訓練／校準 JSON。最新知識優先、同股同日去重、衝突不挑高收益、真實出場日期 purging；相同內容重跑不改檔，禁止覆寫不同版本。17 項新測試；Python 3.12／3.10 各 667 passed、51 skipped、10 warnings。真實 3／5 日預檢均因缺前瞻來源 archive 而 blocked_data，12 份既有研究檔 SHA 未變，未建空庫／訓練／發布。此路徑服務後續重訓，首次初始化仍需獨立於模型的標籤累積；整體 V3／P6 仍 IN_PROGRESS。詳見 docs/v3/V3_CASH_DATASET_ASSEMBLY_REPORT.md。


## 2026-11-21 無模型標籤累積與首次資料集

PASSED（隔離工程）：新增獨立觀測標籤，沒有模型／預測庫也可構建首次資料；區分當時觀測與事後重建，UTC 輸入先正規化再核算；未成熟／缺資料不計勝負，來源與股數目標須一致。16 項新測試；雙 Python 最終各 683 passed、51 skipped、10 warnings。真實 3／5 日預檢均 blocked_data，缺特徵／觀測標籤 archive；12 份既有研究檔 SHA 未變，未建立空庫／真實標籤／模型。自動來源 adapter 與作業排程仍待完成；Fugle 研究回補現行預算會寫 MySQL，不能繞過共享限流。8125 唯讀行情不變，整體 V3／P6 IN_PROGRESS。詳見 docs/v3/V3_MODEL_FREE_LABEL_REPORT.md。


## 2026-11-21 櫃買官方日線接線與格式重試

隔離工程：新增官方 CSV 解析、取得當時普通股主檔篩選、研究價格匯入與 dry-run 命令，來源不冒稱 Fugle，次日限價不當作當日限制。12 項新測試；最後 Python 3.12／3.10 各 695 passed、51 skipped、10 warnings，相關 26 passed。實際匿名試探 200／1020 列，但正式同步一次格式檢查失敗，journal 保留舊資料並退避至 19:37:08；立即重跑 requests=0。已修正 CSV 誤送 JSON Accept 標頭，真實原因仍待到期重試；未宣稱匯入成功。真實 promotion 預檢 0 列／blocked_data，研究價格庫 SHA 未變；正式 MySQL 唯讀與 29 表聚合筆數相同。8125 保留既有唯讀 Fugle，模型未發布；一次診斷重試等待中，不等同常駐排程驗收。整體 V3／P6 IN_PROGRESS，詳見 docs/v3/V3_TPEX_DAILY_DATA_INTEGRATION_REPORT.md。


## 2026-11-21 官方日線真實匯入與研究資料排程

真實資料：1020 列官方回應因 18 列「----」缺值標記曾整批失敗；保留兩次失敗、遵守退避，以同 SHA 回應離線重處理，requests=0／http_status=null，不冒稱新 HTTP 成功。實際匯入 883 檔上櫃普通股各一根 11/20 日 K，排除非主檔 125 列及不完整／零量 12 列；主檔 898 active，4804／8084／8291 本批缺席原因待查。原 6239 根逐列 SHA 一致，總 7122；重跑 0 新增、0 請求。

資料工作與 Windows 排程已接線；OfficialDaily 任務啟用，20:00 由排程服務手動觸發成功，退出碼 0，下一次自然時鐘 20:30 尚待觀察。本次只完成一類資料工作，其他特徵／推論／結算／重訓作業與完整歷史、公司行動、基準、新聞授權及統計資格仍待完成。16 個新增測試，相關 44 passed；安裝任務後修復 WhatIf 測試對實際專案未註冊的假設，改用臨時專案，未刪停真正任務。最後雙 Python 各 711 passed、51 skipped、10 warnings，266 檔來源 SHA 與最後測試版本一致。

正式 MySQL session 唯讀、29 表聚合筆數與基線一致；8125 API 顯示研究價格 7122、15 份模型產物／發布 0，2330 Fugle 休市快取 2000.00（最後成交 11/20 13:30、取得 11/21 14:00）。未宣稱本輪重新驗證上游憑證。noreload 程序尚未載入新日線來源 metadata；既有 p6-local restart 會走正常 worker 啟動，下一步須先補安全唯讀重啟再部署，不能用可能寫 MySQL 的流程。整體 V3／P6 IN_PROGRESS，模型 research_only。詳見 V3_PUBLIC_DAILY_JOB_REPORT.md 與 V3_TPEX_DAILY_DATA_INTEGRATION_REPORT.md。


## 2026-11-21 唯讀重啟修復、來源部署與時鐘排程驗收

已修復 p6-local restart 遺失唯讀政策並啟動正常寫入 worker 的缺口；增加明示 ReadOnlyAcceptance、沿用已保存 Python、啟動前驗證 Python／env、拒絕 provider 降級及已存在寫入 worker。正常模式保留原行為。7 項新增測試，相關 56 passed；最後雙 Python 各 718 passed、51 skipped、10 warnings，267 檔來源 SHA 與測試前一致。

實際停啟僅處理已驗證的網站程序，8125 重啟後 readonly=true、Fugle=true、新聞 writer 未啟動，正式 MySQL native readonly=1、29 表聚合筆數與基線一致。來源 metadata 已載入（5 類，新增上櫃日線 1020 列），研究價格 7122、模型產物 15／發布 0。2330 真實 Fugle 2000.00，最後成交 11/20 13:30 台北，11/21 20:28:53 重新取得；休市不是盤中新價。瀏覽器 1440／390／320 無溢出、0 頁面／API 錯誤，歷史 60 與既存新聞可讀但更新仍暫停。

20:30 未再手動啟動，依既定每日觸發、Task LastRunTime、退出碼 0 與對應日誌觀察到排程；下一次 11/22 20:30。Operational Event Log 原為停用，未啟用，非依 event 107 作證。兩次背景作業分為 20:00 服務手動觸發驗證與 20:30 自然時點；20:30 requests=0／inserted=0，不能冒稱第二次上游 HTTP 成功。新解析器下次正常 HTTP 取得仍待冷卻到期，模型及其餘作業／歷史覆蓋／統計門檻尚未完成。整體 V3／P6 IN_PROGRESS。詳見 V3_READONLY_RESTART_REPORT.md。


## 2026-11-21 上市官方日線與明確市場排程

新增 TWSE 官方 CSV，沿用既有網址與檔名日期驗證；政府資料集 11549 為每日、免費、OGDL 1.0，保留 attribution。實際一次 HTTP 200 取得 1393 列，日期／檔名均 11/20；匯入 1086 根普通股日 K，排除主檔外 306、不完整／零量 1。TWSE 主檔 1089／active 1088，本批含 active 1087，1808 缺席待查。原 7122 根逐列 SHA 不變，現在 8208；與上櫃合計新增兩市場普通股日 K 1969 根，並非多年歷史或可用訓練樣本數。重跑 0 請求、0 新增，可得時間為 11/21 20:56，不回填為 11/20 已知。

上市工作使用獨立 source-key／OfficialSource 與 TWSE 任務名稱；上櫃既有任務、設定與授權範圍不擴張。兩者共用原 provider／journal／退避及 ordinary promotion，來源不混入 Fugle。上市任務已註冊且排程服務手動啟動退出 0，下次 11/22 20:30；上市自然時鐘觸發尚未觀察。新增 9 案，相關 53 passed；完整雙 Python 各 727 passed、51 skipped、10 warnings，268 檔 SHA 穩定。

已按唯讀流程部署 8125，來源 metadata 共 6 類，價格 8208、模型 15／發布 0，2330 Fugle 真實休市價 2000.00、21:15 重新取得。正式 MySQL session readonly=1、29 表聚合筆數相同。未改模型、舊績效、前端或正式 schema；整體 V3／P6 IN_PROGRESS，歷史深度、主檔定期更新、公司行動／執行限制、其餘作業與統計驗證仍待完成。詳見 V3_TWSE_DAILY_INTEGRATION_REPORT.md。


## 2026-11-21 模型作業啟用前的排程時序差異

已核對 research_shadow.py 固定 20:00 訊號／五分鐘推論窗口，而 official_daily 現為 20:30；模型作業啟用前須先安排資料與有限重試窗口在訊號之前。不得回填可得時間或以成功退出碼宣稱完整作業鏈通過。詳見 docs/v3/V3_AUTOMATION_TIMING_FINDING.md。此項下一輪優先實作，整體 goal 保持 active。



## 2026-11-21 資料先於訊號與有限重試窗口

已實際調整兩個 owned official_daily 任務：每日 18:00 起每 15 分鐘檢查、最後 19:45，19:59 停止，預留 20:00 訊號。Windows 重複期間可能含終點，改用 119 分鐘避免 20:00 新啟動；原 20:00／五分鐘推論契約未改。新 reschedule 僅接受既有相符 action／設定／授權／來源與所有權，拒絕活動中任務，支援 WhatIf，私人 XML 留在 work。完整 Actions／Principals／Settings 節點與設定檔 SHA 前後相同；未改帳號、動作、來源範圍或 MySQL。

8 次是執行機會而非 8 次 HTTP；隔離測試中斷線僅 18:00／18:30／19:30 三次請求，Retry-After 三小時只有第一次，成功後同窗口也僅一次。既有 journal 決定請求與冷卻，未重設 quota。新窗口自然觸發尚待 11/22 18:00；晚恢復時 StartWhenAvailable 可能補抓，晚到資料仍不得回填進 20:00 訊號。

新增 5 案、相關 10 passed；完整雙 Python 各 732 passed、51 skipped、10 warnings，269 檔來源 SHA 穩定。正式 MySQL native readonly=1、29 表聚合筆數一致，8125 health／ready 正常；Fugle、模型及前端未變。此為 data_sync 的時序修正，不是 predict／evaluate／retrain 全部上線。後續先串接交易日、當日資料到站與錯過訊號的明確跳過，再接特徵／模型作業。整體 V3／P6 IN_PROGRESS。詳見 V3_DATA_WINDOW_REPORT.md。


## 2026-11-21 每日研究作業與真實排程執行

完成 `research_daily_prediction.py` 與預設乾跑命令 `run_daily_research_prediction`：以台北當日 20:00／20:05 窗口、官方交易日曆、事前公司主檔及單一市場官方日線建立特徵。每市場最多 2,000 檔，超限明確拒絕；21 個完整交易日不足則列缺項。八個來源／輸出 archive 必須分離。獨立 job lease、同日／設定結果共用、當日錯過不回填、逐股錯誤隔離與批次期限均已測試。模型由明確身份指定，不能用 holdout 選最佳模型；精確現金成本契約及未來持有交易日／費用有效期先檢查，再沿用 registry／governance／shadow 既有控制。沒有模型時僅保留合格輸入，不能生成機率或宣稱已預測。

新增兩個 Windows owned prediction 任務，分別 TWSE／TPEX，每日台北 20:00、Interactive／Limited、IgnoreNew、StartWhenAvailable、最長 6 分鐘，不需瀏覽器。實際排程服務人工啟動在 22:01，皆 exit 0；今天週六，journal 分別記錄 22:02:02／22:02:05 `closed`，新特徵／預測／HTTP／MySQL 寫入均 0。自然 20:00 觸發尚未觀察，下次 11/22 20:00；開機但未登入、關機與主機休眠仍有限制，晚恢復不能補造過去預測。目前模型清單為空，排程首版只啟用合格輸入保存／缺項紀錄；自動模型選用、evaluate、retrain 仍待串接，不宣稱四類自動化完成。

首次真實啟動 exit 1 暴露 PowerShell `@('--'+$name,$path)` 被解析成單一參數，尚未進入 Python 計算。已改成 `@("--$name",$path)`；新回歸在含空白目錄真正呼叫 Python argparse，先紅再綠。另兩次新增整合測試曾因測試使用錯誤的 append 方法／history wrapper 欄位失敗，已修正測試並保留紀錄；沒有藉此更改研究規則。最終 19 項針對測試通過，涵蓋 real SQLite／完整合成訓練→事前登錄啟用→精確成本推論／重跑 0 次／未啟用拒絕；所有合成樣本僅工程測試，非真實績效。

完整雙 Python 回歸結果見下方 log。全套收集後新增了上述一項參數測試，並只修正 scheduler；`source_delta_during_full_suite` 保留這兩檔差異及最終 274 檔 SHA。其餘來源一致，差異由最終 19 案重驗覆蓋；不能把全套數字寫成包含尚未收集的新案例。51 個正式 MySQL opt-in 明確未執行；10 個舊版 CheckConstraint 警告未消失。

8125 首頁、V3 model-status 與 data-coverage 三個實際 HTTP 回應皆 200。未改前端、Fugle／fixture 選擇或正式模型；本輪沒有新瀏覽器畫面驗收。正式 MySQL 使用 native readonly=1，29 表聚合筆數與來源驗收基線相同；僅新增獨立研究 job archive，真實研究日線仍 8208、沒有新真實訓練或預測。整體 V3／P6 IN_PROGRESS。下一步：來源到精確成熟標籤的型別 adapter、到期 evaluate、初始資料集與定期 retrain／治理；主檔更新、資料深度、公司行動／交易限制及其他模型驗證仍缺，不能以排程成功當成預測有效。

實際完整結果：

- py312: 750 passed, 51 skipped, 10 warnings in 451.51s (0:07:31)；`work\pytest-daily-job-py312-091e5cc627274e75a07f985719221233.log`
- py310: 750 passed, 51 skipped, 10 warnings in 470.83s (0:07:50)；`work\pytest-daily-job-py310-7ed551de136f44d59ca4b08e6151dda8.log`

兩版本針對測試各 19 passed；`work/v3-daily-controller-native-fixed.log`（3.12）及 `work/v3-daily-controller-native-py310.log`（3.10）。Django check 無問題，命令完整 help exit 0。


## 2026-11-21 真實來源到期結果接合與撤回

新增研究專用 `ResearchReturnEvidenceStore`（當日交易限制與含息基準版本），保存市場／代號／有效交易日／來源／原始網址／文件 SHA／attribution／首次觀測與可得時間。Decimal、bool／未知狀態、修訂衝突、checksum、HTTPS 原始交易所及獨立 archive 有驗證。新修訂的未知值會撤回舊限制，不會回退到較早 true；只有指數收盤的證據可保存，但絕不補造開盤。這是保存與型別驗證，不等於自動確認每個網址的使用權或已取得原始文件；來源接入仍須通過取得／授權／receipt 驗證。

`build_realized_inputs` 從官方日曆選 T+1～T+3／T+5，以明確來源取得原始日線、當日有效限制、公司行動完整性及含息基準，輸出既有精確現金標籤所需型別。晚到交易限制的 available_at 與來源 hash 納入 ReturnBar；禁止套用別日限制、補造 tradable、把預告當完整公司行動或使用前收冒充基準開盤。PriceStore 新增相容的 exclusive end_at，事件區間與觀測截至時間分離，故不會為了限制持有日期而倒填取得時間。既有呼叫不傳 end_at 時保持原結果，來源不跨 Fugle／官方拼接。

新增批次 `evaluate_results`／`evaluate_research_results` 命令，預設乾跑、近十日／最多一萬筆明確 cohort，超限要求縮小日期，不靜默截斷。對每個已保存特徵分別觀測 3／5 日標籤；對每個事前預測使用該預測自己綁定的成本與股數，寫入既有不可覆寫 outcome。缺費用設定不假設費率，未成熟不算零盈虧；真實更正／撤回新增版本，重跑相同結果新增 0。各股錯誤與缺項隔離，報告區分 no_inputs、pending、blocked 和 ready／settled，最多展示 20 筆細節的限制有標明，總數不截斷。沒有 HTTP、ORM、模型訓練或正式發布。

工程隔離測試通過：完整合成價格／限制／含息基準／公司行動→PIT 特徵→標籤；手續費及稅後現金獨立核對為買進 100143、賣出 100553，僅合成案例，不是真實績效。事前註冊及 shadow 啟用的合成精確成本模型也能結算，target matched 但 eligible_for_model_calibration=false／servable=false；同結果重跑不重複寫入。撤回限制後原 ready 結果保留，新結果 blocked／label_win=null。期間邊界先紅再綠；一次測試因把 Decimal 的 100143.0 與顯示字串比較失敗，改為精確 Decimal 數值核對；另一輪假時鐘破壞 isinstance／UTC 正規化，已修正隔離時鐘，未改財務核心來配合測試。原始失敗 log 保留。

實際兩市場命令皆 exit 0、no_inputs（尚無每日合格特徵與前瞻預測），沒有新增研究標籤、outcome、模型或資料表。另七股（2330／2881／2882／2603／2618／1216、TPEX 6488）×3／5日，以 11/16 20:00 為診斷訊號，共 14 窗口為 blocked_data／pending_maturity。這不是事後生成預測；只檢查來源是否足以結算，使用明示且未驗證的標準成本診斷情境，未計算績效。當前缺官方持有期間價格、當日限制與完整公司行動；twse_total_return 真實 feed 仍只有收盤，尚無可核實開盤。action／constraint source 尚未配置，typed evidence archive 沒有建立。八個實際研究 archive SHA（含不存在狀態）前後一致，真實新增標籤 0，研究日線仍 8208。

8125 四個 HTTP 回應 200；2330 仍 FugleRestProvider／realtime，休市最後成交價 2000.00，最後成交 11/20 13:30 台北；取得時間沿用 11/21 21:15，不冒稱本次新抓取。沒有新瀏覽器畫面驗收。正式 MySQL native readonly=1、29 表聚合筆數與基線一致。未新增依賴、migration、正式資料寫入、模型或回測績效；short-total-return-raw-cash-v2 的含息基準依賴也未偷改。絕對報酬對 benchmark 的過度依賴是既有版本限制，若日後分離需新標籤／target 版本，不能混合訓練。

整體 V3／P6 仍 IN_PROGRESS。到期評估核心與 CLI 已完成，尚未註冊 evaluate／retrain 背景任務，不能宣稱四類自動化完成。下一步安全工程為版本化評估排程、來源原始 receipt 到 typed evidence 的合法接入與完整公司行動／限制／基準覆蓋，接著初始資料集與重訓作業；未具資料資格的模型持續 research_only。既有兩市場 data_sync 與 daily prediction 任務未改動，真實行情與研究資格分離。

本輪完整回歸（280 檔來源 SHA 與測試前一致）：

- py312: 771 passed, 51 skipped, 10 warnings in 444.15s (0:07:24)；`work\pytest-realized-inputs-py312-5d9fc4d16e564cdfa380dab6043d1206.log`
- py310: 771 passed, 51 skipped, 10 warnings in 466.64s (0:07:46)；`work\pytest-realized-inputs-py310-3558392fd7d24e2ca38d12290c554539.log`

針對測試 `work/v3-evaluate-targeted-final.log`：45 passed。Django check 無問題。51 個 MySQL opt-in 未執行，10 個既有 CheckConstraint 警告保留。


## 2026-11-21 獨立 MySQL 真實整合與更正追蹤修復

原本被略過的 MySQL 整合案例現已實跑。正式帳號建立新 test_v3_ 庫回 1044；scope 證據 created=false／writes=0，沒有提升正式權限或改用正式庫。改用既有 MySQL 8.4.11 執行檔、全新 ASCII 私有 work 資料目錄、獨立 127.0.0.1:33309 與隨機臨時帳號，沒有複製原資料。兩次 Unicode 路徑啟動遇 InnoDB 重複 tablespace 掃描，均中止並保留，沒有刪舊檔或停用檢查；採 ASCII 目錄後啟動成功，根因仍不擴大推斷為已確認的 MySQL bug。另處理本機 root host 與私有 CA 不相符的初始化設定，所有調整只在新測試實例；正式 my.ini、帳號／授權、TLS、datadir 及 33308 服務未改。

新增 DisposableMySQLScope 限制新 test_v3_audit_ 隨機庫：先證明不存在，只有 CREATE 成功才取得清理權；阻擋跨庫寫入、全域設定、OUTFILE 與未知操作，其他測試客戶端僅寫該庫。DB fixture 真正執行 Django setup_databases／現有 migration，測試結束由 Django DROP；失敗遷移的補清理也只能刪本次成功建立的庫。原正式資料庫從未作為測試 NAME，外部 DNS／HTTP 在該測試程序禁用；兩版本各使用不同新庫。實際私有 TLS 使用自身生成 CA 的 VERIFY_CA（僅 DEBUG 測試），記錄 cipher，不能當作正式 VERIFY_IDENTITY 驗收。兩次最後執行各建立／刪除 1 庫，denied=0、remaining=false，SQL/參數不寫入 scope 日誌，來源 hash 與當前一致。

測試過程曾意外在 traceback 顯示臨時測試帳號密碼，這是可避免的操作錯誤。已立即 ALTER USER 撤換，遮蔽工作區日誌；未遮蔽鑑識原件只留私有測試目錄，不交付。新增逐行緩衝 RedactingStream，連跨多次 write／flush 的憑證也遮蔽，5 項隔離測試通過。正式 DB／Fugle 憑證未變或顯示。當前臨時帳號只屬於已關閉的私有實例；instance.json、private-account.sql、憑證 PEM、資料目錄與敏感原始錯誤 log 均不匯出。

真正的產品缺陷：Yahoo 同網址更正改變事件內容簽章後，舊 _snapshot 只以故事簽章追蹤，導致 change_reason 錯標 new_evidence。新增獨立原文 URL 身份 digest 和 news-source-identity-v2；跨簽章仍能辨識 evidence_correction。舊快照格式第一次升級標 source_identity_updated，不冒稱新市場事實。URL marker 僅是輸入來源追蹤，不是額外計分事件；story grouping、新聞情緒規則 news-evidence-v6、獨立事件計分、模型權重與績效均未改。原整合更正案例由失敗到通過，新增兩項單元回歸。

其他失敗屬測試契約／隔離問題，未放寬網站：runner 必須在 Django setup 前允許 testserver；各獨立案例清除其自身程序的 rate limiter 計數，案例內仍使用真實限流。缺大盤／法人／新聞時 composite rating 依既有保護為 null，只能有 preliminary 暫估；更新過時測試，沒有讓缺項產生推薦。歷史 OHLCV 原 API 已輸出兩位小數，修正舊四位字串預期並補明文件。共享額度測試改用一致的合成時鐘，同分鐘確實累積 2、跨分鐘正確重設為 1；不修改真實配額、租約時限或回測資料。保留各輪 31/20、47/4、49/2、50/1 等失敗紀錄，沒有重試後隱藏它們。

最後雙版本獨立 MySQL 各 52 passed／0 skipped／3 migration deprecation warnings；一般完整回歸各 803 passed／52 skipped／10 warnings。52 項 skip 只代表一般純測試命令不連 MySQL，它們已在上述獨立實例另外通過，不能把兩種環境寫成同一命令零略過。完整純測試使用不存在的 unit DB 名與未監聽 65534 埠、空測試密碼／空 Fugle Key，不能意外接入正式庫。新增 30 項 SQL scope／遮蔽測試，加兩項更正單元及一項分鐘邊界參數；不是新策略回測。

私有實例於驗證無 test_v3_audit_ 庫後以 SQL SHUTDOWN 正常關閉，33309 已不監聽；正式 33308 listener 仍原 PID 16656。正式 native readonly=1，29 表聚合筆數在重啟前後及基線一致。8125 依 stop-plan 驗證原 PID 歸屬後以 fugle／ReadOnlyAcceptance 重啟，root PID 7980（listener 20088）、health/ready 正常、無 news writer。六個實際 HTTP 均 200：首頁／2330 搜尋／報價／60 根歷史／30 則已保存新聞／V3 狀態。23:13:34 台北真實 Fugle 重新取得 2330=2000.00，最後成交仍 11/20 13:30、market_state=closed，沒有 fixture fallback 或補造盤中價格；歷史 60 根至 11/19、明示 stale。新更正機制部署，但沒有在正式庫製造更正事件；更正案例僅隔離實例通過，沒有新瀏覽器畫面驗收。

本輪沒有 migration 新檔、正式 schema／資料寫入、模型／績效覆寫、真實訓練或預測。V3／P6 整體 IN_PROGRESS：evaluate／retrain 排程與模型資格接合仍待做，歷史深度、當日限制、完整公司行動與含息基準開盤等缺項仍存在。不能把 MySQL 整合通過當成統計模型已驗證；正常新聞 writer 仍因正式資料零寫入要求而暫停。

實際結果：

- py312：803 passed, 52 skipped, 10 warnings in 105.24s (0:01:45)；獨立 MySQL 52 passed、3 warnings。
- py310：803 passed, 52 skipped, 10 warnings in 108.22s (0:01:48)；獨立 MySQL 52 passed、3 warnings。

- `work\pytest-mysql-safety-py312-6648f64cde0342898529413dd16afced.log`
- `work\v3-disposable-mysql-clock-final-py312.log`
- `work\v3-disposable-mysql-result-ca1091c159cc.json`
- `work\pytest-mysql-safety-py310-2bb37baacd764158be0b871a130a591f.log`
- `work\v3-disposable-mysql-clock-final-py310.log`
- `work\v3-disposable-mysql-result-ff7f2198cea1.json`


2026-11-23T02:52:10.193754+08:00：依使用者補充，固定2330基準→最小P6→有限比較，工程與統計資格分開。已驗證baseline沿用；absolute raw evaluation不能假裝full-cash prospective。保留原schema，以明確版本接合；過期成本先block不倒填。有限比較協議先於新成績封存，C2受阻不阻擋C1。原P0–P6及安全標準不變。

2026-11-23T03:11:06.168631+08:00：依補充步驟2工程回播已通過、未來成本/自然排程部分隔離而非冒稱啟用，續做事先凍結的步驟3；未等自然標籤，未改原安全目標。C1僅研究挑戰，C2缺新PIT版本停止該組；不追加新方法。原模型/2026結果保留。


## 2026-11-23T04:02:34.825181+08:00 凍結研究前瞻接線

已核對留存TWSE/MOF原件，新增11/23～12/31研究成本/tick版本，原經濟參數與歷史target不變；兩期限preflight已無成本缺項。官方最新日線明確連接既有官方批次暖機，價差衝突拒絕；新取得TWSA事後休市證據只append真實取得時間，未重算舊2026。21日預覽現在只缺尚未發生的11/23日K。

固定C1 5/10在原訓練成員共6fit、0校準器，2025分類損失略改善但Ridge RMSE略變差；未新評2026。C0/C1×3/5共4研究runtime接入既有20:00配置，30天有限shadow、不發布。21:00接入原Composite action/conditional session證據，修正不能只讀coverage漏事件的adapter。任務定義未改、配置有備份；實跑waiting/no_inputs、0自然預測與結果，不能宣稱自然端到端完成。

兩Python完整各1017/1017 passed、52 skipped、10 warnings；正式MySQL唯讀1、29表筆數不變。8125十三項HTTP200，真實Fugle/搜尋/熱門/歷史/新聞/研究API保留，無新視覺驗收。詳見docs/v3/V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md、work/v3-parallel-live-evidence.json及v3-parallel-activation-evidence.json。原Goal IN_PROGRESS；下一步原P6自然資料到站/成熟證據與其他P3～P5獨立缺口，不追加校準或2026調參。

詳細契約、來源、命令與回退：V3_FORWARD_OBSERVATION_ACTIVATION_REPORT.md。


2026-11-23T10:31:19.367918+08:00：使用者明確維持2330，其他股票不擴張。補充路線圖多股步驟按最新範圍暫不啟動，不將未提供其他代號繼續當待回答阻礙。觀察室已找到，未採用額外前端導覽修改。P5僅重用既有核心接入明確模式；長期資料不足即fit0，沒有降低標準或替換短期成果。
