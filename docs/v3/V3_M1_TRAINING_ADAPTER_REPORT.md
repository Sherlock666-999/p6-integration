# M1合格資料到固定模型訓練的獨立接線

## 範圍與狀態

新增TWSE2330、盤中3日與5日的獨立訓練入口。它使用既有原始分鐘收據、PIT特徵快照及成熟現金標籤，重新驗證後才訓練固定的六維模型。日線七維模型、C0/C1、正式推薦、來源授權、Windows排程及已曝光2026年研究結果均未接入或改寫。

這是工程資料鏈與可重現比較能力，不是實際金融績效驗證。所有新訓練驗收使用pytest暫存目錄內的人造收據與行情；沒有使用使用者Windows資料庫、歷史研究CSV或真實2026年樣本重訓。既有M1真實資料是否已合格，仍須在持有原始證據的Windows工作目錄執行唯讀檢查。

## 已具備的資料鏈

| 階段 | 入口 | 必要條件 |
|---|---|---|
| 來源與PIT特徵 | `build_intraday_research_inputs`、`research_intraday_inputs` | 固定10:30／11:30／12:30訊號，原始HTTP收據與實際取得時間、官方日曆、六個盤中特徵；不能把事後快取當成當時可得資料。 |
| 成熟標籤 | `audit_intraday_cash_readiness --execute` | 原始進出場收據、真實到站的每日原價、當日成交限制、完整公司行動、有效成本與tick規則；entry部分日算day1，day3／day5收盤離場。 |
| 合格例子 | `build_intraday_cash_dataset` | 依cutoff選取最新revision；重建原特徵和完整現金標籤；核對SHA、股票、市場、時間與所有來源。 |
| 固定分割與訓練 | `run_intraday_research_training` | 明確版本化split-plan、成熟的training與calibration、官方交易日embargo、固定估計器。 |
| 驗證與測試 | 同一入口的`--evaluate-execute` | 已登錄且符合相同plan／資料／程式／環境意圖的M1模型；只評估固定validation和test，不fit或選參數。 |

`build_intraday_cash_dataset`仍只是資料驗證器，不會因例子存在就宣告模型ready。可否訓練由新的明確plan入口判斷。

## 凍結的研究契約

四段依序為**training→calibration→validation→test**，日期以台北時間解讀，每段為`from`含當日、`until`不含當日。三個盤中訊號以完整交易日分段，不把同日不同訊號分到不同角色。

每段以自身`until`的原始archive版本重建；`label_end_at`、`label_available_at`與實際`observed_at`都必須嚴格早於該cutoff。後來更正或撤回不倒寫先前歷史cohort；較晚as-of的dataset仍以當時最新revision為準，撤回會排除該樣本。這種重建保留歷史可知內容，不宣稱舊cohort代表當前可服務模型。

相鄰段之間至少隔開**5個留存官方TWSE交易日**，並保留日曆來源。缺年、休市證據或足夠間隔會具體blocked；不能拿星期一至五推算替代官方資料。訓練模式只依賴training／calibration與兩者的間隔，因此尚未成熟的test不會阻擋已合格的訓練；評估模式才要求後兩段及完整間隔合格。

| 角色 | 最少列數 | 最少訊號日 | 用途 |
|---|---:|---:|---|
| training | 100 | 40 | standardizer、Logistic、兩個Ridge及固定baseline |
| calibration | 30 | 10 | 固定Platt校準器；不回評較早訓練期冒充驗證 |
| validation | 30 | 10 | 凍結模型的描述性比較 |
| test | 30 | 10 | 凍結模型的描述性比較 |

上述是**工程最低門檻**，不是獨立樣本數、統計充分性或最佳門檻。training及calibration都必須有正負兩類。多個同日訊號與重疊持有期仍相依，報告不提供假設逐筆獨立的顯著性宣稱。

固定算法為Logistic L2=0.5、報酬與不利走勢Ridge L2=1，以及Platt L2=0.05。只使用training的均值與標準差；沿用既有線性求解、sigmoid與校準數值核心，六維adapter不冒用日線七維schema。沒有新增依賴、搜尋超參數、自動挑選勝出模型或擴大資料來源。

比較同批樣本的raw／calibrated／training-frequency baseline之Brier與LogLoss，並比較兩個Ridge對training-mean baseline的RMSE。模型訓練時間記錄實際完成時刻；回看評估明標`historical_research_not_prospective_or_blind=true`，不聲稱模型早於當年訊號已存在。

## 不可變與檔案邊界

模型存於專用`v3-intraday-model-registry.sqlite3`，使用`intraday_fixed_model_json`及`intraday_fixed_evaluation_json`兩種artifact kind；日線shadow loader不接受這些種類。SQL沿用既有immutable registry，horizon仍只允許3／5。

