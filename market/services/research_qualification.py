"""Independent research-fit, strategy and full-validation gates.

Missing market benchmark cannot block a verified individual-stock cash label.
The original benchmark-dependent label/publication contracts remain unchanged.
"""
from decimal import Decimal, InvalidOperation
import re
from market.services.research_absolute_labels import build_absolute_net_return_label

VERSION = 'research-qualification-three-levels-v1'


def qualify_sample(*, feature_ready, cash_label, strategy_execution_verified=False,
                   benchmark_complete=False, independent_test_complete=False,
                   statistical_validation_complete=False):
    flags = (feature_ready, strategy_execution_verified, benchmark_complete,
             independent_test_complete, statistical_validation_complete)
    if any(type(flag) is not bool for flag in flags):
        raise ValueError('Qualification gates require explicit booleans')
    if not isinstance(cash_label, dict):
        raise ValueError('Retained cash label assessment required')
    ready = cash_label.get('status') == 'ready_research_label'
    if ready:
        try:
            value=cash_label['net_total_return']
            if not isinstance(value,str) or not Decimal(value).is_finite():raise ValueError('Invalid cash value')
        except (KeyError,InvalidOperation) as error:
            raise ValueError('Finite retained exact cash return required') from error
        if (cash_label.get('label_version') not in {'short-absolute-net-return-raw-cash-v1','short-total-return-raw-cash-v2'}
                or re.fullmatch('[a-f0-9]{64}',str(cash_label.get('input_sha256',''))) is None):
            raise ValueError('Versioned exact-cash label digest required')
    if ready and (cash_label.get('net_total_return') is None
                  or cash_label.get('execution_constraints') != 'supplied_source_constraints'
                  or cash_label.get('research_only') is not True
                  or cash_label.get('servable') is not False):
        raise ValueError('Ready status alone is not verified cash evidence')
    a = feature_ready and ready
    b = a and strategy_execution_verified
    c = b and benchmark_complete and independent_test_complete and statistical_validation_complete
    return dict(version=VERSION, MODEL_TRAINABLE=a, BACKTEST_ELIGIBLE=b, FULLY_VALIDATED=c,
                research_only=True, servable=False,
                missing=[name for name, ok in (
                    ('qualified_historical_features', feature_ready), ('verified_mature_stock_cash_label', ready),
                    ('strategy_execution_validation', strategy_execution_verified),
                    ('total_return_benchmark', benchmark_complete),
                    ('independent_historical_test', independent_test_complete),
                    ('statistical_validation', statistical_validation_complete)) if not ok])


def assess_stock_cash_label(**inputs):
    """Existing exact stock cash engine, separate versioned absolute component.

    Never fabricate benchmark levels to satisfy short-total-return-raw-cash-v2.
    Keep this component's target/version distinct in manifests and datasets.
    """
    if 'benchmark_bars' in inputs or 'allow_unverified_execution' in inputs:
        raise ValueError('Stock cash qualification cannot bypass execution or supply a fake benchmark')
    result=build_absolute_net_return_label(**inputs)
    if result.get('missing_reason')=='holding_period_not_matured_at_cutoff':
        result={**result,'status':'pending_maturity'}
    return result
