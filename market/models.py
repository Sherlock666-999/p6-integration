from django.db import models
from django.db.models import Q
from django.utils import timezone


class Instrument(models.Model):
    class Exchange(models.TextChoices):
        TWSE = "TWSE", "臺灣證券交易所"
        TPEX = "TPEX", "證券櫃檯買賣中心"

    class AssetType(models.TextChoices):
        ORDINARY_STOCK = "ordinary_stock", "普通股"
        ETF = "etf", "ETF（目前不提供資料）"

    symbol = models.CharField(max_length=12)
    name = models.CharField(max_length=100)
    exchange = models.CharField(max_length=8, choices=Exchange.choices)
    asset_type = models.CharField(max_length=24, choices=AssetType.choices)
    currency = models.CharField(max_length=3, default="TWD")
    lot_size = models.PositiveIntegerField(default=1000)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "market_instrument"
        constraints = [
            models.UniqueConstraint(fields=["exchange", "symbol"], name="uq_inst_exchange_symbol")
        ]
        indexes = [
            models.Index(fields=["active", "asset_type", "symbol"], name="ix_inst_active_type_symbol")
        ]
        ordering = ["symbol", "exchange"]

    def __str__(self) -> str:
        return f"{self.symbol} {self.name}"


class CompanyProfile(models.Model):
    exchange = models.CharField(max_length=8)
    symbol = models.CharField(max_length=12)
    full_name = models.CharField(max_length=200)
    short_name = models.CharField(max_length=100)
    english_alias = models.CharField(max_length=200, blank=True)
    industry_code = models.CharField(max_length=16, blank=True)
    data_date = models.DateField(null=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "market_companyprofile"
        constraints = [models.UniqueConstraint(fields=["exchange", "symbol"], name="uq_company_exchange_symbol")]


class CompanyFundamentalSnapshot(models.Model):
    """Latest publicly sourced long-horizon fundamentals, scoped to one instrument."""

    instrument = models.OneToOneField(
        Instrument, on_delete=models.CASCADE, related_name="fundamental_snapshot"
    )
    metrics = models.JSONField(default=dict)
    source_urls = models.JSONField(default=dict)
    source_dates = models.JSONField(default=dict)
    fetched_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=16, default="unavailable")

    class Meta:
        db_table = "market_companyfundamentalsnapshot"


class MarketFundamentalSyncState(models.Model):
    """Exchange-wide source status; sync jobs fetch each official dataset once."""

    exchange = models.CharField(max_length=8, unique=True)
    status = models.CharField(max_length=16, default="waiting")
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    last_error_code = models.CharField(max_length=64, blank=True)
    source_status = models.JSONField(default=dict)
    fetched_rows = models.PositiveIntegerField(default=0)
    updated_instruments = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "market_fundamentalsyncstate"


class CompanyAnnouncement(models.Model):
    event_key = models.CharField(max_length=64, unique=True)
    exchange = models.CharField(max_length=8)
    symbol = models.CharField(max_length=12)
    company_name = models.CharField(max_length=200)
    title = models.TextField()
    description = models.TextField(blank=True)
    published_at = models.DateTimeField()
    first_seen_at = models.DateTimeField(default=timezone.now)
    source_url = models.URLField(max_length=1000)

    class Meta:
        db_table = "market_companyannouncement"
        indexes = [models.Index(fields=["exchange", "symbol", "published_at"], name="ix_announcement_company_date")]


class YahooStockNewsSyncState(models.Model):
    class Status(models.TextChoices):
        IDLE = "idle", "尚未同步"
        QUEUED = "queued", "等待背景同步"
        RUNNING = "running", "同步中"
        SUCCESS = "success", "最近同步成功"
        FAILED = "failed", "最近同步失敗"

    instrument = models.OneToOneField(
        Instrument, on_delete=models.CASCADE, related_name="yahoo_news_sync"
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.IDLE)
    requested_at = models.DateTimeField(null=True, blank=True)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    etag = models.CharField(max_length=500, blank=True)
    last_modified = models.CharField(max_length=200, blank=True)
    last_http_status = models.PositiveSmallIntegerField(null=True, blank=True)
    last_error_code = models.CharField(max_length=64, blank=True)
    failure_count = models.PositiveIntegerField(default=0)
    last_fetched_count = models.PositiveIntegerField(default=0)
    last_inserted_count = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "market_yahoostocknewssyncstate"
        indexes = [models.Index(fields=["status", "requested_at"], name="ix_yahoo_news_queued")]