訓練意圖綁定完整split-plan、兩個fit cohort、程式SHA與執行環境。相同意圖重跑不fit；評估只載已凍結模型。評估結果及原manifest重試亦保持不可變，不因追加無關原始收據而覆寫舊報告。來源檔案、SQLite WAL及原始收據在組裝和寫入前核對，偵測到期間變動就丟棄候選。

預設dry-run不建立registry／jobs檔案、不fit、不下載、不碰正式MySQL。顯式execute才可在獨立研究root建立`v3-intraday-training-jobs.sqlite3`與模型registry。所有輸出仍為`research_only=true`、`servable=false`、`predictive_edge_verified=false`；沒有建立M1自然推論runtime或Windows工作。

## Windows操作

在專案根目錄使用既有Python環境。先讀取實際來源資格；這兩個命令不需要虛構切分日期：

```powershell
& .\work\v3-qa312-env\Scripts\python.exe manage.py build_intraday_cash_dataset --root .\work --horizon 3
& .\work\v3-qa312-env\Scripts\python.exe manage.py build_intraday_cash_dataset --root .\work --horizon 5
```

`ops/templates/intraday-split-plan.template.json`是**未凍結模板**。其日期與`cost_profile:null`故意不可執行；須先填入經審閱的四段日期及該批成熟M1觀測已使用的完整成本profile，3日與5日各自存檔且horizon一致。不得為通過門檻任填日期、套用過期成本、混入日線或已曝光2026研究CSV。

確認真實資料及plan後，以下是精確的唯讀預檢入口；例中的檔名為操作者完成計畫後自行保存的目的檔名：

```powershell
& .\work\v3-qa312-env\Scripts\python.exe manage.py run_intraday_research_training --root .\work --horizon 3 --split-plan .\work\m1-split-plan-3.json --dry-run
& .\work\v3-qa312-env\Scripts\python.exe manage.py run_intraday_research_training --root .\work --horizon 5 --split-plan .\work\m1-split-plan-5.json --dry-run
```

只有預檢確認training合格且研究計畫已核准後，才在相同命令使用`--train-execute`取代`--dry-run`。後續validation／test成熟後使用`--evaluate-execute`；缺模型只會blocked，不會偷偷訓練。輸出中的`roles`提供每段有效列數、訊號日數、cutoff排除與缺項；`training_ready`與`evaluation_ready`分別判斷，不能只看命令exit0。

本機測試通過不代表Windows自然資料或排程已通過。來源白名單尚未涵蓋的端點、歷史分鐘缺原始收據、訊號當下PIT尚未保存、3／5日持有期或完整結算證據未成熟，都仍是資料阻擋，程式不會補造。

## 隔離驗收證據

使用Python3.12.14、Django5.2.18及SQLite的隔離QA環境，正式MySQL連線指向未使用的本機65534埠、行情金鑰清空，Python及子程序的外網socket由QA guard阻擋。這些測試沒有Windows自然排程、真實行情或模型績效的驗收含義。

| 檢查 | 結果 | 證據 |
|---|---|---|
| 四個M1測試檔，含新訓練入口9案及既有來源／標籤／觀測回歸 | 58 passed、10個既有Django warning；395.84秒 | `qa-m1-training-green.log` |
| 最後新增的registry horizon與空WAL反例，在修補前 | 3 failed、1 passed；確實重現126／非整數metadata被接收及空sidecar誤報 | `qa-m1-guards-red.log` |
| 最後兩處小guard修補後，模型、時區、registry、WAL與dry-run定向驗證 | 10 passed、3個大型E2E deselected；0.42秒 | `qa-m1-guards-green.log` |

大型E2E在暫存目錄實際生成288個PIT快照及576筆3／5日成熟觀測，再經原始收據／現金標籤驗證後訓練及評估。它涵蓋相同意圖重跑0fit、缺模型評估不fit、同批raw／calibrated／baseline比較、daily shadow拒絕M1種類、未成熟test不擋training、訓練期間來源更改丟棄候選，以及在所有固定cutoff後真正追加撤回：歷史plan仍重現原fit，較晚dataset排除被撤回樣本。

最後兩處guard為：M1 evaluation registry明確只接受整數3／5；SQLite自行建立的0-byte WAL／journal視同不存在，主資料庫空檔仍與缺檔不同，非空WAL的真實寫入仍會改變指紋。大型E2E不因這兩個窄guard重複建立；整合後全專案驗收應以其另存的最終log為準，不能把不同快照的測試數相加當成一次完整執行。

全部上述新QA外網attempt marker均為0。沒有真實fit、2026年重評、來源授權變更、正式資料寫入、Windows工作註冊或模型發布。
