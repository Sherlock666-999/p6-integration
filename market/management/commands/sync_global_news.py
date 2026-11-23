import json

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError
from zoneinfo import ZoneInfo

from market.services.global_news import sync_due_sources


class Command(BaseCommand):
    help = "依官方 RSS/Atom 來源同步全球新聞至 MySQL。"

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="忽略來源下一次允許更新時間。")

    def handle(self, *args, **options):
        try:
            records = sync_due_sources(force=options["force"])
        except DatabaseError as exc:
            raise CommandError("資料庫無法完成新聞同步；既有新聞資料未刪除。") from exc
        if not records:
            self.stdout.write("目前各來源尚未到下次同步時間；未連線抓取。")
            return
        for record in records:
            self.stdout.write(json.dumps({
                "source": record.source_key,
                "started_at_taipei": record.started_at.astimezone(ZoneInfo("Asia/Taipei")).isoformat(timespec="seconds"),
                "finished_at_taipei": record.finished_at.astimezone(ZoneInfo("Asia/Taipei")).isoformat(timespec="seconds") if record.finished_at else None,
                "status": record.status,
                "http_status": record.http_status,
                "fetched": record.fetched_count,
                "inserted": record.inserted_count,
                "duplicates": record.duplicate_count,
                "error_code": record.error_code or None,
            }, ensure_ascii=False))

