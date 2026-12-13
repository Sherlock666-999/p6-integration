# V3 唯讀狀態 API 契約

2026-11-28，長期端點及總覽的 6／12 月產品優先讀取截至查詢時間已保存的現行研究快照。查詢當時尚無現行版本時，沿用已保存的 v2 診斷。新增 `research_input`，含 `feature_version`、`status`、`snapshot_at` 與 `recorded_at`，無快照時為 null。行情和財報來源截至時間仍用 `data_as_of`。這些欄位描述研究資料，正式建議、機率與預期報酬維持 null。

2026-11-21前瞻核心增量：control_ledger.mode改為research_control_only，可描述candidate審查與新schema的研究shadow控制，仍不是正式serving；舊格式不能進前瞻shadow。首頁／公開端點仍不輸出未核准的shadow數字，predictions保持null，published_models=0。新ResearchShadowStore與歷史replay分表保存，不混稱事前預測或到期績效。本輪沒有8125實站驗收，見 V3_PROSPECTIVE_SHADOW_CORE_REPORT.md。

2026-11-21增量：model-status及overview.model_status可附`control_ledger`（candidate_review_only、截至as_of事件數與chain head）與每產物`control_review`（控制狀態、修訂、紀錄時間、原因碼、事件SHA）。必須綁定相同模型／manifest SHA，排除as_of之後的控制紀錄；損壞／不一致安全503。這些是模型審查metadata，不是投資評級；published_models仍0，預測仍null，不公開操作者或路徑。今日只做隔離API與直接真實研究檔服務驗證，未在停止的8125上驗收。

版本：2026-11-20。根路徑 `/api/v3/`，與既有 `/api/v1/` 分開。現階段沒有經完整審查並發布的 V3 模型，**這是狀態與缺項契約，不是已實作的正式推論服務**。不在 HTTP request 抓來源、建立背景任務、訓練、發布或保存新預測。

首頁輕量聚合：`GET /overview/{symbol}/?market=TWSE|TPEX`，只接受market／as_of，不接受horizon。一次普通股查詢後，registry與長特徵各讀一次，回根識別／as_of、products（intraday、next_limit、3d、5d、6m、12m）及model_status，全部仍不可服務。首頁先顯示同股60秒內快取、隱藏頁面暫停輪詢；快取與資料庫各自有版本／身份護欄。原七個端點保留，實測範圍見 V3_STATUS_UI_ACCEPTANCE_REPORT.md。

| GET 路徑 | 期間 | 本輪實際行為 |
|---|---|---|
| `/model-status/` | 全域 | 讀取已登錄 artifact、驗證 SHA，重新檢查既有 P2 報表統計門檻，回版本與未證明的發布條件 |
| `/data-coverage/` | 全域 | 獨立研究庫版本列數、首次／最近已知時間、可得的資料日期範圍，以及官方 feed readiness；不是全市場歷史覆蓋率或有效樣本數 |
| `/predictions/{symbol}/` | `horizon=3d`（預設）或 `5d` | 回所選普通股的未驗證狀態，預測數字 null |
| `/intraday-entry/{symbol}/` | `3d`／`5d` | 尚無盤中已核准模型，不提供 V3 進場評級；不把舊30分鐘模型換名稱當成3／5日 |
| `/next-limit/{symbol}/` | `1d` | 沒有可服務的限價模型，價格／區間 null |
| `/long-term/{symbol}/` | `6m`（預設）或 `12m` | 讀取所選股票已保存的長期特徵缺項，仍不提供預測；不把126／252日代理當成已驗證的精確曆月模型 |
| `/prediction-history/{symbol}/` | `3d`（預設）或 `5d` | 最多100筆相符市場／股票／期限的歷史重播 metadata，明列實際紀錄時間；不輸出重播機率或聲稱事前預測 |

