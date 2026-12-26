# API 費用及預算

目前本機請求 0 次，核算費用 US$0，未核算保留 US$0。實際組織餘額尚未驗證。

本機總上限 US$35，到 2027-01-23 為止。日常、深度、手動測試與重大事件的累計上限分別為 US$22、US$6、US$7。單日再限制 US$1.75 與 20 次請求。手動更新冷卻 30 分鐘。餘下 US$5 留作帳戶備用。本機上限不涵蓋組織內其他專案。

每次呼叫先依模型價格、輸出上限及工具用量保留預算。搜尋先保留 mini 完整上下文代價，之後依回傳 token 及可見搜索量釋放差額。輸入、快取及輸出分別計價，另加 10% 安全因子。超時或缺用量保留原估算。模型失敗或帳戶限流不啟用 SDK 自動重試。

參考費率為 GPT-5.4 每百萬輸入 US$2.50、快取 US$0.25、輸出 US$15。mini 為 US$0.75、US$0.075、US$4.50。搜尋每千次 US$10，另計搜尋內容 token。以官方帳務後台為準。

[GPT-5.4](https://developers.openai.com/api/docs/models/gpt-5.4)／[GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini)／[OpenAI API 定價](https://developers.openai.com/api/docs/pricing)
