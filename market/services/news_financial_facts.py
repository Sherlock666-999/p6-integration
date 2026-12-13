"""Conservative extraction of independently interpretable financial facts."""
from decimal import Decimal, InvalidOperation
import re
import unicodedata


MONTHLY_FIELDS = {
    "revenue_thousand_twd": ("營業收入-當月營收", "TWD_thousand"),
    "prior_year_same_month_thousand_twd": ("營業收入-去年當月營收", "TWD_thousand"),
    "prior_month_thousand_twd": ("營業收入-上月營收", "TWD_thousand"),
    "month_yoy_pct": ("營業收入-去年同月增減(%)", "percent_yoy"),
    "month_mom_pct": ("營業收入-上月比較增減(%)", "percent_mom"),
    "ytd_revenue_thousand_twd": ("累計營業收入-當月累計營收", "TWD_thousand"),
    "ytd_previous_thousand_twd": ("累計營業收入-去年累計營收", "TWD_thousand"),
    "ytd_yoy_pct": ("累計營業收入-前期比較增減(%)", "percent_yoy"),
}


def parse_scalar(raw):
    if not isinstance(raw,(str,int,Decimal)) or isinstance(raw,bool):
        return None
    text=str(raw).strip()
    if len(text)>36 or re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?",text) is None:
        return None
    try:
        value=Decimal(text.replace(",",""))
    except InvalidOperation:
        return None
    return format(value,"f") if abs(value)<=Decimal("1000000000000000") else None


def monthly_facts(row,period):
    facts={key:parse_scalar(row.get(column)) for key,(column,_) in MONTHLY_FIELDS.items()}
    facts.update(period_end=period.isoformat(),month_yoy_change_pp=None)
    proof={key:{"source_field":column,"unit":unit} for key,(column,unit) in MONTHLY_FIELDS.items()
           if facts[key] is not None}
    return facts,proof


_NUMBER=r"(?P<number>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
_NEGATION=re.compile(r"尚未|並未|未曾|未(?:增|降|減|調|達|出)|沒有|不(?:會|再|應|增|降|減)|無法|不是|傳聞|否認")
_CONDITIONAL=re.compile(r"預計|估計|假設|可能|倘若|尚在|洽談|目標|預期|可望|擬")
_MOVES=r"(?P<verb>成長|增加|上升|上漲|增長|下降|下滑|減少|下跌|下修|上修|調升|調降)"
_METRIC=r"(?P<metric>核心CPI|CPI|營業利益率|毛利率|資本支出|稅後淨利|淨利|營收|出貨量|需求|訂單|庫存|產能利用率|政策利率|失業率|非農就業(?:人數)?)"
_MOVE=re.compile(_METRIC+r"\s*(?P<basis>年|月)?\s*"+_MOVES+r"\s*"+_NUMBER+r"\s*(?P<unit>個百分點|百分點|基點|萬人|千人|人|%)",re.I)
_EPS=re.compile(r"(?:每股盈餘|EPS)\s*(?:為|達|:)?\s*"+_NUMBER+r"\s*(?P<unit>新台幣元|新臺幣元|美元)",re.I)
_LEVEL=re.compile(_METRIC+r"\s*(?:為|達|:|公布)\s*"+_NUMBER+r"\s*(?P<unit>新台幣億元|新臺幣億元|新台幣百萬元|新臺幣百萬元|美元|%)",re.I)
_GUIDANCE=re.compile(r"(?P<metric>營運展望|營運指引|營收指引|毛利率展望)\s*(?P<verb>上修|下修)")
_PRODUCTION=re.compile(r"(?P<item>[0-9]+(?:\.[0-9]+)?\s*(?:奈米|nm)(?:製程)?)\s*(?:將於|於|在)\s*"
                       r"(?P<period>20[0-9]{2}\s*年(?:第\s*[1-4]\s*季|[0-9]{1,2}\s*月)?)\s*(?:開始)?量產",re.I)
_DOWN={"下降","下滑","減少","下跌","下修","調降"}


def extract_disclosed_facts(body):
    """Use only the matched clause; ambiguous and contradictory claims stay unresolved."""
    text=unicodedata.normalize("NFKC",body or "")
    facts=[]
    for clause in re.split(r"[。；;！？\n]",text):
        if _NEGATION.search(clause):
            continue
        stage="outlook" if _CONDITIONAL.search(clause) else "reported"
        for rule, kind in ((_MOVE,"change"),(_EPS,"level"),(_LEVEL,"level"),(_GUIDANCE,"guidance_revision")):
            for match in rule.finditer(clause):
                fields=match.groupdict()
                value=parse_scalar(fields.get("number"))
                unit=fields.get("unit")
                verb=fields.get("verb")
                basis=fields.get("basis")
                if unit in ("個百分點","百分點"):
                    unit="percentage_point"
                elif unit=="基點":
                    unit="basis_point"
                elif unit=="%":
                    unit={"年":"percent_yoy","月":"percent_mom"}.get(basis,"percent")
                if value is not None and Decimal(value)!=0 and verb in _DOWN:
                    value="-"+value
                facts.append({"metric":fields.get("metric") or "EPS","kind":kind,"value":value,
                              "unit":unit,"basis":basis,"statement":stage,
                              "change_direction":("down" if verb in _DOWN else "up") if verb else None,
                              "evidence":match[0][:100]})
                if len(facts)>=20:
                    return facts
        for match in _PRODUCTION.finditer(clause):
            facts.append({"metric":"量產時間","kind":"production_schedule","value":match["period"],
                          "unit":"calendar_period","product":match["item"],"statement":stage,
                          "evidence":match[0][:100]})
            if len(facts)>=20:
                return facts
    return facts
