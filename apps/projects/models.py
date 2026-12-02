"""
Proje grupları, projeler, grup davetleri ve proje istekleri (FR-02, FR-08).

Akış:
1. Öğrenci grup kurar (project_groups + group_members) ve arkadaşını davet eder
   (group_invitations). Öğrenci birden fazla grupta olabilir; grupta en fazla 2 öğrenci,
   her grubun tek projesi olur.
2. Öğretim üyesi proje açar (projects); projenin kontenjanı (max_groups) kadar gruba atanabilir.
3. Grup projeye istek gönderir (project_requests); öğretim üyesi istekleri onaylar.
   Onaylanınca grubun projesi ve danışmanı atanır.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Now

from apps.common.enums import InvitationStatus, ProjectRequestStatus, ProjectStatus, UserRole
from apps.common.fields import PgEnumField

# İş kuralı: bir proje grubunda en fazla 2 öğrenci bulunabilir.
MAX_GROUP_MEMBERS = 2

# Bu durumlardaki projelere istek gönderilebilir.
OPEN_PROJECT_STATUSES = (ProjectStatus.PROPOSED, ProjectStatus.ACTIVE)


class Project(models.Model):
    """Öğretim üyesinin açtığı proje - `projects`. Birden fazla gruba atanabilir (max_groups)."""

    advisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="projects",
        limit_choices_to={"role": UserRole.ADVISOR},
        verbose_name="öğretim üyesi",
    )
    title = models.CharField("başlık", max_length=200)
    description = models.TextField("açıklama", null=True, blank=True)
    submission_guidelines = models.TextField(
        "teslim yönergesi",
        null=True,
        blank=True,
        help_text="Öğrencilerin teslim ederken uyması gereken kurallar: içerik, dosya biçimi, adlandırma vb.",
    )
    status = PgEnumField(
        ProjectStatus,
        verbose_name="durum",
        default=ProjectStatus.PROPOSED,
        db_default=ProjectStatus.PROPOSED,
    )
    max_groups = models.PositiveSmallIntegerField("kontenjan (grup)", default=1, db_default=1)
    started_at = models.DateField("başlangıç", null=True, blank=True)
    completed_at = models.DateField("bitiş", null=True, blank=True)
    created_at = models.DateTimeField("oluşturulma", db_default=Now())

    class Meta:
        db_table = "projects"
        verbose_name = "proje"
        verbose_name_plural = "projeler"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(max_groups__gte=1), name="ck_project_max_groups"),
        ]

    def __str__(self):
        return self.title

    @property
    def assigned_count(self) -> int:
        return self.groups.count()

    @property
    def remaining_slots(self) -> int:
        return max(self.max_groups - self.assigned_count, 0)

    @property
    def is_open_for_requests(self) -> bool:
        return self.status in OPEN_PROJECT_STATUSES and self.remaining_slots > 0


class ProjectGroup(models.Model):
    """
    Öğrenci proje grubu - `project_groups`.

    Danışman (advisor) ve proje (project), öğretim üyesi grubun proje isteğini onayladığında
    atanır; o zamana kadar boştur.
    """

    name = models.CharField("grup adı", max_length=150)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_groups",
        verbose_name="kuran öğrenci",
    )
    advisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="advised_groups",
        limit_choices_to={"role": UserRole.ADVISOR},
        null=True,
        blank=True,
        verbose_name="danışman",
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        related_name="groups",
        null=True,
        blank=True,
        verbose_name="proje",
    )
    created_at = models.DateTimeField("oluşturulma", db_default=Now())

    class Meta:
        db_table = "project_groups"
        verbose_name = "proje grubu"
        verbose_name_plural = "proje grupları"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def clean(self):
        if self.advisor_id and self.advisor.role != UserRole.ADVISOR:
            raise ValidationError({"advisor": "Grubun sorumlusu danışman rolünde olmalıdır."})

    @property
    def final_feedback(self):
        """Grubun son değerlendirmesi (varsa); verildiyse teslim süreci kapanmıştır."""
        from apps.tasks.models import Feedback

        return Feedback.objects.filter(submission__group=self, is_final=True).select_related("advisor").first()

    @property
    def submissions_closed(self) -> bool:
        return self.final_feedback is not None

    @property
    def member_count(self) -> int:
        return self.members.count()

    @property
    def is_full(self) -> bool:
        return self.member_count >= MAX_GROUP_MEMBERS


class GroupMember(models.Model):
    """
    Grup üyeliği - `group_members`.

    Bir öğrenci birden fazla grupta olabilir (her grubun tek projesi vardır); aynı gruba
    yalnızca bir kez eklenebilir.
    """

    group = models.ForeignKey(
        ProjectGroup, on_delete=models.CASCADE, related_name="members", verbose_name="grup"
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="group_memberships",
        limit_choices_to={"role": UserRole.STUDENT},
        verbose_name="öğrenci",
    )
    joined_at = models.DateTimeField("katılma", db_default=Now())

    class Meta:
        db_table = "group_members"
        verbose_name = "grup üyesi"
        verbose_name_plural = "grup üyeleri"
        ordering = ["joined_at"]
        constraints = [
            # Bir öğrenci aynı gruba yalnızca bir kez eklenebilir.
            models.UniqueConstraint(fields=["group", "student"], name="uq_group_member"),
        ]

    def __str__(self):
        return f"{self.student} → {self.group}"

    def clean(self):
        if self.student_id and self.student.role != UserRole.STUDENT:
            raise ValidationError({"student": "Gruba yalnızca öğrenci eklenebilir."})
        if self.group_id:
            others = GroupMember.objects.filter(group_id=self.group_id).exclude(pk=self.pk)
            if others.count() >= MAX_GROUP_MEMBERS:
                raise ValidationError(f"Bir grupta en fazla {MAX_GROUP_MEMBERS} öğrenci bulunabilir.")


class GroupInvitation(models.Model):
    """Gruba katılma daveti - `group_invitations`."""

    group = models.ForeignKey(
        ProjectGroup, on_delete=models.CASCADE, related_name="invitations", verbose_name="grup"
    )
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sent_invitations",
        verbose_name="davet eden",
    )
    invitee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="received_invitations",
        verbose_name="davet edilen",
    )
    status = PgEnumField(
        InvitationStatus,
        verbose_name="durum",
        default=InvitationStatus.PENDING,
        db_default=InvitationStatus.PENDING,
    )
    created_at = models.DateTimeField("gönderilme", db_default=Now())
    responded_at = models.DateTimeField("yanıtlanma", null=True, blank=True)

    class Meta:
        db_table = "group_invitations"
        verbose_name = "grup daveti"
        verbose_name_plural = "grup davetleri"
        ordering = ["-created_at"]
        constraints = [
            # Aynı kişiye aynı gruptan aynı anda yalnızca bir bekleyen davet olabilir.
            models.UniqueConstraint(
                fields=["group", "invitee"],
                condition=Q(status=InvitationStatus.PENDING),
                name="uq_pending_group_invitation",
            ),
        ]

    def __str__(self):
        return f"{self.group} → {self.invitee} ({self.get_status_display()})"

    @property
    def is_pending(self) -> bool:
        return self.status == InvitationStatus.PENDING


class ProjectRequest(models.Model):
    """Grubun bir projeye isteği - `project_requests`."""

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="requests", verbose_name="proje"
    )
    group = models.ForeignKey(
        ProjectGroup, on_delete=models.CASCADE, related_name="project_requests", verbose_name="grup"
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="project_requests",
        verbose_name="isteyen öğrenci",
    )
    message = models.TextField("mesaj", null=True, blank=True)
    status = PgEnumField(
        ProjectRequestStatus,
        verbose_name="durum",
        default=ProjectRequestStatus.PENDING,
        db_default=ProjectRequestStatus.PENDING,
    )
    decision_note = models.TextField("karar notu", null=True, blank=True)
    created_at = models.DateTimeField("gönderilme", db_default=Now())
    decided_at = models.DateTimeField("karar zamanı", null=True, blank=True)

    class Meta:
        db_table = "project_requests"
        verbose_name = "proje isteği"
        verbose_name_plural = "proje istekleri"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "group"],
                condition=Q(status=ProjectRequestStatus.PENDING),
                name="uq_pending_project_request",
            ),
        ]

    def __str__(self):
        return f"{self.group} → {self.project} ({self.get_status_display()})"

    @property
    def is_pending(self) -> bool:
        return self.status == ProjectRequestStatus.PENDING
