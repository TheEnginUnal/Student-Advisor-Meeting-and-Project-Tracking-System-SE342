"""
Rol bazlı erişim kontrolü (FR-07).

Kullanım:
    class GrupOlusturView(StudentRequiredMixin, CreateView): ...
    class GorevAtaView(AdvisorRequiredMixin, CreateView): ...

Giriş yapmamış kullanıcı giriş sayfasına yönlendirilir; yanlış roldeki kullanıcı 403 alır.
"""

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin

from apps.common.enums import UserRole


class RoleRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    required_role: UserRole | None = None
    raise_exception = False  # giriş yapılmamışsa login'e yönlendir

    def test_func(self):
        return self.request.user.role == self.required_role

    def handle_no_permission(self):
        # Giriş yapmış ama rolü uymayan kullanıcıya 403 göster.
        if self.request.user.is_authenticated:
            self.raise_exception = True
        return super().handle_no_permission()


class StudentRequiredMixin(RoleRequiredMixin):
    required_role = UserRole.STUDENT


class AdvisorRequiredMixin(RoleRequiredMixin):
    required_role = UserRole.ADVISOR
