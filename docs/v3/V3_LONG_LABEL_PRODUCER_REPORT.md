# 2330長期標籤生產與訓練接線

## 完成範圍與真實資料狀態

已補上原先缺少的production長標籤寫入入口：明確指定的retained SQLite來源，經126／252交易日標籤核心計算與追加保存後，可直接供既有`run_long_research_training`的dry-run、train、evaluate入口使用。

本輪工程驗證全部使用標明為合成資料的獨立SQLite檔案。**沒有連接使用者的Windows資料庫，沒有在Windows執行真實資料fit，也沒有新增抓取、來源、權限或配額。**真實長期資料先前仍為`BLOCKED_DATA`；本輪沒有取得足以解除該狀態的新證據。不得把合成端到端通過寫成真實模型訓練完成、實盤表現或正式發布。

所有輸出維持`research_only=true`、`servable=false`。標籤生產入口本身不fit、不註冊模型、不發布；訓練及歷史評估仍為不同的明確操作。

## 新入口

```text
python manage.py build_long_research_labels --help
```

預設為dry-run，不建立標籤檔、不初始化jobs、不改來源。加上`--execute`才追加標籤與狀態journal。

| 必要參數 | 意義 |
| --- | --- |
| `--price-archive`、`--calendar-archive`、`--action-archive`、`--evidence-archive` | 四個既有且互相獨立的retained來源SQLite檔案 |
| `--label-archive` | 獨立長標籤輸出檔；不可與任何來源別名或symlink指向同一檔案 |
| `--signal-dates` | 1～200個不重複的`YYYY-MM-DD`訊號日期；決策時間固定台北20:00 |
| `--as-of` | 含時區的來源知識cutoff，不可晚於目前計算時間 |
| `--price-source`、`--action-source`、`--constraint-source` | 精確的既有來源身份，沒有補源或網路fallback |
| `--benchmark-exchange`、`--benchmark-symbol`、`--benchmark-source` | 明確的台灣市場總報酬指數身份；不能以價格指數代替 |
| `--cost-profile` | 既有已審查CostProfile的JSON：版本、有效期間、佣金、折扣、最低費、稅、滑價、來源說明、ordinary交易類型及已支援tick版本 |

範圍固定為`TWSE:2330`、126及252交易日、初始1000股，且`allow_unverified_execution=false`。不得以更換CLI參數繞過現有價格來源gate、成交限制、價格tick或成本有效期間。

## 來源與時點證據

`research_long_label_producer.py`重用既有Calendar、Price、Action及ReturnEvidence儲存類別，並透過既有adapter選取Composite公司行動及已審查的條件成交證據。純標籤計算仍呼叫`build_total_return_label`。

長期holding schedule逐年讀取官方日曆，取得足夠交易日後即停止，最多檢查550個曆日。缺少必要年度、訊號日不是已知交易日，或異常長停市超出上限，均保留blocked狀態，不自行補工作日。

完整日K必須涵蓋同一台北日期的開盤至收盤；跨日、截短、重複起點、缺少預期交易日或多出非預期交易日，都不能產生ready標籤。entry／exit的限制及TR benchmark採既有evidence store的單日查詢，不放寬其60日查詢上限。未知成交限制、不完整公司行動coverage、缺少benchmark open／close、未成熟期限及過期費稅規則皆保留阻擋。

producer manifest保留holding-calendar原始觀測證據、逐日價格來源、revision、可得時間與row hash、entry／exit限制、benchmark及完整公司行動狀態。純label kernel只有session日期參數，因此producer額外將日曆及這些來源證據綁入最終`input_sha256`，並把其取得時間納入`available_at`。較晚才取得的日曆或公司行動更正不會回填成早期可得target。

來源及實作指紋在計算前後檢查，且提交transaction末端再次驗證。若來源改變，整批ready rows、journal transitions與首次契約綁定一併rollback，不回報整批成功。共用來源指紋的WAL／rollback-journal強化由總控整合；本功能持續使用共用`research_maintenance._fingerprint`，沒有另外建立較弱的版本。

## 單一archive契約與追加狀態

原有`research_long_label`ready表保持原schema、不可覆寫。新增兩個research SQLite表：

- `research_long_label_producer`保存一個固定契約，包含股票、期限、數量、標籤版本、價格／公司行動／限制／benchmark來源與完整成本profile。
- `research_long_label_observation`追加每個signal／horizon的狀態、來源cutoff、計算時間、revision、證據hash、來源manifest及label。

