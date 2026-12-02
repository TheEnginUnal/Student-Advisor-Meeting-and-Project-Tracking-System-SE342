"""
Proje teslimleri ve değerlendirmeleri (FR-05, FR-06).

Akış:
1. Öğrenci, grubunun projesine dosya yükler; her yükleme yeni bir sürümdür (v1, v2, ...).
2. Projenin öğretim üyesi (grubun danışmanı) teslimi değerlendirir: onay ya da düzeltme
   isteği, yorum. Değerlendirme sayısına sınır yoktur.
3. Öğrenci değerlendirmeyi görür, düzeltip yeni sürüm yükler.
4. Öğretim üyesi istediği anda "son değerlendirme" verebilir; bundan sonra grup yeni sürüm
   yükleyemez ve yeni değerlendirme yapılamaz. Tüm sürümler ve değerlendirmeler korunur.
"""

from __future__ import annotations

import os

from django.db import transaction
from django.db.models import Max

from apps.accounts.models import User
from apps.common.enums import FeedbackDecision
from apps.projects.models import ProjectGroup
from apps.tasks.models import Feedback, Submission

# Yüklenebilecek dosya türleri ve boyut sınırı
ALLOWED_EXTENSIONS = (
    ".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx",
    ".zip", ".rar", ".7z", ".txt", ".md", ".png", ".jpg", ".jpeg",
)
MAX_UPLOAD_MB = 20
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024


class SubmissionRuleError(Exception):
    """Bir teslim / değerlendirme kuralı ihlal edildi; mesaj kullanıcıya gösterilebilir."""


def validate_upload(uploaded_file) -> None:
    if uploaded_file is None:
        raise SubmissionRuleError("Yüklenecek bir dosya seçin.")
    ext = os.path.splitext(uploaded_file.name)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise SubmissionRuleError(
            f"“{ext or 'uzantısız'}” dosya türü kabul edilmiyor. İzin verilenler: "
            + ", ".join(e.lstrip(".") for e in ALLOWED_EXTENSIONS)
        )
    if uploaded_file.size > MAX_UPLOAD_BYTES:
        raise SubmissionRuleError(f"Dosya en fazla {MAX_UPLOAD_MB} MB olabilir.")
    if uploaded_file.size == 0:
        raise SubmissionRuleError("Dosya boş.")


def can_view_group_files(user: User, group: ProjectGroup) -> bool:
    """Teslim dosyalarını yalnızca grubun üyeleri ve grubun danışmanı görebilir."""
    if user.is_advisor:
        return group.advisor_id == user.pk
    return group.members.filter(student=user).exists()


@transaction.atomic
def submit(group: ProjectGroup, student: User, uploaded_file, note: str = "") -> Submission:
    group = ProjectGroup.objects.select_for_update().get(pk=group.pk)
    if not group.members.filter(student=student).exists():
        raise SubmissionRuleError("Bu grubun üyesi değilsiniz.")
    if not group.project_id:
        raise SubmissionRuleError("Grubunuza henüz proje atanmadı; teslim yapamazsınız.")
    if group.submissions_closed:
        raise SubmissionRuleError("Öğretim üyesi son değerlendirmeyi verdi; yeni sürüm yüklenemez.")
    validate_upload(uploaded_file)

    last = group.submissions.aggregate(m=Max("version_no"))["m"] or 0
    submission = Submission(
        group=group,
        uploaded_by=student,
        version_no=last + 1,
        file_name=os.path.basename(uploaded_file.name)[:255],
        note=(note or "").strip() or None,
    )
    submission.file.save(uploaded_file.name, uploaded_file, save=False)
    submission.save()
    return submission


@transaction.atomic
def review(
    advisor: User,
    submission: Submission,
    decision: str,
    comment: str = "",
    is_final: bool = False,
) -> Feedback:
    group = ProjectGroup.objects.select_for_update().get(pk=submission.group_id)
    if group.advisor_id != advisor.pk:
        raise SubmissionRuleError("Yalnızca grubun danışmanı değerlendirme yapabilir.")
    if group.submissions_closed:
        raise SubmissionRuleError("Bu grubun son değerlendirmesi verildi; yeni değerlendirme yapılamaz.")
    if decision not in FeedbackDecision.values:
        raise SubmissionRuleError("Geçerli bir karar seçin.")
    comment = (comment or "").strip()
    if decision == FeedbackDecision.REVISION_REQUESTED and not comment:
        raise SubmissionRuleError("Düzeltme isterken öğrencinin neyi düzelteceğini yazın.")
    return Feedback.objects.create(
        submission=submission,
        advisor=advisor,
        decision=decision,
        comment=comment or None,
        is_final=bool(is_final),
    )


def latest_submission(group: ProjectGroup) -> Submission | None:
    return group.submissions.order_by("-version_no").first()


def awaiting_review(advisor: User):
    """
    Danışmanın gruplarında değerlendirme bekleyen teslimler: her grubun en son sürümü,
    henüz değerlendirilmemişse ve grubun teslim süreci kapanmamışsa.
    """
    result = []
    groups = ProjectGroup.objects.filter(advisor=advisor).select_related("project").prefetch_related("members__student")
    for group in groups:
        last = latest_submission(group)
        if last and not last.feedback.exists() and not group.submissions_closed:
            result.append(last)
    return sorted(result, key=lambda s: s.submitted_at)
