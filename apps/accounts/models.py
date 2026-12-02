from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models.functions import Now

from apps.common.enums import UserRole
from apps.common.fields import PgEnumField


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, full_name, role, password=None, institution=None, **extra_fields):
        if not email:
            raise ValueError("E-posta adresi zorunludur.")
        email = self.normalize_email(email).lower()
        if institution is None:
            from apps.accounts.institutions import institution_for_email

            institution = institution_for_email(email)
            if institution is None:
                raise ValueError(f"{email} hiçbir kurumun e-posta alan adına ait değil.")
        user = self.model(
            email=email,
            full_name=full_name,
            role=role,
            institution=institution,
            **extra_fields,
        )
        user.set_password(password)  # NFR-01: yalnızca hash saklanır
        user.save(using=self._db)
        return user

    def create_student(self, email, full_name, password=None, **extra_fields):
        return self.create_user(email, full_name, UserRole.STUDENT, password, **extra_fields)

    def create_advisor(self, email, full_name, password=None, **extra_fields):
        return self.create_user(email, full_name, UserRole.ADVISOR, password, **extra_fields)

    def students(self):
        return self.filter(role=UserRole.STUDENT)

    def advisors(self):
        return self.filter(role=UserRole.ADVISOR)

    def of_institution(self, institution):
        return self.filter(institution=institution)


class Institution(models.Model):
    """
    Öğrenim kurumu (üniversite) - `institutions`.

    Kurumun arayüz teması (logo ve renkler) burada tutulur; logo dosyası static klasöründedir,
    tabloda yalnızca yolu saklanır. E-posta alan adları ayrı tablodadır.
    """

    code = models.SlugField("kod", max_length=50, unique=True)
    name = models.CharField("ad", max_length=150)
    primary_color = models.CharField("ana renk", max_length=7, default="#2f3e56")
    primary_dark_color = models.CharField("koyu renk", max_length=7, default="#1f2a3b")
    accent_color = models.CharField("vurgu rengi", max_length=7, default="#e2a33b")
    logo_path = models.CharField("logo yolu", max_length=255, null=True, blank=True)
    show_name = models.BooleanField("logonun yanında adı göster", default=False, db_default=False)
    is_active = models.BooleanField("aktif", default=True, db_default=True)
    created_at = models.DateTimeField("oluşturulma", db_default=Now())

    class Meta:
        db_table = "institutions"
        verbose_name = "kurum"
        verbose_name_plural = "kurumlar"
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def email_policy(self):
        """Kurumun e-posta → rol politikası (EmailRolePolicy arayüzünün gerçeklemesi)."""
        from apps.accounts.institutions import DomainEmailPolicy

        domains = list(self.email_domains.all())
        return DomainEmailPolicy(
            student_domains=tuple(d.domain for d in domains if d.role == UserRole.STUDENT),
            advisor_domains=tuple(d.domain for d in domains if d.role == UserRole.ADVISOR),
        )

    def domains_for_role(self, role: UserRole) -> tuple[str, ...]:
        return self.email_policy.domains_for_role(role)

    @property
    def theme(self):
        from apps.accounts.institutions import Theme

        return Theme(
            primary=self.primary_color,
            primary_dark=self.primary_dark_color,
            accent=self.accent_color,
            logo=self.logo_path or None,
            show_name=self.show_name,
        )


class InstitutionEmailDomain(models.Model):
    """
    Kurumun e-posta alan adları - `institution_email_domains`.

    Her alan adı tek bir kuruma ve tek bir role aittir (domain benzersiz): aynı alan adı iki
    kuruma ya da hem öğrenciye hem öğretim üyesine tanımlanamaz.
    """

    institution = models.ForeignKey(
        Institution, on_delete=models.CASCADE, related_name="email_domains", verbose_name="kurum"
    )
    domain = models.CharField("alan adı", max_length=255, unique=True)
    role = PgEnumField(UserRole, verbose_name="rol")

    class Meta:
        db_table = "institution_email_domains"
        verbose_name = "kurum e-posta alan adı"
        verbose_name_plural = "kurum e-posta alan adları"
        ordering = ["institution", "role", "domain"]

    def __str__(self):
        return f"@{self.domain} ({self.get_role_display()})"

    def save(self, *args, **kwargs):
        self.domain = self.domain.strip().lower().lstrip("@")
        super().save(*args, **kwargs)


class User(AbstractBaseUser):
    """
    Öğrenci ve danışman hesapları - `users` tablosu (FR-01, FR-07, NFR-01).

    Django'nun hazır kullanıcı modeli yerine tasarımdaki kolonlarla birebir aynı bir
    model kullanılır:
    - Django'nun `password` alanı `password_hash` kolonuna yazılır.
    - Django'nun eklediği `last_login` kolonu kaldırılmıştır (tasarımda yok).
    """

    full_name = models.CharField("ad soyad", max_length=150)
    email = models.EmailField("e-posta", max_length=255, unique=True)
    password = models.CharField("şifre", max_length=255, db_column="password_hash")
    role = PgEnumField(UserRole, verbose_name="rol")
    institution = models.ForeignKey(
        Institution, on_delete=models.PROTECT, related_name="users", verbose_name="kurum"
    )
    is_active = models.BooleanField("aktif", default=True, db_default=True)
    created_at = models.DateTimeField("oluşturulma", db_default=Now())

    # Tasarımda olmayan kolon; Django bu durumda giriş zamanını kaydetmez.
    last_login = None

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["full_name", "role", "institution"]

    class Meta:
        db_table = "users"
        verbose_name = "kullanıcı"
        verbose_name_plural = "kullanıcılar"
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} ({self.get_role_display()})"

    @property
    def is_student(self) -> bool:
        return self.role == UserRole.STUDENT

    @property
    def is_advisor(self) -> bool:
        return self.role == UserRole.ADVISOR
