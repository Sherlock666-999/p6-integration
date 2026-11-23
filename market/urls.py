from django.urls import path

from market import views

urlpatterns = [
    path("instruments/", views.instruments, name="instruments"),
    path("intraday/hot/", views.intraday_hot_stocks, name="intraday-hot-stocks"),
    path("quotes/<str:symbol>/", views.quote, name="quote"),
    path("intraday/quotes/<str:symbol>/", views.intraday_quote, name="intraday-quote"),
    path("intraday/candles/<str:symbol>/", views.intraday_candles, name="intraday-candles"),
    path("intraday/analysis/<str:symbol>/", views.intraday_analysis, name="intraday-analysis"),
    path("intraday/next-range/<str:symbol>/", views.next_range, name="next-session-range"),
    path("history/<str:symbol>/", views.history, name="history"),
    path("holdings/<str:symbol>/", views.holdings, name="holdings"),
    path("news/", views.global_news, name="global-news"),
]

handler404 = "market.views.not_found"
handler400 = "market.views.bad_request"
handler500 = "market.views.server_error"
