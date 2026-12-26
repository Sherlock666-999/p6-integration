# API 費用及預算

本機實機請求的用量與費用見 [驗收報告](AI_NEWS_ACCEPTANCE.md)。組織官方帳單以 OpenAI 帳務後台為準。

本機總上限 US$35，到 2027-01-23 為止。日常、深度、手動測試與重大事件的累計上限分別為 US$22、US$6、US$7。單日再限制 US$1.75 與 20 次請求。手動更新冷卻 30 分鐘。餘下 US$5 留作帳戶備用。本機上限不涵蓋組織內其他專案。

每次呼叫先依模型價格、輸出上限及工具用量保留預算。GPT-5.4 搜尋採高上下文、每次最多八次工具呼叫。預估每個工具呼叫帶入 24,000 token，，按預估上下文適用費率與安全因子先保留。這是本機預估，並非供應商的 token 硬上限。收到結果後，依回傳 token 及工具搜尋量核算；實際超出預估的費用仍會入帳，後續請求須重新通過預算檢查。輸入、快取及輸出分別計價，另加 10% 安全因子。超時或缺用量保留原估算。模型失敗或帳戶限流不啟用 SDK 自動重試。

參考費率為 GPT-5.4 每百萬輸入 US$2.50、快取 US$0.25、輸出 US$15。mini 為 US$0.75、US$0.075、US$4.50。搜尋每千次 US$10，另計搜尋內容 token。以官方帳務後台為準。

[GPT-5.4](https://developers.openai.com/api/docs/models/gpt-5.4)／[GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini)／[OpenAI API 定價](https://developers.openai.com/api/docs/pricing)
