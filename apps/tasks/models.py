from django.conf import settings
from django.db import models
from django.db.models.functions import Now

from apps.common.enums import FeedbackDecision, TaskStatus, UserRole
from apps.common.fields import PgEnumField


class Task(models.Model):
    """Danışmanın gruba atadığı görev - `tasks` (FR-04)."""

    group = models.ForeignKey(
        "projects.ProjectGroup",
        on_delete=models.PROTECT,
        related_name="tasks",
        verbose_name="grup",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assigned_tasks",
        db_column="assigned_by",
        limit_choices_to={"role": UserRole.ADVISOR},
        verbose_name="atayan danışman",
    )
    title = models.CharField("başlık", max_length=200)
    description = models.TextField("açıklama", null=True, blank=True)
    due_at = models.DateTimeField("son teslim tarihi")
    status = PgEnumField(
        TaskStatus,
        verbose_name="durum",
        default=TaskStatus.TODO,
        db_default=TaskStatus.TODO,
    )
    created_at = models.DateTimeField("oluşturulma", db_default=Now())
    updated_at = models.DateTimeField("güncellenme", auto_now=True, db_default=Now())

    class Meta:
        db_table = "tasks"
        verbose_name = "görev"
        verbose_name_plural = "görevler"
        ordering = ["due_at"]

    def __str__(self):
        return self.title


def submission_upload_to(instance, filename):
    return f"submissions/group_{instance.group_id}/v{instance.version_no}/{filename}"


class Submission(models.Model):
    """
    Grubun projesine yaptığı teslim - `submissions` (FR-05).

    Her yeni teslim grubun yeni bir sürümüdür (v1, v2, ...); eski sürümler silinmez.
    Teslim isteğe bağlı olarak bir göreve de bağlanabilir (görev sayfaları eklendiğinde).
    """

    group = models.ForeignKey(
        "projects.ProjectGroup", on_delete=models.PROTECT, related_name="submissions", verbose_name="grup"
    )
    task = models.ForeignKey(
        Task, on_delete=models.PROTECT, related_name="submissions", null=True, blank=True, verbose_name="görev"
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submissions",
        db_column="uploaded_by",
        verbose_name="yükleyen",
    )
    version_no = models.PositiveIntegerField("sürüm no")
    file_name = models.CharField("dosya adı", max_length=255)
    file = models.FileField(
        "dosya", upload_to=submission_upload_to, max_length=1024, db_column="file_path"
    )
    note = models.TextField("öğrenci notu", null=True, blank=True)
    submitted_at = models.DateTimeField("teslim zamanı", db_default=Now())

    class Meta:
        db_table = "submissions"
        verbose_name = "teslim"
        verbose_name_plural = "teslimler"
        ordering = ["group", "-version_no"]
        constraints = [
            models.UniqueConstraint(fields=["group", "version_no"], name="uq_submission_version"),
        ]

    def __str__(self):
        return f"{self.group} - v{self.version_no}"


class Feedback(models.Model):
    """Danışmanın bir teslim için verdiği karar ve yorum - `feedback` (FR-06)."""

    submission = models.ForeignKey(
        Submission, on_delete=models.PROTECT, related_name="feedback", verbose_name="teslim"
    )
    advisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="given_feedback",
        limit_choices_to={"role": UserRole.ADVISOR},
        verbose_name="danışman",
    )
    decision = PgEnumField(FeedbackDecision, verbose_name="karar")
    comment = models.TextField("yorum", null=True, blank=True)
    # Son değerlendirme: verildiğinde grubun teslim süreci kapanır, yeni sürüm yüklenemez.
    is_final = models.BooleanField("son değerlendirme", default=False, db_default=False)
    reviewed_at = models.DateTimeField("değerlendirme zamanı", db_default=Now())

    class Meta:
        db_table = "feedback"
        verbose_name = "değerlendirme"
        verbose_name_plural = "değerlendirmeler"
        ordering = ["-reviewed_at"]

    def __str__(self):
        return f"{self.submission} - {self.get_decision_display()}"
