from django.urls import include, path
from django.conf import settings
from django.contrib.staticfiles.urls import staticfiles_urlpatterns

from market import views
from market import page_views
from market import probabilistic_views

urlpatterns = [
    path("", page_views.home, name="home"),
    path("research/", page_views.research, name="research"),
    path("api/v4/forecasts/<str:symbol>/", probabilistic_views.forecasts, name="probabilistic-forecasts"),
    path("api/v1/", include("market.urls")),
    path("api/v3/", include("market.v3_urls")),
    path("local/ci-status/", page_views.ci_status, name="local_ci_status"),
    path("healthz", views.healthz, name="healthz"),
    path("readyz", views.readyz, name="readyz"),
]
if settings.DEBUG:
    urlpatterns += staticfiles_urlpatterns()

handler400 = "market.views.bad_request"
handler404 = "market.views.not_found"
handler500 = "market.views.server_error"
