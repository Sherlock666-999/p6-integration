# M1盤中3／5日條件式現金結算核心與實際就緒驗收

時間：2026-11-23T11:39:48.775749+08:00。延續Goal Master P0精確成本及P2盤中／盤後分流。僅TWSE2330，未重新建立專案、修改既有模型、重算2026模型結果或新增前端導覽。

## 真正完成的工程

- market/services/research_intraday_labels.py：IntradayMinuteReceipt、build_intraday_absolute_cash_label。
- market/services/research_intraday_settlement.py：assemble_intraday_cash_inputs，把原研究價格、日曆、已保存盤中特徵、Composite2330Actions及ReviewedCashEvidence接到新結算核心。
- market/management/commands/audit_intraday_cash_readiness.py：唯讀預設、兩期限分開稽核；可帶已驗SHA的原始分鐘收據manifest，沒有網路／ORM寫入／排程／fit能力。
- tests/test_research_intraday_labels.py：獨立現金算式、時間／成交／公司行動邊界、receipt／adapter／CLI缺證據測試。

共用原compute_buy_cash、compute_sell_cash、shareholder_path、PriceStore、CalendarStore與來源adapter；未更改research_total_return.py、short-total-return-raw-cash-v2或原absolute日線標籤。新版本intraday-absolute-net-return-raw-cash-v1是獨立盤中絕對現金目標，不與日線、含息超額報酬或30根K回測混合。市場含息基準仍為完整比較／正式驗收的另項要求，不宣稱本目標已通過。

## 建模前固定的標籤契約

固定名義訊號10:30／11:30／12:30，實際訊號須在其後5分鐘內。最早可考慮時點=實際訊號+1秒，使用其後第一根有量的「已提供分鐘」開盤價情境，不能用訊號生成前的開盤；若該分鐘不足委託量，不跳過它去選稍後較好的價格。第一根候選距可考慮時點超過2分鐘即阻擋。只稱conditional scenario，actually_observed_fill=false；來源提供的完整日收據仍不等於委託簿或券商成交。

本v1明訂進場當日即第1個交易日（部分日）；3日出場=第3個交易日收盤、5日=第5個交易日收盤，按官方日曆跳過週末／休市。例Friday進場，3日Tuesday／5日Thursday。這是盤中從可成交時點起算的新契約，不改M3的T+1～T+3／T+5。

entry_execution_at是所選分鐘起點；exit_execution_at是出場日13:30集合競價分鐘；label_end_at=13:31完整分鐘結束，available_at還必須等所有實際收到的資料。未到期維持pending_maturity，不把未來缺價判成損失0。股票股數限整股1000倍數，horizon只接受整數3／5，bool及30根K排除。

原始分鐘body≤5MB／266根，URL固定Fugle官方2330分鐘端點、timeframe1、sort asc，禁止任何credential query欄位、跨股、非交易時段及集合競價13:25～13:29；校驗Decimal合法tick／OHLC／股張單位。entry和exit各需原始來源body、SHA與實際received_at。後來下載的歷史收據可以作結果核算，但不轉成歷史PIT特徵。沒有原始收據時不能用舊MySQL快取快照SHA冒充。

完整持有日K來源明確單一、價格未還原、當時可交易性／漲跌停／股數量單位均有證據；盤中端點與日K收盤、高低、成交量有一致性檢查。要求原始entry日終13:30分鐘及exit13:30分鐘；出場分鐘成交量須足以容納公司行動調整後股數。鎖漲跌停排隊未知、未知停牌／限制、零量、限價界外滑價、未知公司行動均阻擋，不製造成交或中性報酬。

entry當日最大不利走勢只從進場分鐘以後計算，排除訊號前低點；後續日低點保留。股利按原v2 gross entitlement口徑、除息權益與未還原價只計一次，不再加還原調整；進場當天已除息不享該次股利。股票變動與非權益issuer-only事件沿用shareholder_path。個人股利稅、實際入帳現金時間與券商排隊仍未建模，不冒稱真實帳戶已收款。手續費、整元進位、最低費、稅、滑價與tick沿用原CostProfile／localcontext precision34。

## 實際資料稽核

使用原四個凍結runtime完全相同的既有cost_profile，唯讀匯出至work/v3-intraday-label-cost-profile-20261123.json；未修改數值或原模型。有效研究窗口11/23～12/31、普通持有，非券商實際結算保證。

實跑11/23 10:30兩期限，3日預計11/25／5日11/27收盤後成熟。結果都是pending_maturity_and_missing_inputs；目前缺事前盤中特徵、原始entry／exit分鐘收據、11/23限制證據、完整未來持有公司行動coverage。未來日K列daily_price_not_yet_due，未來交易限制列future_session_constraints_not_yet_due，與來源真的漏日分開。

