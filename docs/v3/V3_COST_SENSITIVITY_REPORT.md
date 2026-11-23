# V3 交易成本情境補強與固定樣本比較

日期：2026-11-20（台北）。狀態：RESEARCH_ONLY；不構成發布模型或券商交割報價。

## 已完成工程

沿用 `market/services/trading_costs.py` 作為單一成本入口，保留 `tw-stock-standard-rate-v1` 比例估算與既有呼叫行為。新增不可變 `CostProfile`、`compute_buy_cash()`、`compute_sell_cash()`、`compute_roundtrip_net_return()`；研究用參數明列版本、有效日期、費率、折數、最低費、稅率、滑價及來源說明。

- 全部金額使用 Decimal；新核心使用 localcontext precision=34，不改外部 context。
- 買賣手續費 = max(最低費, ROUND_HALF_UP(成交金額 × 基礎費率 × 折數 / 10, 整元))。
- 賣出稅額 = ROUND_DOWN(賣出金額 × 指定稅率, 整元)。此取整口徑沿用專案 `docs/calculation_rules.md`，並非宣稱適用所有券商帳戶。
- 買進總支出 = 買進金額 + 買費；賣出淨額 = 賣出金額 − 賣費 − 稅；淨報酬 = (賣出淨額 − 買進總支出) / 買進總支出。
- 股數為股，bool、0、超限及不符合整股／零股單位均拒絕。每筆代表一次完整買與賣；未模擬分批成交或券商合併結算。
- 滑價情境先使買價增加、賣價減少指定 bps，再向不利方向取合法跳動；不是成交證據，也不代表真實點差或市場衝擊。
- 買賣可提供各自日期生效的設定；任一設定為當沖情境時，禁止跨日持有，避免把優惠稅率套到 3／5 日。
- 價格級距版本限研究的 2025–2026 日期，不自動延伸至未核實年代或未來規則。未實作漲跌停、排隊與成交量限制，所有輸出標示 `assumed_not_observed`。

## 來源與假設邊界

2026-11-20 核對 [證交所營業細則第 94 條](https://twse-regulation.twse.com.tw/tw/law/DOC01.aspx?FLCODE=FL007304&FLNO=94)：券商自行訂定費率；本研究的 0.1425%、20 元最低費及 2.8 折都只是顯式情境，並非統一法定費率。

[證交所臺灣投資指南](https://accessibility.twse.com.tw/zh/about/company/guide.html)列一般股票賣出稅率 0.3%；此輪採普通股隔夜持有情境，不啟用當沖減稅。歷史個別帳戶與逐日適用資格尚未核實。

[營業細則第 62 條](https://twse-regulation.twse.com.tw/ENG/TW/law/DOC01.aspx?FLCODE=FL007304&FLNO=62)列目前普通股跳動：未滿 10 為 .01、未滿 50 為 .05、未滿 100 為 .1、未滿 500 為 .5、未滿 1000 為 1、1000 以上為 5。未將此版本無限延伸至未來。

## 真實本機固定樣本結果

唯讀取得既有 25 檔日 K，先確認資料 manifest 與既有凍結產物完全相同。只取原 6 段 walk-forward 的測試訊號；假設每次 1,000 股、訊號後下一交易日開盤買、指定持有期收盤賣。這是所有 OOS 訊號的配對成本敏感度，不是訓練模型選出的可執行投組。重疊訊號不是獨立交易，不計複利或假裝資金可無限使用。

| 成本情境 | 3 日平均淨報酬（2,574 筆） | 5 日平均淨報酬（2,472 筆） |
| --- | ---: | ---: |
| 保留原比例估算 | -0.6484% | -0.3480% |
| 全額費率、最低 20、整元取整 | -0.6585% | -0.3576% |
| 2.8 折、最低 20、整元取整 | -0.4878% | -0.1861% |
| 全額費率、每邊 10 bps 不利滑價再按級距取整 | -1.0781% | -0.7798% |

三種情境使用相同資料與訊號，無排除列、無重新調參；滑價後的實際價格差可能大於名目 10 bps，因為採不利跳動取整。全數平均為負，不支持可靠勝率或正報酬主張。未為這項描述統計新增獨立樣本假設或置信區間。原模型的訓練標籤與產物未被改寫；如未來更換訓練成本版本，必須重新訓練、校準與驗證。

## 重現與產物

新增 `market/services/research_cost_sensitivity.py`、管理命令 `research_cost_sensitivity`。輸入必須用十進位字串，保存 input SHA256、完整成本設定及成對排除理由；不連資料庫或來源。

```powershell
.\work\v3-qa-env\Scripts\python.exe manage.py research_cost_sensitivity --input work/v3-cost-sensitivity-3d-input.json
.\work\v3-qa-env\Scripts\python.exe manage.py research_cost_sensitivity --input work/v3-cost-sensitivity-5d-input.json
```

本機輸入／輸出：`work/v3-cost-sensitivity-{3,5}d-{input,result}.json`。凍結資料來源：`work/v3-daily-manifest-artifacts-2f4f21c60536465cb5a77db7cbc83f2b.json`。準備腳本 `work/prepare_v3_cost_sensitivity.py` 僅 SELECT 既有日 K，再建立本機 JSON，拒絕覆寫既有輸入。

## 仍未完成

逐筆歷史券商契約、分批成交結算、帳戶適用稅率、公司行動、歷史可得時間、停牌／漲跌停成交限制、排隊與資金容量仍不足。P0 整體未宣稱通過；P2–P5 的統計與資料關卡維持原狀。本輪未部署 8125，未修改行情／新聞功能、成本試算 UI 或正式 MySQL。
