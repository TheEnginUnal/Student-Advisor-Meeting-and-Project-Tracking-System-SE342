from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Now

from apps.common.enums import MeetingStatus, SlotStatus, UserRole
from apps.common.fields import PgEnumField


class ConsultantMeetingTime(models.Model):
    """Danışmanın açtığı uygun görüşme saati - `consultant_meeting_times` (FR-03)."""

    advisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="meeting_times",
        limit_choices_to={"role": UserRole.ADVISOR},
        verbose_name="danışman",
    )
    starts_at = models.DateTimeField("başlangıç")
    ends_at = models.DateTimeField("bitiş")
    status = PgEnumField(
        SlotStatus,
        verbose_name="durum",
        default=SlotStatus.AVAILABLE,
        db_default=SlotStatus.AVAILABLE,
    )
    created_at = models.DateTimeField("oluşturulma", db_default=Now())

    class Meta:
        db_table = "consultant_meeting_times"
        verbose_name = "görüşme saati"
        verbose_name_plural = "görüşme saatleri"
        ordering = ["starts_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(ends_at__gt=F("starts_at")), name="ck_meeting_time_range"
            ),
        ]

    def __str__(self):
        return f"{self.advisor} | {self.starts_at:%d.%m.%Y %H:%M}"


class ConsultantMeeting(models.Model):
    """Bir grubun uygun bir saate yaptığı görüşme talebi - `consultant_meetings` (FR-03)."""

    slot = models.ForeignKey(
        ConsultantMeetingTime,
        on_delete=models.PROTECT,
        related_name="meetings",
        verbose_name="görüşme saati",
    )
    group = models.ForeignKey(
        "projects.ProjectGroup",
        on_delete=models.PROTECT,
        related_name="meetings",
        verbose_name="grup",
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="requested_meetings",
        db_column="requested_by",
        verbose_name="talep eden",
    )
    status = PgEnumField(
        MeetingStatus,
        verbose_name="durum",
        default=MeetingStatus.PENDING,
        db_default=MeetingStatus.PENDING,
    )
    topic = models.CharField("konu", max_length=250, null=True, blank=True)
    decision_note = models.TextField("karar notu", null=True, blank=True)
    created_at = models.DateTimeField("oluşturulma", db_default=Now())
    decided_at = models.DateTimeField("karar zamanı", null=True, blank=True)

    class Meta:
        db_table = "consultant_meetings"
        verbose_name = "görüşme talebi"
        verbose_name_plural = "görüşme talepleri"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.group} | {self.slot} | {self.get_status_display()}"
