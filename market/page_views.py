from django.conf import settings
from django.shortcuts import render
from django.views.decorators.http import require_GET


@require_GET
def home(request):
    return render(request, "market/home.html", {
        "intraday_quote_mode": settings.INTRADAY_QUOTE_MODE,
        "readonly_acceptance": getattr(settings,"INTRADAY_READ_ONLY_CACHE",False),
    })