class YahooStockNewsArticle(models.Model):
    instrument = models.ForeignKey(
        Instrument, on_delete=models.CASCADE, related_name="yahoo_stock_news"
    )
    item_key = models.CharField(max_length=64)
    title = models.CharField(max_length=1000)
    summary = models.TextField(blank=True)
    publisher = models.CharField(max_length=200, blank=True)
    original_url = models.URLField(max_length=1000)
    published_at = models.DateTimeField()
    first_seen_at = models.DateTimeField(default=timezone.now)
    fetched_at = models.DateTimeField(default=timezone.now)
    category = models.CharField(max_length=40, default="yahoo_stock_news")
    claim_status = models.CharField(max_length=20, default="reported")
    relation_status = models.CharField(max_length=20, default="direct")
    sentiment = models.CharField(max_length=20, default="待確認")
    confidence = models.CharField(max_length=8, default="低")
    score = models.SmallIntegerField(null=True, blank=True)
    reason = models.TextField(blank=True)
    evidence_terms = models.JSONField(default=list)
    include_in_overall = models.BooleanField(default=False)

    class Meta:
        db_table = "market_yahoostocknewsarticle"
        constraints = [
            models.UniqueConstraint(
                fields=["instrument", "item_key"], name="uq_yahoo_stock_item"
            ),
        ]
        indexes = [
            models.Index(fields=["instrument", "published_at"], name="ix_yahoo_stock_date"),
        ]
        ordering = ["-published_at", "-id"]


