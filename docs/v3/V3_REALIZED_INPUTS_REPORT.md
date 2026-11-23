# V3 真實來源到期標籤接合與批次評估驗收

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


## 實際修改檔案

- market/services/research_price_store.py：新增可選事件 end_at，不改舊預設。
- market/services/research_return_evidence.py：獨立修訂與可得時間證據。
- market/services/research_settlement_inputs.py：來源到型別化標籤輸入，拒絕隱性補值。
- market/services/research_result_evaluation.py：有界 cohort、3／5 日期結果、原 target 結算與缺項彙整。
- market/management/commands/evaluate_research_results.py：預設乾跑命令與有界費用 JSON。
- tests/test_research_settlement_inputs.py、test_research_result_evaluation.py：20 個新隔離案例。

`ready_inputs` 不是已成交／已驗證標籤；`evaluated_research_only` 只代表批次處理完成，還要看 states 與 missing。歷史模型與負績效保留，沒有新的真實回測／勝率，也沒有正式預測發布。完整自然排程、資料深度及來源證據仍需後續驗證。
