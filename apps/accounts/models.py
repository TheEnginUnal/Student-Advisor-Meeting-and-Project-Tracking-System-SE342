from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models.functions import Now

from apps.common.enums import UserRole
from apps.common.fields import PgEnumField


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, full_name, role, password=None, **extra_fields):
        if not email:
            raise ValueError("E-posta adresi zorunludur.")
        user = self.model(
            email=self.normalize_email(email).lower(),
            full_name=full_name,
            role=role,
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
        """Bir kuruma ait kullanıcılar (e-posta alan adına göre)."""
        domains = [d for role in UserRole for d in institution.domains_for_role(role)]
        query = models.Q()
        for domain in domains:
            query |= models.Q(email__iendswith="@" + domain)
        return self.filter(query) if domains else self.none()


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
    is_active = models.BooleanField("aktif", default=True, db_default=True)
    created_at = models.DateTimeField("oluşturulma", db_default=Now())

    # Tasarımda olmayan kolon; Django bu durumda giriş zamanını kaydetmez.
    last_login = None

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["full_name", "role"]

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

    @property
    def institution(self):
        """Kullanıcının kurumu; tabloda kolon yoktur, e-posta alan adından bulunur."""
        from apps.accounts.institutions import institution_for_email

        return institution_for_email(self.email)
