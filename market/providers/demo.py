from decimal import Decimal


class DemoProvider:
    name = "DemoProvider"
    data_mode = "demo"

    fixtures = (
        {"symbol": "2330", "name": "台積電（示範）", "exchange": "TWSE", "price": Decimal("600.00")},
        {"symbol": "2317", "name": "鴻海（示範）", "exchange": "TWSE", "price": Decimal("100.00")},
        {"symbol": "2454", "name": "聯發科（示範）", "exchange": "TWSE", "price": Decimal("1235.00")},
        {"symbol": "2303", "name": "聯電（示範）", "exchange": "TWSE", "price": Decimal("50.00")},
    )

    def quotes(self):
        return self.fixtures
