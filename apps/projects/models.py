from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Now

from apps.common.enums import ProjectStatus, UserRole
from apps.common.fields import PgEnumField

# İş kuralı: bir proje grubunda en fazla 2 öğrenci bulunabilir.
MAX_GROUP_MEMBERS = 2


class ProjectGroup(models.Model):
    """Öğrenci proje grubu ve sorumlu danışmanı - `project_groups` (FR-02, FR-08)."""

    name = models.CharField("grup adı", max_length=150)
    advisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="advised_groups",
        limit_choices_to={"role": UserRole.ADVISOR},
        verbose_name="danışman",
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


class GroupMember(models.Model):
    """Grup üyeliği - `group_members`. Bir öğrenci aynı gruba yalnızca bir kez eklenebilir."""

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
        constraints = [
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


class Project(models.Model):
    """Grubun projesi - `projects`. Her grup için bir proje tanımlanır (FR-08)."""

    group = models.OneToOneField(
        ProjectGroup, on_delete=models.PROTECT, related_name="project", verbose_name="grup"
    )
    title = models.CharField("başlık", max_length=200)
    description = models.TextField("açıklama", null=True, blank=True)
    status = PgEnumField(
        ProjectStatus,
        verbose_name="durum",
        default=ProjectStatus.PROPOSED,
        db_default=ProjectStatus.PROPOSED,
    )
    started_at = models.DateField("başlangıç", null=True, blank=True)
    completed_at = models.DateField("bitiş", null=True, blank=True)
    created_at = models.DateTimeField("oluşturulma", db_default=Now())

    class Meta:
        db_table = "projects"
        verbose_name = "proje"
        verbose_name_plural = "projeler"

    def __str__(self):
        return self.title
