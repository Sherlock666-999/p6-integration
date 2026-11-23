"""Conservative PIT revenue and TTM accounting; no annualized YTD shortcuts."""

import calendar
from datetime import date
from decimal import Decimal,localcontext

from market.services.research_total_return import TAIPEI


def previous_quarter(period):
    month=period.month-3
    year=period.year
    if month<=0:
        year-=1
        month+=12
    return date(year,month,calendar.monthrange(year,month)[1])


def financial_features(releases,*,prediction_at,sector_group):
    today=prediction_at.astimezone(TAIPEI).date()
    rows=[]
    for row in releases:
        row.row()
        if row.available_at is not None and row.available_at<=prediction_at and row.period_end<=today:
            rows.append(row)
    used=[]
    result={"monthly_revenue_yoy":None,"net_margin_ttm":None,"revenue_missing_reason":None,
            "margin_missing_reason":None,"latest_revenue_period":None,"latest_profit_period":None}
    with localcontext() as context:
        context.prec=34
        revenue=[row for row in rows if row.metric=="monthly_revenue.year_over_year_pct"]
        if not revenue:
            result["revenue_missing_reason"]="monthly_revenue_unavailable_at_cutoff"
        else:
            latest=max(row.period_end for row in revenue)
            chosen=[row for row in revenue if row.period_end==latest]
            used.extend(chosen)
            result["latest_revenue_period"]=latest.isoformat()
            if (today-latest).days>75:
                result["revenue_missing_reason"]="monthly_revenue_stale_over_75_days"
            elif any(row.unit!="percent" or row.period_basis!="single_period" or row.value is None for row in chosen):
                result["revenue_missing_reason"]="monthly_revenue_unit_basis_or_value_unknown"
            elif len({row.value for row in chosen})!=1:
                result["revenue_missing_reason"]="monthly_revenue_source_conflict"
            else:
                result["monthly_revenue_yoy"]=str(chosen[0].value/Decimal(100))
        if sector_group=="financial":
            result["margin_missing_reason"]="manufacturing_margin_not_applicable_to_financial_sector"
        else:
            profit=[row for row in rows if row.metric in {"profit.revenue_thousand_twd","profit.net_income_thousand_twd"}]
            quarters=[row.period_end for row in profit if row.period_end.month in {3,6,9,12}
                      and row.period_end.day==calendar.monthrange(row.period_end.year,row.period_end.month)[1]]
            if not quarters:
                result["margin_missing_reason"]="profit_history_unavailable_at_cutoff"
            else:
                latest=max(quarters)
                result["latest_profit_period"]=latest.isoformat()
                periods=[latest]
                for _ in range(3):
                    periods.append(previous_quarter(periods[-1]))
                candidates=[]
                conflicting=False
                quarter_values={}
                for source in sorted({row.source for row in profit}):
                    selected=[row for row in profit if row.source==source]
                    lookup={(row.period_end,row.metric,row.period_basis):row for row in selected}
                    totals=[]
                    consumed=[]
                    for metric in ("profit.revenue_thousand_twd","profit.net_income_thousand_twd"):
                        values=[]
                        for period in periods:
                            possibilities=[]
                            single=lookup.get((period,metric,"single_period"))
                            if single and single.unit=="TWD_thousand" and single.value is not None:
                                possibilities.append(single.value)
                                consumed.append(single)
                            current=lookup.get((period,metric,"year_to_date"))
                            if current and current.unit=="TWD_thousand" and current.value is not None:
                                if period.month==3:
                                    possibilities.append(current.value)
                                    consumed.append(current)
                                else:
                                    prior=lookup.get((previous_quarter(period),metric,"year_to_date"))
                                    if prior and prior.unit==current.unit and prior.value is not None:
                                        possibilities.append(current.value-prior.value)
                                        consumed.extend((current,prior))
                            if len(set(possibilities))>1:
                                conflicting=True
                            if not possibilities or len(set(possibilities))!=1:
                                break
                            quarter_values.setdefault((period,metric),set()).add(possibilities[0])
                            values.append(possibilities[0])
                        totals.append(sum(values,Decimal(0)) if len(values)==4 else None)
                    used.extend(consumed)
                    if None not in totals:
                        candidates.append(tuple(totals))
                if conflicting or any(len(values)>1 for values in quarter_values.values()):
                    result["margin_missing_reason"]="ttm_profit_source_or_basis_conflict"
                elif (today-latest).days>185:
                    result["margin_missing_reason"]="quarterly_history_stale_over_185_days"
                elif not candidates:
                    result["margin_missing_reason"]="four_consistent_consecutive_quarters_missing"
                elif len(set(candidates))!=1:
                    result["margin_missing_reason"]="ttm_profit_source_conflict"
                elif candidates[0][0]<=0:
                    result["margin_missing_reason"]="ttm_revenue_nonpositive"
                else:
                    result["net_margin_ttm"]=str(candidates[0][1]/candidates[0][0])
    unique={(row.source,row.period_end,row.metric,row.period_basis,row.revision):row for row in used}
    return result,list(unique.values())
