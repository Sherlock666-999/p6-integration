"""Distinct 3/5-session realized labels, never a live prediction or a broker fill."""
from market.services.research_total_return import _build_return_label


LABEL_VERSION = 'short-total-return-raw-cash-v2'


def build_short_return_label(*, exchange, symbol, sessions, signal_date, horizon_sessions,
                             stock_bars, benchmark_bars, action_state, profile, label_as_of,
                             initial_shares=1000, allow_unverified_execution=False):
    """Next session open to session 3/5 close with explicit costs and action coverage.

    Requires the same retained raw path, completed daily inputs and benchmark as
    long labels. Missing coverage is not interpreted as no corporate actions.
    The independent label version must not be mixed with standard-rate estimates.
    """
    if type(horizon_sessions) is not int or horizon_sessions not in {3,5}:
        raise ValueError('short labels require separate 3/5-session horizons')
    return _build_return_label(exchange=exchange,symbol=symbol,sessions=sessions,signal_date=signal_date,
        horizon_sessions=horizon_sessions,stock_bars=stock_bars,benchmark_bars=benchmark_bars,
        action_state=action_state,profile=profile,label_as_of=label_as_of,initial_shares=initial_shares,
        allow_unverified_execution=allow_unverified_execution,label_version=LABEL_VERSION,include_cashflows=True)
