"""
Model testleri (OGVPTSS-35 ... OGVPTSS-40).

Testler veritabanı tasarımındaki kısıtların (OGVPTSS-18, OGVPTSS-21) gerçekten
veritabanı seviyesinde uygulandığını doğrular.
"""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import DataError, IntegrityError, connection, transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.common.enums import FeedbackDecision, MeetingStatus, ProjectStatus, SlotStatus, TaskStatus
from apps.meetings.models import ConsultantMeeting, ConsultantMeetingTime
from apps.projects.models import GroupMember, Project, ProjectGroup
from apps.tasks.models import Feedback, Submission

pytestmark = pytest.mark.django_db

postgres_only = pytest.mark.skipif(
    connection.vendor != "postgresql", reason="PostgreSQL'e özgü kontrol"
)


# --- Enum tipleri (OGVPTSS-35) ---------------------------------------------------------


@postgres_only
def test_enum_tipleri_veritabaninda_olusur():
    with connection.cursor() as cur:
        cur.execute(
            "SELECT typname FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace "
            "WHERE n.nspname = 'public' AND t.typtype = 'e'"
        )
        types = {row[0] for row in cur.fetchall()}
    assert types == {
        "user_role",
        "project_status",
        "slot_status",
        "meeting_status",
        "task_status",
        "feedback_decision",
        "invitation_status",
        "project_request_status",
    }


@postgres_only
def test_enum_disi_deger_veritabaninca_reddedilir(student):
    with pytest.raises(DataError), transaction.atomic():
        User.objects.filter(pk=student.pk).update(role="admin")


# --- User (OGVPTSS-36) -----------------------------------------------------------------


def test_sifre_hashlenerek_saklanir(student):
    with connection.cursor() as cur:
        cur.execute("SELECT password_hash FROM users WHERE id = %s", [student.pk])
        stored = cur.fetchone()[0]
    assert stored != "Guclu-Sifre-123"
    assert student.check_password("Guclu-Sifre-123")


def test_ayni_eposta_ile_ikinci_kayit_reddedilir(student):
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_student("ogrenci1@st.edu.tr", "Başka Biri", "Guclu-Sifre-123")


def test_eposta_ile_giris_yapilabilir(client, student):
    assert client.login(username="ogrenci1@st.edu.tr", password="Guclu-Sifre-123")


def test_varsayilan_degerler_veritabanindan_gelir(student):
    student.refresh_from_db()
    assert student.is_active is True
    assert student.created_at is not None
    assert student.is_student and not student.is_advisor


# --- Grup ve proje (OGVPTSS-37) --------------------------------------------------------


def test_ayni_ogrenci_ayni_gruba_iki_kez_eklenemez(group, student):
    with pytest.raises(IntegrityError), transaction.atomic():
        GroupMember.objects.create(group=group, student=student)


def test_ogrenci_birden_fazla_grupta_olabilir(group, student, student2):
    other = ProjectGroup.objects.create(name="Grup 2", created_by=student2)
    GroupMember.objects.create(group=other, student=student)
    assert student.group_memberships.count() == 2


def test_grupta_en_fazla_iki_ogrenci_olabilir(group, student2):
    GroupMember.objects.create(group=group, student=student2)
    third = User.objects.create_student("ogrenci3@st.edu.tr", "Can Öğrenci", "Guclu-Sifre-123")
    with pytest.raises(ValidationError):
        GroupMember(group=group, student=third).full_clean()


def test_gruba_danisman_uye_olarak_eklenemez(group, advisor):
    with pytest.raises(ValidationError):
        GroupMember(group=group, student=advisor).full_clean()


def test_grubun_sorumlusu_danisman_olmali(student):
    with pytest.raises(ValidationError):
        ProjectGroup(name="Hatalı", advisor=student, created_by=student).full_clean()


def test_proje_ogretim_uyesine_ait_ve_birden_fazla_gruba_atanabilir(group, advisor, student2):
    project = Project.objects.create(advisor=advisor, title="Proje Takip Sistemi", max_groups=2)
    project.refresh_from_db()
    assert project.status == ProjectStatus.PROPOSED
    other = ProjectGroup.objects.create(name="Grup 2", created_by=student2)
    group.project = project
    group.save()
    other.project = project
    other.save()
    assert project.assigned_count == 2
    assert project.remaining_slots == 0


def test_proje_kontenjani_en_az_bir(advisor):
    with pytest.raises(IntegrityError), transaction.atomic():
        Project.objects.create(advisor=advisor, title="Hatalı", max_groups=0)


# --- Görüşmeler (OGVPTSS-38) -----------------------------------------------------------


def test_gorusme_talebi_varsayilan_olarak_beklemede(group, advisor, student):
    start = timezone.now() + timedelta(days=1)
    slot = ConsultantMeetingTime.objects.create(
        advisor=advisor, starts_at=start, ends_at=start + timedelta(minutes=30)
    )
    meeting = ConsultantMeeting.objects.create(slot=slot, group=group, requested_by=student)
    slot.refresh_from_db()
    meeting.refresh_from_db()
    assert slot.status == SlotStatus.AVAILABLE
    assert meeting.status == MeetingStatus.PENDING


def test_bitis_saati_baslangictan_once_olamaz(advisor):
    start = timezone.now() + timedelta(days=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        ConsultantMeetingTime.objects.create(
            advisor=advisor, starts_at=start, ends_at=start - timedelta(minutes=30)
        )


# --- Görev, teslim, değerlendirme (OGVPTSS-39) -----------------------------------------


def _submission(group, student, version, tmp_path, settings, task=None):
    settings.MEDIA_ROOT = tmp_path
    sub = Submission(group=group, task=task, uploaded_by=student, version_no=version, file_name="rapor.pdf")
    sub.file.save("rapor.pdf", ContentFile(b"%PDF-1.4 test"), save=False)
    sub.save()
    return sub


def test_gorev_varsayilan_durumu_todo(task):
    task.refresh_from_db()
    assert task.status == TaskStatus.TODO


def test_ayni_grupta_ayni_surum_numarasiyla_ikinci_teslim_reddedilir(group, student, tmp_path, settings):
    _submission(group, student, 1, tmp_path, settings)
    with pytest.raises(IntegrityError), transaction.atomic():
        Submission.objects.create(
            group=group, uploaded_by=student, version_no=1, file_name="x.pdf", file="x.pdf"
        )


def test_teslim_istege_bagli_olarak_goreve_baglanabilir(group, task, student, tmp_path, settings):
    sub = _submission(group, student, 1, tmp_path, settings, task=task)
    assert sub.task == task and task.submissions.count() == 1


def test_eski_teslimler_korunur_ve_bir_teslime_birden_fazla_degerlendirme_baglanir(
    group, student, advisor, tmp_path, settings
):
    v1 = _submission(group, student, 1, tmp_path, settings)
    Feedback.objects.create(
        submission=v1, advisor=advisor, decision=FeedbackDecision.REVISION_REQUESTED
    )
    Feedback.objects.create(submission=v1, advisor=advisor, decision=FeedbackDecision.APPROVED)
    _submission(group, student, 2, tmp_path, settings)

    assert sorted(group.submissions.values_list("version_no", flat=True)) == [1, 2]
    assert v1.feedback.count() == 2
    assert v1.feedback.filter(is_final=True).count() == 0
    with connection.cursor() as cur:
        cur.execute("SELECT file_path FROM submissions WHERE id = %s", [v1.pk])
        assert cur.fetchone()[0].startswith(f"submissions/group_{group.pk}/v1/")