同一archive不能混用不同來源或target設定。首次接上producer時，如果發現未綁契約的current-v2手工標籤，dry-run與execute都會要求使用另一個獨立producer archive；不會自動搬移、刪除或重新標版。舊v1紀錄可保留診斷，但不被目前v2訓練選入。綁定後，直接`append_label`會被拒絕，必須走同transaction的ready＋journal入口。

ready、blocked及pending均可保存觀測。相同證據重跑新增0；A→blocked→A會新增恢復狀態，已存在的immutable A標籤可重用而不覆寫。

## 查詢與歷史PIT語義

| 查詢時適用的journal狀態 | reader行為 |
| --- | --- |
| 沒有任何適用journal | 依immutable label的來源`available_at`查詢，保留合法的歷史重建 |
| 最新狀態為blocked／pending | 排除該signal，不回退到較舊ready |
| 最新狀態為ready | 精確取該journal綁定的immutable `input_sha256`，核對完整payload、SHA、身份及可得時間 |

先按`(as_of,computed_at,revision)`選最新狀態，再處理ready／blocked，避免先過濾ready而復活已撤回結果。較舊as-of的作業晚完成，也不能壓過較新的撤回。

`available_at`與`first_computed_at`仍是不同概念：來源於2025年已可得、2026年才計算的合格標籤，在沒有適用journal的2025研究cutoff仍可讀取。2027年的撤回不抹除2025的歷史；2028年恢復舊A，也不能讓2027撤回期間重新出現A。

ready狀態必須精確綁label revision，不能只作布林gate。否則A→B→blocked→恢復A時，immutable表內可得時間較大的B可能搶過恢復的A。本輪已實際重現此問題並補上精確綁定。

reader在SQL層先限制payload長度，再檢查checksum、索引身份、canonical時間、label身份、證據綁定與整體位元組預算。受損或矛盾的journal不會被默默略過。

## 合成端到端與回歸證據

`tests/test_research_long_label_producer.py`從真正的Calendar／Price／Action／ReturnEvidence／Company／Fundamental／News SQLite建立合成來源，111個特徵快照全部由現版`build_long_features`產生，沒有手工填入ready標籤、LongSample或模型。

實際通過的流程：

1. dry-run完成222個雙期限標籤計算，沒有建立label archive。
2. execute保存222個ready labels與222個journal observations；同輸入再跑兩種新增計數皆0。
3. 126及252模型各自通過既有至少50筆、30個訊號日期、3個不重疊窗口門檻。
4. train執行4個合成Ridge fit，保存兩個期限模型；evaluate使用凍結模型，不重新fit。
5. train／evaluate重跑均無新增fit，評估重跑無新增report；來源SQLite位元組保持不變。
6. 真PriceObservation修訂造成A→B後，來源缺失撤回，再恢復原來源A bytes；兩期限精確回到舊A，B期間與blocked期間的歷史查詢仍各自正確。

`tests/test_research_long_label_producer_boundaries.py`另覆蓋來源缺失、pending成熟、交易日曆撤回、同archive來源／成本／benchmark衝突、unbound-v2隔離、legacy診斷、未來來源修訂、整批rollback、CLI預設唯讀、relative／symlink別名，以及損壞／過大／錯誤時間或身份的journal。

驗證紀錄：

- 精確ready綁定回歸：先1 failed，修補後兩個完整E2E／recovery測試2 passed。
- 本分支最後8檔定向整合：**110 passed、10個既有Django warnings，34.76秒，exit0**。
- QA使用repo外網路guard、空Fugle金鑰、MySQL `127.0.0.1:65534`、`RUN_MYSQL_INTEGRATION=NO`；未產生非loopback網路阻擋marker。
- 最終全專案整合與WAL指紋回歸由總控另行記錄；本報告不把定向結果冒稱為新的全套結果。

## 後續真實資料步驟

在使用者Windows環境先以既有archive及已審查profile執行dry-run，確認每筆missing reason與來源時點。只有真實保留資料符合既有契約的標籤才可execute保存，再交由既有long training的dry-run檢查成熟樣本、時間窗口及版本。

如果真實來源仍缺契約要求的日K、公司行動coverage、TR端點、成交限制或足夠成熟日期，應保持`BLOCKED_DATA`並列出具體缺口。可選財務特徵的缺值沿用既有mask契約，不新增另一套資格判斷；不降低門檻、不把事後來源改成歷史可得，也不以合成E2E取代真實驗收。
