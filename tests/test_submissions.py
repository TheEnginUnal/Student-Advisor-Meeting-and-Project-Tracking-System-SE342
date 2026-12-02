"""
Proje teslimleri ve değerlendirmeleri (OGVPTSS-47, OGVPTSS-48; FR-05, FR-06).
"""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.accounts.models import User
from apps.common.enums import FeedbackDecision
from apps.projects import services as group_services
from apps.projects.models import Project
from apps.tasks import services
from apps.tasks.services import SubmissionRuleError

pytestmark = pytest.mark.django_db
PW = "Guclu-Sifre-123"


@pytest.fixture(autouse=True)
def media(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path


def pdf(name="rapor.pdf", size=None):
    content = b"%PDF-1.4 deneme" if size is None else b"x" * size
    return SimpleUploadedFile(name, content, content_type="application/pdf")


@pytest.fixture
def hoca(db):
    return User.objects.create_advisor("hoca@edu.tr", "Ayşe Hoca", PW)


@pytest.fixture
def hoca2(db):
    return User.objects.create_advisor("hoca2@edu.tr", "Mehmet Hoca", PW)


@pytest.fixture
def ali(db):
    return User.objects.create_student("ali@st.edu.tr", "Ali", PW)


@pytest.fixture
def veli(db):
    return User.objects.create_student("veli@st.edu.tr", "Veli", PW)


@pytest.fixture
def grup(ali, hoca):
    """Projesi atanmış grup (danışmanı hoca)."""
    proje = Project.objects.create(
        advisor=hoca, title="Takip Sistemi", submission_guidelines="Rapor PDF olarak yüklenmeli."
    )
    g = group_services.create_group(ali, "Takım")
    group_services.approve_requests(hoca, [group_services.request_project(g, ali, proje).pk])
    g.refresh_from_db()
    return g


# --- Teslim -----------------------------------------------------------------------------


def test_teslim_surum_numarasi_artar_ve_eski_surum_korunur(grup, ali):
    v1 = services.submit(grup, ali, pdf(), "İlk taslak")
    v2 = services.submit(grup, ali, pdf("rapor_v2.pdf"))
    assert (v1.version_no, v2.version_no) == (1, 2)
    assert v1.note == "İlk taslak" and v2.file_name == "rapor_v2.pdf"
    assert grup.submissions.count() == 2


def test_projesi_olmayan_grup_teslim_yapamaz(veli):
    g = group_services.create_group(veli, "Projesiz")
    with pytest.raises(SubmissionRuleError, match="proje atanmadı"):
        services.submit(g, veli, pdf())


def test_grup_uyesi_olmayan_teslim_yapamaz(grup, veli):
    with pytest.raises(SubmissionRuleError, match="üyesi değilsiniz"):
        services.submit(grup, veli, pdf())


def test_izin_verilmeyen_dosya_turu_reddedilir(grup, ali):
    with pytest.raises(SubmissionRuleError, match="kabul edilmiyor"):
        services.submit(grup, ali, SimpleUploadedFile("virus.exe", b"MZ"))


def test_20_mb_ustu_dosya_reddedilir(grup, ali):
    with pytest.raises(SubmissionRuleError, match="20 MB"):
        services.submit(grup, ali, pdf(size=services.MAX_UPLOAD_BYTES + 1))


def test_bos_dosya_reddedilir(grup, ali):
    with pytest.raises(SubmissionRuleError, match="boş"):
        services.submit(grup, ali, pdf(size=0))


# --- Değerlendirme ----------------------------------------------------------------------


def test_danisman_teslimi_degerlendirir_ve_sinir_yoktur(grup, ali, hoca):
    v1 = services.submit(grup, ali, pdf())
    for i in range(5):  # değerlendirme sayısına sınır yok
        services.review(hoca, v1, FeedbackDecision.REVISION_REQUESTED, f"Düzeltme {i}")
    assert v1.feedback.count() == 5
    assert not grup.submissions_closed


def test_duzeltme_isterken_yorum_zorunlu(grup, ali, hoca):
    v1 = services.submit(grup, ali, pdf())
    with pytest.raises(SubmissionRuleError, match="neyi düzelteceğini"):
        services.review(hoca, v1, FeedbackDecision.REVISION_REQUESTED, "")


def test_baska_ogretim_uyesi_degerlendiremez(grup, ali, hoca2):
    v1 = services.submit(grup, ali, pdf())
    with pytest.raises(SubmissionRuleError, match="danışmanı"):
        services.review(hoca2, v1, FeedbackDecision.APPROVED)


def test_duzeltme_sonrasi_yeni_surum_yuklenir(grup, ali, hoca):
    v1 = services.submit(grup, ali, pdf())
    services.review(hoca, v1, FeedbackDecision.REVISION_REQUESTED, "Giriş bölümünü genişletin.")
    v2 = services.submit(grup, ali, pdf("rapor_v2.pdf"), "Giriş genişletildi.")
    services.review(hoca, v2, FeedbackDecision.APPROVED, "Güzel.")
    assert v2.version_no == 2 and v1.feedback.count() == 1 and v2.feedback.count() == 1


def test_son_degerlendirme_teslim_surecini_kapatir(grup, ali, hoca):
    v1 = services.submit(grup, ali, pdf())
    services.review(hoca, v1, FeedbackDecision.APPROVED, "Tebrikler.", is_final=True)
    grup.refresh_from_db()
    assert grup.submissions_closed
    with pytest.raises(SubmissionRuleError, match="son değerlendirme"):
        services.submit(grup, ali, pdf())
    with pytest.raises(SubmissionRuleError, match="son değerlendirmesi"):
        services.review(hoca, v1, FeedbackDecision.APPROVED)


def test_son_degerlendirme_istenen_anda_ilk_surumde_bile_verilebilir(grup, ali, hoca):
    v1 = services.submit(grup, ali, pdf())
    fb = services.review(hoca, v1, FeedbackDecision.REVISION_REQUESTED, "Yetersiz.", is_final=True)
    assert fb.is_final and grup.final_feedback == fb


def test_degerlendirme_bekleyenler_listesi(grup, ali, hoca):
    assert services.awaiting_review(hoca) == []
    v1 = services.submit(grup, ali, pdf())
    assert services.awaiting_review(hoca) == [v1]
    services.review(hoca, v1, FeedbackDecision.REVISION_REQUESTED, "Düzelt")
    assert services.awaiting_review(hoca) == []
    v2 = services.submit(grup, ali, pdf())
    assert services.awaiting_review(hoca) == [v2]


# --- Sayfalar ve dosya erişimi ----------------------------------------------------------


def test_ogrenci_proje_sayfasinda_yonergeyi_gorur_ve_yukler(client, grup, ali):
    client.force_login(ali)
    page = reverse("tasks:student_project", args=[grup.pk])
    html = client.get(page).content.decode()
    assert "Rapor PDF olarak yüklenmeli." in html and "İlk teslimi yükle" in html
    client.post(reverse("tasks:submit", args=[grup.pk]), {"file": pdf(), "note": "Taslak"})
    html = client.get(page).content.decode()
    assert "v1" in html and "Değerlendirme bekleniyor" in html


def test_projelerim_listesi_her_grubun_projesini_gosterir(client, grup, ali, hoca):
    ikinci_proje = Project.objects.create(advisor=hoca, title="İkinci Proje")
    ikinci = group_services.create_group(ali, "Takım 2")
    group_services.assign_groups(hoca, ikinci_proje, [ikinci])
    client.force_login(ali)
    html = client.get(reverse("tasks:student_projects")).content.decode()
    assert "Takip Sistemi" in html and "İkinci Proje" in html


def test_her_grubun_teslimleri_ayri_surumlenir(grup, ali, hoca):
    ikinci = group_services.create_group(ali, "Takım 2")
    group_services.assign_groups(hoca, Project.objects.create(advisor=hoca, title="P2"), [ikinci])
    ikinci.refresh_from_db()
    services.submit(grup, ali, pdf())
    services.submit(grup, ali, pdf())
    assert services.submit(ikinci, ali, pdf()).version_no == 1


def test_uyesi_olunmayan_grubun_proje_sayfasi_404(client, grup, veli):
    client.force_login(veli)
    assert client.get(reverse("tasks:student_project", args=[grup.pk])).status_code == 404
    assert client.post(reverse("tasks:submit", args=[grup.pk]), {"file": pdf()}).status_code == 404


def test_hatali_dosya_mesaj_olarak_gosterilir(client, grup, ali):
    client.force_login(ali)
    response = client.post(
        reverse("tasks:submit", args=[grup.pk]), {"file": SimpleUploadedFile("a.exe", b"MZ")}, follow=True
    )
    assert "kabul edilmiyor" in response.content.decode()
    assert grup.submissions.count() == 0


def test_ogretim_uyesi_sayfadan_degerlendirir_ve_ogrenci_gorur(client, grup, ali, hoca):
    v1 = services.submit(grup, ali, pdf())
    client.force_login(hoca)
    html = client.get(reverse("tasks:advisor_inbox")).content.decode()
    assert "Takip Sistemi" in html and "Değerlendirme bekliyor" in html
    client.post(
        reverse("tasks:group_submissions", args=[grup.pk]),
        {"submission_id": v1.pk, "decision": "revision_requested", "comment": "Kaynakçayı ekleyin."},
    )
    client.force_login(ali)
    html = client.get(reverse("tasks:student_project", args=[grup.pk])).content.decode()
    assert "Kaynakçayı ekleyin." in html and "Düzeltme istendi" in html


def test_teslimler_proje_bazli_listelenir(client, grup, ali, hoca):
    Project.objects.create(advisor=hoca, title="Grupsuz Proje")
    client.force_login(hoca)
    html = client.get(reverse("tasks:advisor_inbox")).content.decode()
    assert "Takip Sistemi" in html and "Grupsuz Proje" in html
    assert "Bu projeye henüz grup atanmadı" in html


def test_son_degerlendirme_sonrasi_yukleme_formu_gizlenir(client, grup, ali, hoca):
    v1 = services.submit(grup, ali, pdf())
    services.review(hoca, v1, FeedbackDecision.APPROVED, "Tamam", is_final=True)
    client.force_login(ali)
    html = client.get(reverse("tasks:student_project", args=[grup.pk])).content.decode()
    assert "Projeniz tamamlandı" in html
    assert reverse("tasks:submit", args=[grup.pk]) not in html  # yükleme formu yok


def test_dosyayi_yalnizca_grup_uyesi_ve_danisman_indirir(client, grup, ali, veli, hoca, hoca2):
    v1 = services.submit(grup, ali, pdf())
    url = reverse("tasks:download", args=[v1.pk])
    for user, code in [(ali, 200), (hoca, 200), (veli, 404), (hoca2, 404)]:
        client.force_login(user)
        assert client.get(url).status_code == code, user.email


def test_baska_ogretim_uyesi_grubun_teslim_sayfasini_goremez(client, grup, hoca2):
    client.force_login(hoca2)
    assert client.get(reverse("tasks:group_submissions", args=[grup.pk])).status_code == 404


def test_media_klasoru_herkese_acik_degil(client, grup, ali):
    v1 = services.submit(grup, ali, pdf())
    assert client.get("/media/" + v1.file.name).status_code == 404
