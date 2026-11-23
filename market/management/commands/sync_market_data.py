from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from market.services.market_data import refresh_market_data


class Command(BaseCommand):
    help = "同步證交所最新可用的上市普通股盤後日行情。"

    def handle(self, *args, **options):
        try:
            result = refresh_market_data(allow_before_close=True)
        except DatabaseError as exc:
            raise CommandError("資料庫無法完成盤後行情同步。") from exc
        if result.status == "updated":
            self.stdout.write(self.style.SUCCESS("盤後行情已同步；交易日、來源日期與時間戳記依資料保留。"))
            return
        if result.status == "up_to_date":
            self.stdout.write("今天已完成同步，未重抓或新增重複資料。")
            return
        if result.status == "busy":
            self.stdout.write("另一個同步工作持有刷新租約，本次未重複呼叫上游。")
            return
        if result.status == "cooldown":
            self.stdout.write(f"上游目前冷卻中；約 {result.retry_after_seconds} 秒後可再試。")
            return
        if result.status == "lease_lost":
            self.stdout.write("刷新租約已到期或被更新的工作取代；舊結果未寫入。")
            return
        if result.status == "failed":
            raise CommandError(f"盤後行情同步失敗（{result.error_code}）；保留最後成功資料。")
        self.stdout.write(f"本次未同步（{result.status}）。")
