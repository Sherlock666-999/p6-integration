from django.urls import path

from market import v3_views

urlpatterns = [
    path("research-observations/<str:symbol>/",v3_views.research_observations,name="v3-research-observations"),
    path("experiments/<str:symbol>/",v3_views.historical_experiment,name="v3-historical-experiment"),
    path("overview/<str:symbol>/",v3_views.stock_status,{"kind":"overview"},name="v3-overview"),
    path("model-status/",v3_views.model_status,name="v3-model-status"),
    path("data-coverage/",v3_views.data_coverage,name="v3-data-coverage"),
    path("predictions/<str:symbol>/",v3_views.stock_status,name="v3-predictions"),
    path("intraday-entry/<str:symbol>/",v3_views.stock_status,{"kind":"intraday"},name="v3-intraday-entry"),
    path("next-limit/<str:symbol>/",v3_views.stock_status,{"kind":"next_limit"},name="v3-next-limit"),
    path("long-term/<str:symbol>/",v3_views.stock_status,{"kind":"long_term"},name="v3-long-term"),
    path("prediction-history/<str:symbol>/",v3_views.stock_status,{"kind":"history"},name="v3-prediction-history"),
]