重跑結果除as_of外完全相同、沒有建立標籤／假向量／模型。**實際已保存M1 ready／pending／blocked標籤均0；這裡兩筆是就緒候選稽核，不是已存標籤。M1 fit=0。** 原日線A級1110／1106及已完成真實fit未受影響。新核心即使產生ready_research_label，也只是條件式結果；MODEL_TRAINABLE／BACKTEST_ELIGIBLE／FULLY_VALIDATED維持false，還需獨立特徵／資料集／交易驗收，不能自動宣稱資格或發布。

## 測試、8125與資料庫

相關63 passed；Python3.12 1081 passed, 52 skipped, 10 warnings in 152.26s；Python3.10 1081 passed, 52 skipped, 10 warnings in 156.55s。52個隔離MySQL opt-in本輪未執行，10個原Django CheckConstraint warnings保留。最初target命令誤指不存在的test_trading_costs.py，未執行；核對實際test_trading_cost_profiles.py後重新執行，原錯誤log保留，沒有改測試結果。

獨立fixture算式：1000股×100，買費143，支出100143；103賣出，手續費147／稅309，淨收102544，報酬2401／100143；原低點40發生在入場前，被排除，入場後低點99對應最大不利界-1143／100143。這些只是測試預期，不是真實2330績效。另驗週末、3/5分開、股利一次、除息日入場不具權益、拆股後出場量、未知action、收據晚到／損壞、日K調整價、鎖跌停、成本過期、滑價越界、secret URL及缺檔不建庫。

adapter隔離介面測試保留真正核心計算與收據parser，核對輸出等於上述獨立算式；快照晚於訊號6分鐘排除，裸向量／來源指紋差異拒絕。沒有把mock介面測試當成真實來源通過。

正式原生read_only=1、29表聚合筆數與基線完全相同，主要日K／calendar／model registry SHA不變。沒有migration、正式寫入、重訓、2026新評估、ProviderControl政策修改、服務重啟或新Windows任務。研究資料取得函式未繞過Fugle唯讀端點guard，也未重試受限股利403。

8125四個真實GET HTTP200：healthz、readyz、/api/v3/intraday-entry/2330/、即時報價。盤中API維持research_only／p_win=null，列no_approved_serving_model及no_saved_input_snapshot_for_this_product。FugleRestProvider真實報價2040.00，交易日2026-11-23，最後成交2026-11-23T03:37:13.857408Z，取得2026-11-23T03:37:15.196188Z；market_state=unknown就保留未知，不猜開閉盤。網址http://127.0.0.1:8125/；這是API驗收，本輪沒有新增瀏覽器視覺驗收。行情GET使用既有共享限流，不能將來源稽核requests0解讀為網站驗收完全沒有報價請求。

## 重現與收據規格

```powershell
$env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
.\work\v3-qa312-env\Scripts\python.exe manage.py audit_intraday_cash_readiness --root work --signal-at 2026-11-23T10:30:00+08:00 --cost-profile work/v3-intraday-label-cost-profile-20261123.json
```

可另帶--receipt-manifest；schema=intraday-original-minute-receipts-v1，receipts最多3個來源日（entry／3日exit／5日exit），每項僅trade_date、body_file、body_sha256、source_url、received_at。body_file相對manifest目錄、解析後必須位於研究root，真實body≤5MB、SHA一致、received_at不可未來。來源URL不得夾Key；缺欄、來源不符或SHA損壞回安全CommandError，不輸出body／密鑰。此命令本身不下載、不更改研究庫，現有Python服務可在真實資料備齊後直接呼叫assemble_intraday_cash_inputs取得條件式結果。

## 下一步與回退

尚缺：合法的新分鐘觀測與原始收據自動保存、可追溯當日交易限制／公司行動、持有成熟；還需M1專用append-only觀測標籤儲存與資料集／訓練接線。沒有把核心完成當成盤中整套系統完成。只處理2330，原20:00日線／21:00結算及P3～P6保留。回退為停止使用三個新M1核心／adapter／audit入口，保留來源與報告，不需修改正式DB、恢復模型或刪除任何歷史結果。Goal IN_PROGRESS，正式推薦仍關閉。

證據：work/v3-intraday-label-acceptance.json、v3-intraday-label-actual-readiness.log、v3-intraday-label-readiness-repeat.log、v3-intraday-label-formal-readonly.json、v3-intraday-label-live-20261123T033715.json、v3-intraday-label-target-verified.log、v3-intraday-label-full-312.log、v3-intraday-label-full-310.log。
