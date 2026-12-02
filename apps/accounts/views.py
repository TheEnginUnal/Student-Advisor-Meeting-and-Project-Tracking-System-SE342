"""
Kullanıcı işlemleri (OGVPTSS-41, FR-01, FR-07).

- Kayıt: öğrenci / öğretim üyesi seçimi, ardından kuruma göre e-posta denetimi
- Giriş / çıkış
- Profil görüntüleme ve ad güncelleme
- Şifre değiştirme
- Hesabı kapatma (silme yok; is_active = False)
"""

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.http import Http404
from django.shortcuts import redirect
from django.templatetags.static import static
from django.urls import reverse, reverse_lazy
from django.views.generic import FormView, RedirectView, TemplateView, UpdateView

from apps.accounts.forms import DeactivateForm, LoginForm, ProfileForm, RegistrationForm
from apps.accounts.institutions import ROLE_LABELS, active_institutions, get_institution
from apps.accounts.permissions import AdvisorRequiredMixin, StudentRequiredMixin
from apps.common.enums import UserRole

# URL'deki kayıt türü → rol
REGISTER_ROLES = {"ogrenci": UserRole.STUDENT, "ogretim-uyesi": UserRole.ADVISOR}


class RegisterChoiceView(RedirectView):
    """"Kayıt ol" bağlantısı doğrudan öğrenci kaydını açar; öğretim üyesi kaydına sekmeyle geçilir."""

    def get_redirect_url(self, *args, **kwargs):
        if self.request.user.is_authenticated:
            return reverse("accounts:home")
        return reverse("accounts:register", args=["ogrenci"])


class RegisterView(FormView):
    template_name = "accounts/register.html"
    form_class = RegistrationForm

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("accounts:home")
        self.role = REGISTER_ROLES.get(kwargs["kind"])
        if self.role is None:
            raise Http404("Kayıt türü bulunamadı.")
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "role": self.role}

    def get_initial(self):
        # Öğrenci / öğretim üyesi sekmeleri arasında geçerken seçili kurum korunur (?kurum=maltepe).
        code = self.request.GET.get("kurum")
        return {"institution": code} if get_institution(code or "") else {}

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["role"] = self.role
        ctx["role_label"] = ROLE_LABELS[self.role]
        # Kurum seçilince e-posta ipucu ve renkler sayfada anında değişsin diye.
        ctx["institutions_js"] = [
            {
                "code": inst.code,
                "domains": list(inst.domains_for_role(self.role)),
                "primary": inst.theme.primary,
                "primary_dark": inst.theme.primary_dark,
                "accent": inst.theme.accent,
                "on_primary": inst.theme.on_primary,
                "logo": static(inst.theme.logo) if inst.theme.logo else None,
                "show_name": inst.theme.show_name,
                "name": inst.name,
            }
            for inst in active_institutions()
        ]
        return ctx

    def form_valid(self, form):
        user = form.save()
        # E-posta doğrulaması ileride eklenecek; şimdilik kayıt sonrası doğrudan giriş yapılır.
        login(self.request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(self.request, "Kaydınız tamamlandı. Hoş geldiniz!")
        return redirect("accounts:home")


class UserLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


def logout_view(request):
    if request.method == "POST":
        logout(request)
        messages.info(request, "Oturumunuz kapatıldı.")
    return redirect("accounts:login")


class HomeView(LoginRequiredMixin, TemplateView):
    """Giriş sonrası kullanıcıyı rolüne uygun panele yönlendirir."""

    def get(self, request, *args, **kwargs):
        if request.user.is_student:
            return redirect("accounts:student_home")
        return redirect("accounts:advisor_home")


class StudentHomeView(StudentRequiredMixin, TemplateView):
    template_name = "accounts/student_home.html"


class AdvisorHomeView(AdvisorRequiredMixin, TemplateView):
    template_name = "accounts/advisor_home.html"


class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = "accounts/profile.html"


class ProfileUpdateView(LoginRequiredMixin, UpdateView):
    """Kullanıcı yalnızca kendi profilini günceller (nesne URL'den değil oturumdan alınır)."""

    form_class = ProfileForm
    template_name = "accounts/profile_form.html"
    success_url = reverse_lazy("accounts:profile")

    def get_object(self, queryset=None):
        return self.request.user

    def form_valid(self, form):
        messages.success(self.request, "Profiliniz güncellendi.")
        return super().form_valid(form)


class UserPasswordChangeView(PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        messages.success(self.request, "Şifreniz değiştirildi.")
        return super().form_valid(form)


class DeactivateView(LoginRequiredMixin, FormView):
    """Hesap silinmez; is_active = False yapılır ve kullanıcı bir daha giriş yapamaz."""

    form_class = DeactivateForm
    template_name = "accounts/deactivate.html"

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "user": self.request.user}

    def form_valid(self, form):
        user = self.request.user
        user.is_active = False
        user.save(update_fields=["is_active"])
        logout(self.request)
        messages.info(self.request, "Hesabınız kapatıldı.")
        return redirect("accounts:login")
