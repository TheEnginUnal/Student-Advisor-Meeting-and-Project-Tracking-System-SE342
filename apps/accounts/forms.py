from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm

from apps.accounts.institutions import (
    RegistrationEmailError,
    check_registration_email,
    get_institution,
    institution_choices,
)
from apps.accounts.models import User
from apps.common.enums import UserRole


class RegistrationForm(forms.ModelForm):
    """
    Öğrenci ya da öğretim üyesi kaydı (FR-01).

    Rol URL'den gelir (öğrenci kaydı / öğretim üyesi kaydı); kullanıcı formda seçemez.
    E-posta, seçilen kurumun o rol için tanımlı alan adıyla bitmelidir.
    """

    institution = forms.ChoiceField(label="Öğrenim kurumu", choices=())
    password1 = forms.CharField(
        label="Şifre",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text=password_validation.password_validators_help_text_html(),
    )
    password2 = forms.CharField(
        label="Şifre (tekrar)",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    class Meta:
        model = User
        fields = ["full_name", "email"]
        widgets = {
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
        }

    def __init__(self, *args, role: UserRole, **kwargs):
        super().__init__(*args, **kwargs)
        self.role = role
        self.fields["institution"].choices = [("", "Kurum seçin")] + institution_choices()
        self.order_fields(["institution", "full_name", "email", "password1", "password2"])

    def clean_institution(self):
        institution = get_institution(self.cleaned_data["institution"])
        if institution is None:
            raise forms.ValidationError("Geçerli bir kurum seçin.")
        return institution

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Bu e-posta adresiyle kayıtlı bir hesap zaten var.")
        return email

    def clean(self):
        cleaned = super().clean()
        institution = cleaned.get("institution")
        email = cleaned.get("email")
        if institution and email:
            try:
                check_registration_email(institution, self.role, email)
            except RegistrationEmailError as exc:
                self.add_error("email", forms.ValidationError(exc.message, code=exc.code))

        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Şifreler eşleşmiyor.")
        elif p1:
            candidate = User(email=email or "", full_name=cleaned.get("full_name") or "", role=self.role)
            try:
                password_validation.validate_password(p1, candidate)
            except forms.ValidationError as exc:
                self.add_error("password1", exc)
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.role
        user.institution = self.cleaned_data["institution"]
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class LoginForm(AuthenticationForm):
    username = forms.EmailField(
        label="E-posta",
        widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}),
    )
    password = forms.CharField(
        label="Şifre",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    error_messages = {
        "invalid_login": "E-posta veya şifre hatalı.",
        "inactive": "Bu hesap kapatılmış.",
    }

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


class ProfileForm(forms.ModelForm):
    """Kullanıcı yalnızca adını değiştirebilir; e-posta kurum ve rolü belirlediği için sabittir."""

    class Meta:
        model = User
        fields = ["full_name"]


class DeactivateForm(forms.Form):
    password = forms.CharField(
        label="Onay için şifreniz",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_password(self):
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise forms.ValidationError("Şifre hatalı.")
        return password
