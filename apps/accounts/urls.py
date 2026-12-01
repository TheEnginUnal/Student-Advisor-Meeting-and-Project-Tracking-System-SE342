from django.urls import path

from apps.accounts import views

app_name = "accounts"

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("giris/", views.UserLoginView.as_view(), name="login"),
    path("cikis/", views.logout_view, name="logout"),
    path("kayit/", views.RegisterChoiceView.as_view(), name="register_choice"),
    path("kayit/<slug:kind>/", views.RegisterView.as_view(), name="register"),
    path("ogrenci/", views.StudentHomeView.as_view(), name="student_home"),
    path("ogretim-uyesi/", views.AdvisorHomeView.as_view(), name="advisor_home"),
    path("profil/", views.ProfileView.as_view(), name="profile"),
    path("profil/duzenle/", views.ProfileUpdateView.as_view(), name="profile_edit"),
    path("profil/sifre/", views.UserPasswordChangeView.as_view(), name="password_change"),
    path("profil/hesabi-kapat/", views.DeactivateView.as_view(), name="deactivate"),
]
