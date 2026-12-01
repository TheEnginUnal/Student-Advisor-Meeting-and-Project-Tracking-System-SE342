"""
Öğrenim kurumları ve e-posta → rol eşleştirmesi.

Kurumlar veritabanında değil, burada (kodda) tanımlanır. Böylece ER tasarımına yeni tablo
eklenmez; kullanıcının kurumu e-posta adresinin alan adından (@ sonrası) bulunur.

Yapı:
- EmailRolePolicy  : "arayüz" (interface). Bir e-postanın hangi role ait olduğunu söyler.
- DomainEmailPolicy: arayüzün alan adına göre çalışan gerçeklemesi.
- Institution      : kurum adı, e-posta politikası ve arayüz renkleri.
- check_registration_email(): kayıt sırasında e-posta / kurum / rol uyumunu denetleyen algoritma.

Yeni bir üniversite eklemek için INSTITUTIONS listesine bir Institution eklemek yeterlidir.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from django.core.exceptions import ImproperlyConfigured

from apps.common.enums import UserRole


# --- E-posta ayrıştırma ----------------------------------------------------------------


class InvalidEmailError(ValueError):
    """E-posta adresi `kullanici@alan.adi` biçiminde değil."""


def extract_domain(email: str) -> str:
    """
    E-postanın @ işaretinden sonraki kısmını küçük harfle döndürür.

    Örnek: " Ali.Veli@ST.EDU.TR " → "st.edu.tr"
    """
    email = (email or "").strip().lower()
    local, sep, domain = email.rpartition("@")
    if not sep or not local or not domain or "@" in local:
        raise InvalidEmailError("Geçerli bir e-posta adresi girin.")
    return domain


# --- Arayüz (interface) ve gerçeklemesi -----------------------------------------------


class EmailRolePolicy(ABC):
    """
    Bir e-posta adresinin kurumda hangi role ait olduğunu belirleyen arayüz.

    Python'da "interface" karşılığı soyut sınıftır (ABC): @abstractmethod ile işaretlenen
    metotları yazmayan bir alt sınıftan nesne oluşturulamaz. İleride örneğin öğrenci
    numarasına bakan farklı bir politika yazılırsa yalnızca bu arayüzü gerçeklemesi yeterlidir.
    """

    @abstractmethod
    def role_for_email(self, email: str) -> UserRole | None:
        """E-postanın rolünü döndürür; kuruma ait değilse None."""

    @abstractmethod
    def domains_for_role(self, role: UserRole) -> tuple[str, ...]:
        """Bir rol için kabul edilen alan adları (kullanıcıya ipucu göstermek için)."""

    def belongs_to(self, email: str) -> bool:
        return self.role_for_email(email) is not None


@dataclass(frozen=True)
class DomainEmailPolicy(EmailRolePolicy):
    """
    @ işaretinden sonraki alan adını birebir (tam eşleşme) karşılaştırır.

    Tam eşleşme bilinçli bir tercihtir: "edu.tr" tanımı "cs.edu.tr" adreslerini kapsamaz.
    """

    student_domains: tuple[str, ...]
    advisor_domains: tuple[str, ...]

    def __post_init__(self):
        object.__setattr__(self, "student_domains", tuple(d.lower().lstrip("@") for d in self.student_domains))
        object.__setattr__(self, "advisor_domains", tuple(d.lower().lstrip("@") for d in self.advisor_domains))
        overlap = set(self.student_domains) & set(self.advisor_domains)
        if overlap:
            raise ImproperlyConfigured(
                f"Aynı alan adı hem öğrenci hem öğretim üyesi için tanımlanamaz: {sorted(overlap)}"
            )

    def role_for_email(self, email: str) -> UserRole | None:
        domain = extract_domain(email)
        if domain in self.student_domains:
            return UserRole.STUDENT
        if domain in self.advisor_domains:
            return UserRole.ADVISOR
        return None

    def domains_for_role(self, role: UserRole) -> tuple[str, ...]:
        return self.student_domains if role == UserRole.STUDENT else self.advisor_domains


# --- Kurum ve tema ---------------------------------------------------------------------


@dataclass(frozen=True)
class Theme:
    """Kuruma özel arayüz renkleri (header ve menü)."""

    primary: str = "#2f3e56"
    primary_dark: str = "#1f2a3b"
    accent: str = "#e2a33b"
    on_primary: str = "#ffffff"


DEFAULT_THEME = Theme()


@dataclass(frozen=True)
class Institution:
    code: str
    name: str
    email_policy: EmailRolePolicy
    theme: Theme = field(default=DEFAULT_THEME)

    def domains_for_role(self, role: UserRole) -> tuple[str, ...]:
        return self.email_policy.domains_for_role(role)


# Kurum tanımları. Alan adlarını kurumun gerçek e-posta yapısına göre güncelleyin.
INSTITUTIONS: tuple[Institution, ...] = (
    Institution(
        code="maltepe",
        name="Maltepe Üniversitesi",
        email_policy=DomainEmailPolicy(
            student_domains=("st.edu.tr",),
            advisor_domains=("edu.tr",),
        ),
        theme=Theme(primary="#1d3a6e", primary_dark="#122649", accent="#c8102e"),
    ),
)


def _build_registry(institutions) -> dict[str, Institution]:
    registry: dict[str, Institution] = {}
    seen_domains: dict[str, str] = {}
    for inst in institutions:
        if inst.code in registry:
            raise ImproperlyConfigured(f"Kurum kodu iki kez tanımlanmış: {inst.code}")
        registry[inst.code] = inst
        for role in UserRole:
            for domain in inst.domains_for_role(role):
                if domain in seen_domains:
                    raise ImproperlyConfigured(
                        f"'{domain}' alan adı hem {seen_domains[domain]} hem {inst.code} için tanımlı."
                    )
                seen_domains[domain] = inst.code
    return registry


REGISTRY = _build_registry(INSTITUTIONS)


def get_institution(code: str) -> Institution | None:
    return REGISTRY.get(code)


def institution_choices() -> list[tuple[str, str]]:
    return [(inst.code, inst.name) for inst in INSTITUTIONS]


def institution_for_email(email: str) -> Institution | None:
    """E-postanın alan adından kurumu bulur; hiçbir kuruma ait değilse None."""
    try:
        for inst in INSTITUTIONS:
            if inst.email_policy.belongs_to(email):
                return inst
    except InvalidEmailError:
        return None
    return None


# --- Kayıt algoritması -----------------------------------------------------------------


ROLE_LABELS = {UserRole.STUDENT: "öğrenci", UserRole.ADVISOR: "öğretim üyesi"}


class RegistrationEmailError(ValueError):
    """Kayıt e-postası seçilen kurum veya rolle uyuşmuyor."""

    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.message = message
        self.code = code


def _format_domains(domains) -> str:
    return ", ".join(f"@{d}" for d in domains)


def check_registration_email(institution: Institution, requested_role: UserRole, email: str) -> None:
    """
    Kayıt olmak isteyen kişinin e-postasını denetler; uygunsa hiçbir şey döndürmez,
    uygun değilse RegistrationEmailError fırlatır.

    Adımlar:
    1. E-posta biçimi geçerli mi? (@ öncesi ve sonrası dolu olmalı)
    2. Alan adı seçilen kuruma ait mi?
       - Değilse ve başka bir kuruma aitse: "bu e-posta X'e ait" hatası
       - Hiçbir kuruma ait değilse: kurumun kabul ettiği alan adlarını gösteren hata
    3. Alan adının rolü, seçilen kayıt türüyle aynı mı?
       - Öğrenci e-postasıyla öğretim üyesi kaydı (veya tersi) reddedilir.
    """
    try:
        actual_role = institution.email_policy.role_for_email(email)
    except InvalidEmailError as exc:
        raise RegistrationEmailError(str(exc), code="invalid") from exc

    if actual_role is None:
        other = institution_for_email(email)
        if other is not None:
            raise RegistrationEmailError(
                f"Bu e-posta adresi {other.name} kurumuna ait. Kurum olarak {other.name} seçin.",
                code="other_institution",
            )
        raise RegistrationEmailError(
            f"Bu e-posta adresi {institution.name} için tanımlı değil. "
            f"{ROLE_LABELS[requested_role].capitalize()} e-postası "
            f"{_format_domains(institution.domains_for_role(requested_role))} ile bitmelidir.",
            code="unknown_domain",
        )

    if actual_role != requested_role:
        raise RegistrationEmailError(
            f"{ROLE_LABELS[actual_role].capitalize()} e-postası "
            f"({_format_domains(institution.domains_for_role(actual_role))}) ile "
            f"{ROLE_LABELS[requested_role]} olarak kayıt olamazsınız.",
            code="role_mismatch",
        )
