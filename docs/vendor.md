# 本機第三方靜態資源

## Chart.js

- 套件：Chart.js `4.5.1`，UMD minified bundle。
- 來源：npm 官方套件登錄檔 `https://registry.npmjs.org/chart.js/-/chart.js-4.5.1.tgz`。
- 授權：MIT；授權全文隨附於 `market/static/market/vendor/CHARTJS-LICENSE.md`。
- npm metadata 的 `dist.integrity` 為 `sha512-`；下載 tarball 本機計算結果與其完全相同。
- tarball SHA-256：`F540D98468457AC7A0AABB32006DFB066297E096C5EA063A5D80AA973D1C337A`。
- 本機執行檔：`market/static/market/vendor/chart.umd.min.js`；頁面不連線到 CDN、遠端字體或 Chart.js 外部服務。

Chart.js 僅繪製歷史資料。圖表座標會將 close 字串轉成 JavaScript Number；該轉換不參與費用、股數、預算、損益或損益兩平計算。`null` 收盤價保留為圖表缺口。
