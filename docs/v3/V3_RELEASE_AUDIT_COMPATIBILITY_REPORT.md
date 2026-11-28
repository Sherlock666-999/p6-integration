# V3 模型候選審查與安全回退：不相容的舊報告

- 狀態：研究安全工程。發布、正式模型復原、正式環境啟用仍未完成。
- 問題：舊登記器接受不完整的 JSON 報告。某筆報告若把樣本外結果或 folds 存成錯誤形狀，`audit_release_candidates` 會整批失敗；同一筆報告也會卡住研究控制回退。
- 新版 `v3-reported-gates-v2`：對不相容報告列 `invalid_evaluation_report_shape`，其通過值為 false；繼續審查其他候選。可比較筆數只收整數，不接受浮點格式。完整報告仍使用原本研究門檻。登記器的雜湊檢查、審查的正式前置阻礙、不供正式服務的保護均不變。
- 回退仍只寫獨立研究控制台帳，把指定候選切到 `disabled`。預覽不改台帳，既有歷史不被重寫，沒有替換正式模型。
- 隔離驗收：`python -m pytest -q tests/test_research_release_audit.py tests/test_research_governance.py`，Python 3.12 / Django 5.2，34 項通過，3 項 Windows PowerShell 專屬案例略過。實際呼叫 Django 的唯讀審查及研究控制命令，只使用暫存 SQLite；驗證舊報告被拒、其他候選可讀、回退由預覽到 `disabled`、登記檔位元不變。未接正式 MySQL、行情來源或排程，不代表模型績效通過。