class StockEvaluation(models.Model):
    """One coalesced, market-and-symbol scoped evaluation queue and latest result."""

    instrument = models.OneToOneField(
        Instrument, on_delete=models.CASCADE, related_name="evaluation"
    )
    news_status = models.CharField(max_length=12, default="idle")
    news_input_hash = models.CharField(max_length=64, blank=True)
    news_requested_hash = models.CharField(max_length=64, blank=True)
    news_input_snapshot = models.JSONField(default=dict)
    news_requested_snapshot = models.JSONField(default=dict)
    news_result = models.JSONField(default=dict)
    news_data_as_of = models.DateTimeField(null=True, blank=True)
    news_expires_at = models.DateTimeField(null=True, blank=True)
    news_evaluated_at = models.DateTimeField(null=True, blank=True)
    news_version = models.PositiveIntegerField(default=0)
    news_calculation_count = models.PositiveIntegerField(default=0)
    news_requested_at = models.DateTimeField(null=True, blank=True)
    news_lease_until = models.DateTimeField(null=True, blank=True)
    news_change_reason = models.CharField(max_length=40, blank=True)
    news_error_code = models.CharField(max_length=64, blank=True)

    entry_status = models.CharField(max_length=12, default="idle")
    entry_input_hash = models.CharField(max_length=64, blank=True)
    entry_result = models.JSONField(default=dict)
    entry_data_as_of = models.DateTimeField(null=True, blank=True)
    entry_evaluated_at = models.DateTimeField(null=True, blank=True)
    entry_version = models.PositiveIntegerField(default=0)
    entry_calculation_count = models.PositiveIntegerField(default=0)
    entry_change_reason = models.CharField(max_length=40, blank=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "market_stockevaluation"
        indexes = [
            models.Index(fields=["news_status", "news_requested_at"], name="ix_eval_news_queue"),
            models.Index(fields=["entry_status", "updated_at"], name="ix_eval_entry_queue"),
        ]


class StockEvaluationRevision(models.Model):
    class Kind(models.TextChoices):
        NEWS = "news", "新聞評估"
        ENTRY = "entry", "進場評估"

    evaluation = models.ForeignKey(
        StockEvaluation, on_delete=models.CASCADE, related_name="revisions"
    )
    kind = models.CharField(max_length=8, choices=Kind.choices)
    version = models.PositiveIntegerField()
    input_hash = models.CharField(max_length=64)
    data_as_of = models.DateTimeField(null=True, blank=True)
    evaluated_at = models.DateTimeField()
    change_reason = models.CharField(max_length=40)
    result = models.JSONField(default=dict)

    class Meta:
        db_table = "market_stockevaluationrevision"
        constraints = [
            models.UniqueConstraint(
                fields=["evaluation", "kind", "version"], name="uq_eval_revision_version"
            ),
        ]
        indexes = [models.Index(fields=["evaluation", "kind", "evaluated_at"], name="ix_eval_revision_time")]


class DailyPrice(models.Model):
    instrument = models.ForeignKey(Instrument, on_delete=models.PROTECT, related_name="daily_prices")
    trade_date = models.DateField()
    open = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    high = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    low = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    close = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    volume_shares = models.BigIntegerField(null=True, blank=True)
    source = models.CharField(max_length=80)
    fetched_at = models.DateTimeField()

    class Meta:
        db_table = "market_dailyprice"
        constraints = [
            models.UniqueConstraint(fields=["instrument", "trade_date"], name="uq_daily_instrument_date"),
            models.CheckConstraint(
                check=Q(volume_shares__isnull=True) | Q(volume_shares__gte=0),
                name="ck_daily_volume_nonnegative",
            ),
        ]
        ordering = ["trade_date"]


class QuoteCache(models.Model):
    class DataMode(models.TextChoices):
        DEMO = "demo", "示範資料"
        AFTER_HOURS = "after_hours", "盤後資料"

    class Status(models.TextChoices):
        OK = "ok", "可用"
        STALE = "stale", "過期"
        UPDATE_FAILED = "update_failed", "更新失敗"
        UNAVAILABLE = "unavailable", "不可用"

    class MarketState(models.TextChoices):
        OPEN = "open", "交易中"
        CLOSED = "closed", "已收盤"
        UNKNOWN = "unknown", "未知"

    instrument = models.ForeignKey(Instrument, on_delete=models.PROTECT, related_name="quote_caches")
    source = models.CharField(max_length=80)
    data_mode = models.CharField(max_length=16, choices=DataMode.choices)
    price = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    trade_date = models.DateField(null=True, blank=True)
    last_trade_at = models.DateTimeField(null=True, blank=True)
    provider_asof = models.DateTimeField(null=True, blank=True)
    fetched_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_attempt_at = models.DateTimeField(default=timezone.now)
    last_error_code = models.CharField(max_length=64, null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.UNAVAILABLE)
    market_state = models.CharField(max_length=16, choices=MarketState.choices, default=MarketState.UNKNOWN)

    class Meta:
        db_table = "market_quotecache"
        constraints = [
            models.UniqueConstraint(
                fields=["instrument", "source", "data_mode"],
                name="uq_quote_inst_source_mode",
            ),
            models.CheckConstraint(
                check=Q(price__isnull=True) | Q(price__gt=0),
                name="ck_quote_price_positive",
            ),
            models.CheckConstraint(
                check=(Q(status="unavailable", price__isnull=True)
                           | Q(status__in=["ok", "stale", "update_failed"], price__isnull=False)),
                name="ck_quote_status_price",
            ),
        ]


class IntradayQuoteCache(models.Model):
    class DataMode(models.TextChoices):
        DEMO = "demo", "示範資料"
        REALTIME = "realtime", "即時行情"

    class Status(models.TextChoices):
        OK = "ok", "有成交資料"
        NO_TRADE = "no_trade", "本次來源無成交"
        STALE = "stale", "來源資料較舊"
        UPDATE_FAILED = "update_failed", "更新失敗"
        UNAVAILABLE = "unavailable", "不可用"

    class MarketState(models.TextChoices):
        OPEN = "open", "交易中"
        CLOSED = "closed", "已收盤"
        UNKNOWN = "unknown", "未知"

    instrument = models.ForeignKey(Instrument, on_delete=models.PROTECT, related_name="intraday_quotes")
    source = models.CharField(max_length=80)
    data_mode = models.CharField(max_length=16, choices=DataMode.choices)
    provider_date = models.DateField(null=True, blank=True)
    trade_date = models.DateField(null=True, blank=True)
    last_trade_price = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    last_trade_at = models.DateTimeField(null=True, blank=True)
    provider_asof = models.DateTimeField(null=True, blank=True)
    fetched_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    last_error_code = models.CharField(max_length=64, null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.UNAVAILABLE)
    market_state = models.CharField(max_length=16, choices=MarketState.choices, default=MarketState.UNKNOWN)
    is_trial = models.BooleanField(default=False)
    is_close = models.BooleanField(default=False)
    is_delayed_close = models.BooleanField(default=False)

    class Meta:
        db_table = "market_intradayquotecache"
        constraints = [
            models.UniqueConstraint(
                fields=["instrument", "source", "data_mode"],
                name="uq_intraday_inst_source_mode",
            ),
            models.CheckConstraint(
                check=Q(last_trade_price__isnull=True) | Q(last_trade_price__gt=0),
                name="ck_intraday_trade_price_positive",
            ),
        ]
        indexes = [models.Index(fields=["source", "data_mode", "expires_at"], name="ix_intraday_expiry")]


class HistoricalSeriesCache(models.Model):
    class Status(models.TextChoices):
        OK = "ok", "可用"
        EMPTY = "empty", "無資料"
        UPDATE_FAILED = "update_failed", "更新失敗"
        UNAVAILABLE = "unavailable", "不可用"

    instrument = models.ForeignKey(Instrument, on_delete=models.PROTECT, related_name="historical_series")
    source = models.CharField(max_length=80)
    timeframe = models.CharField(max_length=1, default="D")
    adjusted = models.BooleanField(default=False)
    fetched_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    last_error_code = models.CharField(max_length=64, null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.UNAVAILABLE)
    data_start = models.DateField(null=True, blank=True)
    data_end = models.DateField(null=True, blank=True)
    row_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "market_historicalseriescache"
        constraints = [
            models.UniqueConstraint(
                fields=["instrument", "source", "timeframe", "adjusted"],
                name="uq_history_series_variant",
            ),
            models.CheckConstraint(
                check=models.Q(timeframe="D"),
                name="ck_history_daily_timeframe",
            ),
        ]
        indexes = [models.Index(fields=["source", "expires_at"], name="ix_history_expiry")]


class HistoricalCandle(models.Model):
    series = models.ForeignKey(HistoricalSeriesCache, on_delete=models.CASCADE, related_name="candles")
    trade_date = models.DateField()
    open = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    high = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    low = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    close = models.DecimalField(max_digits=18, decimal_places=4)
    volume_shares = models.BigIntegerField(null=True, blank=True)

    class Meta:
        db_table = "market_historicalcandle"
        constraints = [
            models.UniqueConstraint(fields=["series", "trade_date"], name="uq_history_series_date"),
            models.CheckConstraint(check=models.Q(close__gt=0), name="ck_history_close_positive"),
            models.CheckConstraint(
                check=models.Q(volume_shares__isnull=True) | models.Q(volume_shares__gte=0),
                name="ck_history_volume_nonnegative",
            ),
        ]
        ordering = ["trade_date"]


class MinuteCandle(models.Model):
    """A vendor-published one-minute candle; forming bars are never stored."""

    instrument = models.ForeignKey(Instrument, on_delete=models.PROTECT, related_name="minute_candles")
    started_at = models.DateTimeField()
    trade_date = models.DateField()
    open = models.DecimalField(max_digits=18, decimal_places=4)
    high = models.DecimalField(max_digits=18, decimal_places=4)
    low = models.DecimalField(max_digits=18, decimal_places=4)
    close = models.DecimalField(max_digits=18, decimal_places=4)
    volume_lots = models.PositiveBigIntegerField()
    source = models.CharField(max_length=80, default="FugleMinuteCandleProvider")
    completed = models.BooleanField(default=True)

    class Meta:
        db_table = "market_minutecandle"
        constraints = [
            models.UniqueConstraint(fields=["instrument", "started_at"], name="uq_minute_inst_time"),
            models.CheckConstraint(check=Q(open__gt=0) & Q(high__gt=0) & Q(low__gt=0) & Q(close__gt=0), name="ck_minute_prices_positive"),
            models.CheckConstraint(check=Q(volume_lots__gte=0), name="ck_minute_volume_nonnegative"),
        ]
        indexes = [models.Index(fields=["instrument", "trade_date", "started_at"], name="ix_minute_inst_date_time")]
        ordering = ["started_at"]


class MinuteCandleSyncState(models.Model):
    class Status(models.TextChoices):
        WAITING = "waiting", "等待同步"
        OK = "ok", "完成"
        PARTIAL = "partial", "部分可用"
        FAILED = "failed", "同步失敗"
        UNAVAILABLE = "unavailable", "資料不可用"

    instrument = models.OneToOneField(Instrument, on_delete=models.CASCADE, related_name="minute_sync")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.WAITING)
    intraday_fetched_at = models.DateTimeField(null=True, blank=True)
    historical_fetched_at = models.DateTimeField(null=True, blank=True)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    latest_completed_at = models.DateTimeField(null=True, blank=True)
    history_data_start = models.DateField(null=True, blank=True)
    history_data_end = models.DateField(null=True, blank=True)
    row_count = models.PositiveIntegerField(default=0)
    last_error_code = models.CharField(max_length=64, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "market_minutecandlesyncstate"
        indexes = [models.Index(fields=["status", "next_attempt_at"], name="ix_minute_sync_retry")]


class MinuteCandleSubscription(models.Model):
    instrument = models.OneToOneField(Instrument, on_delete=models.CASCADE, related_name="minute_subscription")
    active_until = models.DateTimeField()
    last_seen_at = models.DateTimeField()

    class Meta:
        db_table = "market_minutecandlesubscription"
        indexes = [models.Index(fields=["active_until", "last_seen_at"], name="ix_minute_sub_active")]


class MarketIndexMinuteCandle(models.Model):
    """Completed index minute bars; Fugle volume is turnover in TWD, not shares."""

    index_code = models.CharField(max_length=12)
    started_at = models.DateTimeField()
    trade_date = models.DateField()
    open = models.DecimalField(max_digits=18, decimal_places=4)
    high = models.DecimalField(max_digits=18, decimal_places=4)
    low = models.DecimalField(max_digits=18, decimal_places=4)
    close = models.DecimalField(max_digits=18, decimal_places=4)
    turnover_amount = models.BigIntegerField()
    source = models.CharField(max_length=80, default="FugleMinuteCandleProvider")
    completed = models.BooleanField(default=True)

    class Meta:
        db_table = "market_indexminutecandle"
        constraints = [
            models.UniqueConstraint(fields=["index_code", "started_at"], name="uq_index_minute_time"),
            models.CheckConstraint(check=Q(turnover_amount__gte=0), name="ck_index_turnover_nonnegative"),
        ]
        indexes = [models.Index(fields=["index_code", "trade_date", "started_at"], name="ix_index_minute_date_time")]
        ordering = ["started_at"]


class MarketIndexMinuteSyncState(models.Model):
    index_code = models.CharField(max_length=12, unique=True)
    status = models.CharField(max_length=16, default="waiting")
    intraday_fetched_at = models.DateTimeField(null=True, blank=True)
    historical_fetched_at = models.DateTimeField(null=True, blank=True)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    latest_completed_at = models.DateTimeField(null=True, blank=True)
    history_data_start = models.DateField(null=True, blank=True)
    history_data_end = models.DateField(null=True, blank=True)
    row_count = models.PositiveIntegerField(default=0)
    last_error_code = models.CharField(max_length=64, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "market_indexminutesyncstate"
        indexes = [models.Index(fields=["status", "next_attempt_at"], name="ix_index_sync_retry")]


class InstitutionalFlowDaily(models.Model):
    """Official daily investor net shares; foreign excludes foreign dealers."""

    exchange = models.CharField(max_length=8)
    symbol = models.CharField(max_length=12)
    trade_date = models.DateField()
    foreign_net_shares = models.BigIntegerField()
    trust_net_shares = models.BigIntegerField()
    dealer_net_shares = models.BigIntegerField()
    source = models.CharField(max_length=40)
    source_url = models.URLField(max_length=1000)
    fetched_at = models.DateTimeField()

    class Meta:
        db_table = "market_institutionalflowdaily"
        constraints = [
            models.UniqueConstraint(fields=["exchange", "symbol", "trade_date"], name="uq_inst_flow_market_symbol_day"),
        ]
        indexes = [models.Index(fields=["exchange", "symbol", "trade_date"], name="ix_inst_flow_symbol_day")]
        ordering = ["trade_date"]


class InstitutionalFlowSyncState(models.Model):
    exchange = models.CharField(max_length=8, unique=True)
    status = models.CharField(max_length=16, default="waiting")
    latest_trade_date = models.DateField(null=True, blank=True)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    last_http_status = models.PositiveSmallIntegerField(null=True, blank=True)
    last_error_code = models.CharField(max_length=64, blank=True)
    failure_count = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "market_institutionalflowsyncstate"


class ProviderControl(models.Model):
    provider = models.CharField(max_length=80, unique=True)
    window_started_at = models.DateTimeField(null=True, blank=True)
    requests_in_window = models.PositiveIntegerField(default=0)
    next_request_at = models.DateTimeField(null=True, blank=True)
    backoff_until = models.DateTimeField(null=True, blank=True)
    failure_count = models.PositiveIntegerField(default=0)
    last_error_code = models.CharField(max_length=64, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "market_providercontrol"


class ProviderSymbolUse(models.Model):
    provider = models.CharField(max_length=80)
    symbol = models.CharField(max_length=12)
    active_until = models.DateTimeField()
    last_seen_at = models.DateTimeField()

    class Meta:
        db_table = "market_providersymboluse"
        constraints = [
            models.UniqueConstraint(fields=["provider", "symbol"], name="uq_provider_symbol_use"),
        ]
        indexes = [models.Index(fields=["provider", "active_until"], name="ix_provider_symbol_expiry")]


class RefreshState(models.Model):
    provider = models.CharField(max_length=80)
    scope = models.CharField(max_length=120)
    lease_until = models.DateTimeField(null=True, blank=True)
    lease_token = models.CharField(max_length=32, null=True, blank=True)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_error_code = models.CharField(max_length=64, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "market_refreshstate"
        constraints = [
            models.UniqueConstraint(fields=["provider", "scope"], name="uq_refresh_provider_scope")
        ]


class GlobalNewsEvent(models.Model):
    event_key = models.CharField(max_length=64, unique=True)
    title = models.CharField(max_length=500)
    category = models.CharField(max_length=40, default="general")
    summary_zh = models.TextField()
    fact_codes = models.JSONField(default=list)
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "market_globalnewsevent"
        indexes = [models.Index(fields=["published_at"], name="ix_news_event_published")]
        ordering = ["-published_at", "-id"]


class GlobalNewsArticle(models.Model):
    event = models.ForeignKey(GlobalNewsEvent, on_delete=models.CASCADE, related_name="articles")
    source_key = models.CharField(max_length=40)
    source_name = models.CharField(max_length=120)
    title = models.CharField(max_length=500)
    source_text = models.TextField(blank=True)
    original_url = models.TextField()
    url_sha256 = models.CharField(max_length=64)
    published_at = models.DateTimeField(null=True, blank=True)
    fetched_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "market_globalnewsarticle"
        constraints = [
            models.UniqueConstraint(fields=["source_key", "url_sha256"], name="uq_news_source_url_hash")
        ]
        indexes = [
            models.Index(fields=["source_key", "published_at"], name="ix_news_source_published"),
            models.Index(fields=["event", "published_at"], name="ix_news_event_article_date"),
        ]
        ordering = ["-published_at", "-id"]


class GlobalNewsSyncState(models.Model):
    source_key = models.CharField(max_length=40, unique=True)
    source_name = models.CharField(max_length=120)
    feed_url = models.URLField(max_length=1000)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    etag = models.CharField(max_length=500, blank=True)
    last_modified = models.CharField(max_length=200, blank=True)
    last_http_status = models.PositiveSmallIntegerField(null=True, blank=True)
    last_error_code = models.CharField(max_length=64, blank=True)
    failure_count = models.PositiveIntegerField(default=0)
    last_fetched_count = models.PositiveIntegerField(default=0)
    last_inserted_count = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "market_globalnewssyncstate"


class GlobalNewsSyncLog(models.Model):
    source_key = models.CharField(max_length=40)
    source_name = models.CharField(max_length=120)
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20)
    http_status = models.PositiveSmallIntegerField(null=True, blank=True)
    fetched_count = models.PositiveIntegerField(default=0)
    inserted_count = models.PositiveIntegerField(default=0)
    duplicate_count = models.PositiveIntegerField(default=0)
    error_code = models.CharField(max_length=64, blank=True)

    class Meta:
        db_table = "market_globalnewssynclog"
        indexes = [models.Index(fields=["source_key", "started_at"], name="ix_news_sync_source_time")]
        ordering = ["-started_at", "-id"]
