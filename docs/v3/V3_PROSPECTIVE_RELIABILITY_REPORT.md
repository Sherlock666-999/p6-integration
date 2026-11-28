# 2330 前瞻機率可靠度摘要（只供研究）

每個模型版本、3 日／5 日沿用現有到期證據比對，不合併樣本。每個模型的週報 `prospective_diagnostics.models[].diagnostics.reliability` 以 0.1 為寬度列十個固定區間（左閉右開，最後一格含 1.0），附樣本數、平均預測原始機率、實際正報酬比例。空格兩個比率為 `null`，尚無合格成熟樣本整個摘要為 `null`，不可視為 0% 勝率。樣本沿用現有時點、模型雜湊、目標契約、成熟證據與最新撤回／修正過濾；區間為描述統計，不證明獨立樣本或自然排程。

已核對目前凍結模型的來源為歷史研究報告／固定挑戰者，沒有已核准同口徑凍結參考供正式漂移判定。訓練、原校準器使用期、先前已公開檢視的歷史評估不能當成新的獨立基準。週報仍標 `calibration_drift.status=not_evaluated`，不自動擬合、發布、調整門檻、切換模型或改排程。未進行 Windows 或新行情驗收。

隔離 Python 3.12 / Django 5.2 驗證：`python -m pytest -q tests/test_research_prospective_monitor.py tests/test_research_weekly_monitor.py`，23 項通過；覆蓋邊界 0／0.1／0.9／1、空格、未到期、不相容、回播和撤回，以及真實 Django 命令將測試資料寫入暫存週報，無正式 DB 或外部來源。
