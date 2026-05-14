from django.urls import path

from agent.views import health_check

urlpatterns = [
    path("health/", health_check, name="health-check"),
]
