import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("MARKET_DATA_AUTO_REFRESH", "0")
test_hosts = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if host.strip()
]
if "testserver" not in test_hosts:
    test_hosts.append("testserver")
os.environ["DJANGO_ALLOWED_HOSTS"] = ",".join(test_hosts)

import django

django.setup()
