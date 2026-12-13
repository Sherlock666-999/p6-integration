"""The stock switcher follows configured membership, not all-market search."""
from django.test import Client, override_settings

DEFAULT = ("2330", "TWSE", "台積電")
PICKS = (DEFAULT, ("2303", "TWSE", "聯電"), ("6770", "TWSE", "力積電"),
         ("2454", "TWSE", "聯發科"), ("3711", "TWSE", "日月光投控"))


@override_settings(P6_STOCK_UNIVERSE=PICKS)
def test_picker_follows_configuration_and_preserves_selected_research_link():
    client = Client()
    for code, market, _ in PICKS:
        page = client.get("/", {"symbol": code, "market": market}).content.decode()
        assert 'for="stock-select">選擇股票' in page and 'id="stock-search"' not in page
        options = page.split('<select id="stock-select"', 1)[1].split("</select>", 1)[0]
        assert options.count("<option ") == len(PICKS)
        assert options.count(" selected>") == 1 and f" selected>{code} " in options
        assert [row.split('"')[0] for row in options.split('<option value="')[1:]] == [row[0] for row in PICKS]
        assert f'href="/research/?symbol={code}&amp;market={market}"' in page
        assert f'data-symbol="{code}" data-market="{market}"' in page
        research = client.get("/research/", {"symbol": code}).content.decode()
        assert '<select id="research-symbol" name="symbol"' in research
        assert f'<option value="{code}" selected>' in research
        assert f'href="/?symbol={code}&amp;market={market}"' in research
        assert 'id="research-market"' not in research


@override_settings(P6_STOCK_UNIVERSE=(DEFAULT,))
def test_single_stock_and_old_out_of_scope_link_cannot_trigger_another_lookup():
    page = Client().get("/?symbol=2454&market=TWSE").content.decode()
    picker = page.split('<select id="stock-select"', 1)[1].split("</select>", 1)[0]
    assert picker.count("<option ") == 1 and ' selected>2330 台積電' in picker
    assert 'data-symbol="2330" data-market="TWSE"' in page
    assert 'data-symbol="2454"' not in page


@override_settings(P6_STOCK_UNIVERSE=(DEFAULT, ("6488", "TPEX", '甲"><script>壞</script>&乙')))
def test_options_are_escaped_and_research_form_infers_the_configured_market():
    for route in ("/", "/research/"):
        result = Client().get(route, {"symbol": "6488"})
        assert result.status_code == 200
        page = result.content.decode()
        assert 'data-symbol="6488" data-market="TPEX"' in page
        assert '甲&quot;&gt;&lt;script&gt;壞&lt;/script&gt;&amp;乙' in page
        assert "<script>壞</script>" not in page
