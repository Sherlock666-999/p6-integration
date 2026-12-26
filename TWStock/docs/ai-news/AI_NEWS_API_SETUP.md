# 設定及啟動 AI 市場情報

1. 在 [OpenAI API Projects](https://platform.openai.com/settings/organization/projects) 選擇或建立 TWStock-News-AI，再產生該專案的金鑰。
2. 在電腦本機 TWStock/.env 填入 OPENAI_API_KEY。需要指定專案時另填 OPENAI_PROJECT_ID。服務每次工作開始會讀取，無須為此重啟網站。
3. 在 TWStock 目錄用既有 start.bat 啟動網站。若在新機安裝，先安裝 requirements.txt，並在 Windows 台北時間執行 register-ai-news.ps1。
4. 開啟 http://127.0.0.1:8126/#news，按「更新情報」。也可在 TWStock 目錄執行 .venv\Scripts\python.exe -m ai_news.scheduler --manual。
5. 以本機 status、latest、usage 端點核對結果及費用，於 OpenAI 專案後台核對官方用量。API 回傳只顯示安全狀態。請將金鑰留在本機設定。

排程為 06:30、08:30、09:30、11:30、13:40、16:30、20:15、23:00。20:15 產生深度報告。主機須開機並登入，不喚醒電腦，錯過的時點不回補。瀏覽、換股與重新整理只讀已保存資料。

新版報告可在「新聞與公告」檢視四個市場情緒、指數、分析信心、資料日期及四檔比較。若選到舊報告，該版沒有的欄位以空白或未記錄顯示。
