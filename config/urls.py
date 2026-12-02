from django.urls import include, path

# Not: Teslim dosyaları (MEDIA_ROOT) herkese açık sunulmaz; yalnızca yetki kontrolü yapan
# tasks:download adresinden indirilebilir.
urlpatterns = [
    path("", include("apps.accounts.urls")),
    path("", include("apps.projects.urls")),
    path("", include("apps.tasks.urls")),
]