個股端點 `market=TWSE` 為預設；上櫃必須指定 `market=TPEX`。只 SELECT active ordinary_stock；ETF、停用或未知標的回404。市場和代號一起篩選，不跨市場取同代號。

全端點可選 `as_of=<含時區ISO8601>`，預設現在，拒絕未來及無時區。模型須 created_at 不晚於 cutoff；特徵須決策時間及實際建立時間均不晚於 cutoff，另驗證內外公司識別與 source_cutoff。歷史重播須 prediction_at 與 created_at 均不晚於 cutoff。遲建歷史重播不會出現在更早的查詢中。

查詢不接受任意檔案路徑、來源URL、模型參數或重複參數；不支援的方法405、無效查詢400、未知標的404、MySQL不可用503。損毀／不可驗證研究資料503 `RESEARCH_STATUS_UNAVAILABLE`，不回原始例外或私密內容。覆蓋表對缺庫／壞庫各項標unavailable，其餘可用項目仍顯示；`partial` 不表示資料完整。

V3 與 v1 共用既有 API 限流及 error envelope，沒有停用 CSRF。回傳時間 UTC ISO8601；前端尚待以台北時間呈現。股票／市場／期限明列，相關數值目前均 null：

```json
{
  "symbol": "2330", "exchange": "TWSE", "horizon": "3d",
  "prediction_at": null, "data_as_of": null,
  "status": "research_only", "validation_status": "unverified",
  "confidence": "待驗證", "model_version": null,
  "probability": null, "expected_net_return": null, "downside_risk": null,
  "recommendation": null, "limit_price": null, "limit_range": null,
  "missing": ["no_approved_serving_model", "no_saved_input_snapshot_for_this_product"],
  "servable": false
}
```

有全域研究 artifact 並不表示所選股／期限已有模型；`research_only` 只表示系統存在研究登錄，`model_version=null` 表示沒有可供此端點使用的正式模型。長期特徵不能拿來冒充盤中或短期模型輸入。

## 報表門檻與發布門檻分開

`research_release.audit_release` 重算既有 P2 門檻：OOS至少500列、60訊號日、3成功fold；全部成功fold已校準；相同樣本數的訓練基準率；Brier改善至少5%、ECE≤0.05、相依性調整報酬區間下限>0、高預測組至少300列。使用原報表數值，不採信 `probability_gate.can_publish_probability=true` 等布林標籤。這是舊 P2 門檻重算，沒有看結果後新增放寬標準。

即使這些摘要數字全通過，也只回 `reported_statistical_gate_passed=true`，**不能證明 PIT、成交、封存final holdout、外部審查、前瞻模型或生產核可**。因此此版仍 `predictive_edge_verified=false`、`site_recommendation_enabled=false`、`servable=false`。完整 candidate→shadow→qualified→serving／退役與可稽核 publish／rollback 尚未實作，不是用常數取代完成該流程的宣稱。

登錄讀取先以同一 SQLite 讀取交易限制最多200項、10 MB內容，再驗hash／載入；API另有25 MB registry檔案上限。歷史查詢依市場／代號／期限直接索引查詢，單筆100 KB上限且重驗checksum。這些是專案資源防護，不是行情來源限制。

## 2026-11-23｜事前紀錄與自然排程證據分離

`research-observations/2330/` 的 `first_prospective_prediction_status` 與
`first_prospective_mature_result_status` 分別表示已保存事前研究預測及已結算結果；
它們不證明 Windows 排程曾自然觸發。手動執行既有核准工作也可能產生真正的事前紀錄。

預測 archive 尚未保存獨立的排程觸發證據，因此相容欄位
`first_natural_prediction_status`、`first_natural_mature_result_status` 保持
`PENDING_OBSERVATION`，另回傳
`natural_trigger_provenance=not_recorded_in_prediction_archive`。
不能以紀錄數、排程 LastTaskResult=0 或程序退出碼單獨提升自然驗收狀態。
此變更只修正唯讀呈現，不改原始預測、模型或研究／發布門檻。
