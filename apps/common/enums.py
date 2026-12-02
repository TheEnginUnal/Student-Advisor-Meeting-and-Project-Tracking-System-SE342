"""
Veritabanı tasarımındaki 6 enum tipi (OGVPTSS-18, OGVPTSS-21).

Sınıf adı Python tarafında, `DB_TYPE` ise PostgreSQL'deki enum tipinin adıdır.
Değerler tasarımla birebir aynı olmalıdır; değiştirirseniz yeni bir migration gerekir.
"""

from django.db import models


class UserRole(models.TextChoices):
    STUDENT = "student", "Öğrenci"
    ADVISOR = "advisor", "Danışman"


class ProjectStatus(models.TextChoices):
    PROPOSED = "proposed", "Önerildi"
    ACTIVE = "active", "Devam ediyor"
    COMPLETED = "completed", "Tamamlandı"
    ARCHIVED = "archived", "Arşivlendi"


class SlotStatus(models.TextChoices):
    AVAILABLE = "available", "Uygun"
    UNAVAILABLE = "unavailable", "Uygun değil"


class MeetingStatus(models.TextChoices):
    PENDING = "pending", "Onay bekliyor"
    APPROVED = "approved", "Onaylandı"
    REJECTED = "rejected", "Reddedildi"
    CANCELLED = "cancelled", "İptal edildi"
    COMPLETED = "completed", "Tamamlandı"


class TaskStatus(models.TextChoices):
    TODO = "todo", "Yapılacak"
    IN_PROGRESS = "in_progress", "Devam ediyor"
    SUBMITTED = "submitted", "Teslim edildi"
    REVISION_REQUESTED = "revision_requested", "Düzeltme istendi"
    APPROVED = "approved", "Onaylandı"
    CANCELLED = "cancelled", "İptal edildi"


class FeedbackDecision(models.TextChoices):
    APPROVED = "approved", "Onaylandı"
    REVISION_REQUESTED = "revision_requested", "Düzeltme istendi"


class InvitationStatus(models.TextChoices):
    PENDING = "pending", "Bekliyor"
    ACCEPTED = "accepted", "Kabul edildi"
    REJECTED = "rejected", "Reddedildi"
    CANCELLED = "cancelled", "İptal edildi"


class ProjectRequestStatus(models.TextChoices):
    PENDING = "pending", "Bekliyor"
    APPROVED = "approved", "Onaylandı"
    REJECTED = "rejected", "Reddedildi"
    CANCELLED = "cancelled", "İptal edildi"


# PostgreSQL enum tipi adları
UserRole.DB_TYPE = "user_role"
ProjectStatus.DB_TYPE = "project_status"
SlotStatus.DB_TYPE = "slot_status"
MeetingStatus.DB_TYPE = "meeting_status"
TaskStatus.DB_TYPE = "task_status"
FeedbackDecision.DB_TYPE = "feedback_decision"
InvitationStatus.DB_TYPE = "invitation_status"
ProjectRequestStatus.DB_TYPE = "project_request_status"
