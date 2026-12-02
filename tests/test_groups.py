"""
Grup, davet ve proje isteği kuralları (OGVPTSS-42, OGVPTSS-43) ve sayfaları.
"""

import pytest
from django.urls import reverse

from apps.accounts.models import User
from apps.common.enums import InvitationStatus, ProjectRequestStatus, ProjectStatus
from apps.projects import services
from apps.projects.models import GroupInvitation, GroupMember, Project, ProjectGroup, ProjectRequest
from apps.projects.services import GroupRuleError

pytestmark = pytest.mark.django_db
PW = "Guclu-Sifre-123"


@pytest.fixture
def ali(db):
    return User.objects.create_student("ali@st.edu.tr", "Ali", PW)


@pytest.fixture
def veli(db):
    return User.objects.create_student("veli@st.edu.tr", "Veli", PW)


@pytest.fixture
def can(db):
    return User.objects.create_student("can@st.edu.tr", "Can", PW)


@pytest.fixture
def hoca(db):
    return User.objects.create_advisor("hoca@edu.tr", "Ayşe Hoca", PW)


@pytest.fixture
def hoca2(db):
    return User.objects.create_advisor("hoca2@edu.tr", "Mehmet Hoca", PW)


@pytest.fixture
def marmara_ogrenci(db):
    return User.objects.create_student("deniz@marun.edu.tr", "Deniz", PW)


@pytest.fixture
def proje(hoca):
    return Project.objects.create(advisor=hoca, title="Takip Sistemi", max_groups=2)


def kur(student, name="Grup"):
    return services.create_group(student, name)


def ikili_grup(a, b, name="Grup"):
    g = kur(a, name)
    services.accept_invitation(services.invite_student(g, a, b.email), b)
    return g


# --- Grup kurma ve ayrılma --------------------------------------------------------------


def test_grup_kuran_ogrenci_uye_olur(ali):
    g = kur(ali, "Takım")
    assert list(g.members.values_list("student__email", flat=True)) == ["ali@st.edu.tr"]
    assert g.created_by == ali and g.advisor is None and g.project is None


def test_ogrenci_birden_fazla_grup_kurabilir(ali):
    kur(ali, "Birinci")
    kur(ali, "İkinci")
    assert services.groups_of(ali).count() == 2


def test_ogretim_uyesi_grup_kuramaz(hoca):
    with pytest.raises(GroupRuleError):
        kur(hoca)


def test_son_uye_ayrilinca_grup_kapanir(ali):
    g = kur(ali)
    services.leave_group(ali, g)
    assert not ProjectGroup.objects.filter(pk=g.pk).exists()


def test_projesi_atanmis_gruptan_ayrilinamaz(ali, proje, hoca):
    g = kur(ali)
    services.approve_requests(hoca, [services.request_project(g, ali, proje).pk])
    g.refresh_from_db()
    with pytest.raises(GroupRuleError):
        services.leave_group(ali, g)


def test_uyesi_olunmayan_gruptan_ayrilinamaz(ali, veli):
    g = kur(ali)
    with pytest.raises(GroupRuleError):
        services.leave_group(veli, g)


# --- Davetler ---------------------------------------------------------------------------


def test_davet_kabul_edilince_ogrenci_gruba_katilir(ali, veli):
    g = kur(ali)
    inv = services.invite_student(g, ali, "VELI@st.edu.tr")
    services.accept_invitation(inv, veli)
    inv.refresh_from_db()
    assert inv.status == InvitationStatus.ACCEPTED and inv.responded_at
    assert g.members.count() == 2


def test_davet_reddedilir(ali, veli):
    inv = services.invite_student(kur(ali), ali, veli.email)
    services.reject_invitation(inv, veli)
    inv.refresh_from_db()
    assert inv.status == InvitationStatus.REJECTED


def test_bekleyen_davet_iptal_edilir(ali, veli):
    inv = services.invite_student(kur(ali), ali, veli.email)
    services.cancel_invitation(inv, ali)
    inv.refresh_from_db()
    assert inv.status == InvitationStatus.CANCELLED


def test_baskasinin_davetini_kabul_edemez(ali, veli, can):
    inv = services.invite_student(kur(ali), ali, veli.email)
    with pytest.raises(GroupRuleError):
        services.accept_invitation(inv, can)


@pytest.mark.parametrize(
    "email, beklenen",
    [
        ("yok@st.edu.tr", "bulunamadı"),
        ("hoca@edu.tr", "yalnızca öğrenciler"),
        ("deniz@marun.edu.tr", "kendi kurumunuzdaki"),
        ("ali@st.edu.tr", "Kendinizi"),
    ],
)
def test_gecersiz_davetler_reddedilir(ali, hoca, marmara_ogrenci, email, beklenen):
    with pytest.raises(GroupRuleError, match=beklenen):
        services.invite_student(kur(ali), ali, email)


def test_baska_grubu_olan_ogrenci_de_davet_edilebilir(ali, veli):
    kur(veli, "Veli'nin grubu")
    g = kur(ali)
    services.accept_invitation(services.invite_student(g, ali, veli.email), veli)
    assert services.groups_of(veli).count() == 2


def test_grubun_uyesi_tekrar_davet_edilemez(ali, veli):
    g = ikili_grup(ali, veli)
    with pytest.raises(GroupRuleError, match="zaten bu grubun üyesi"):
        services.invite_student(g, ali, veli.email)


def test_bekleyen_davetle_birlikte_grup_dolu_sayilir(ali, veli, can):
    g = kur(ali)
    services.invite_student(g, ali, veli.email)
    with pytest.raises(GroupRuleError, match="en fazla 2"):
        services.invite_student(g, ali, can.email)


def test_ayni_kisiye_ikinci_bekleyen_davet_gonderilemez(ali, veli):
    g = kur(ali)
    services.invite_student(g, ali, veli.email)
    with pytest.raises(GroupRuleError):
        services.invite_student(g, ali, veli.email)


def test_bir_davet_kabul_edilince_diger_davetler_gecerli_kalir(ali, veli, can):
    g1 = kur(ali, "G1")
    g2 = kur(can, "G2")
    inv1 = services.invite_student(g1, ali, veli.email)
    inv2 = services.invite_student(g2, can, veli.email)
    services.accept_invitation(inv1, veli)
    inv2.refresh_from_db()
    assert inv2.status == InvitationStatus.PENDING
    services.accept_invitation(inv2, veli)
    assert services.groups_of(veli).count() == 2


def test_grup_dolunca_grubun_bekleyen_davetleri_iptal_olur(ali, veli, can):
    g = kur(ali)
    inv = services.invite_student(g, ali, veli.email)
    # can, ali'nin grubuna doğrudan eklenir; grup dolar (2/2)
    GroupMember.objects.create(group=g, student=can)
    with pytest.raises(GroupRuleError, match="Grup dolu"):
        services.accept_invitation(inv, veli)


# --- Proje istekleri ---------------------------------------------------------------------


def test_grup_projeye_istek_gonderir(ali, proje):
    req = services.request_project(kur(ali), ali, proje, "Bu proje ilgimizi çekiyor.")
    assert req.status == ProjectRequestStatus.PENDING


def test_ayni_projeye_ikinci_bekleyen_istek_gonderilemez(ali, proje):
    g = kur(ali)
    services.request_project(g, ali, proje)
    with pytest.raises(GroupRuleError):
        services.request_project(g, ali, proje)


def test_baska_kurumun_projesine_istek_gonderilemez(marmara_ogrenci, proje):
    with pytest.raises(GroupRuleError, match="kendi kurumunuzdaki"):
        services.request_project(kur(marmara_ogrenci), marmara_ogrenci, proje)


def test_kapali_projeye_istek_gonderilemez(ali, proje):
    proje.status = ProjectStatus.COMPLETED
    proje.save()
    with pytest.raises(GroupRuleError, match="kabul etmiyor"):
        services.request_project(kur(ali), ali, proje)


def test_onaylaninca_proje_ve_danisman_atanir_diger_istekler_iptal_olur(ali, hoca, hoca2, proje):
    g = kur(ali)
    diger = Project.objects.create(advisor=hoca2, title="Başka proje")
    r1 = services.request_project(g, ali, proje)
    r2 = services.request_project(g, ali, diger)
    approved, skipped = services.approve_requests(hoca, [r1.pk])
    g.refresh_from_db(); r2.refresh_from_db()
    assert approved == 1 and not skipped
    assert g.project == proje and g.advisor == hoca
    assert r2.status == ProjectRequestStatus.CANCELLED


def test_ogretim_uyesi_baskasinin_projesine_gelen_istegi_onaylayamaz(ali, hoca2, proje):
    r = services.request_project(kur(ali), ali, proje)
    approved, _ = services.approve_requests(hoca2, [r.pk])
    r.refresh_from_db()
    assert approved == 0 and r.status == ProjectRequestStatus.PENDING


def test_kontenjan_dolunca_kalan_istekler_reddedilir(ali, veli, can, hoca, proje):
    # proje kontenjanı 2
    istekler = [services.request_project(kur(s, s.full_name), s, proje).pk for s in (ali, veli, can)]
    approved, skipped = services.approve_requests(hoca, istekler)  # "tümünü onayla"
    assert approved == 2
    assert len(skipped) == 1 and "kontenjan" in skipped[0]
    son = ProjectRequest.objects.get(pk=istekler[2])
    assert son.status == ProjectRequestStatus.REJECTED
    assert proje.groups.count() == 2


def test_istekler_toplu_reddedilir(ali, veli, hoca, proje):
    ids = [services.request_project(kur(s, s.full_name), s, proje).pk for s in (ali, veli)]
    assert services.reject_requests(hoca, ids, "Konu dolu") == 2
    assert set(ProjectRequest.objects.values_list("decision_note", flat=True)) == {"Konu dolu"}


# --- Sayfalar ---------------------------------------------------------------------------


def test_gruplarim_ve_grup_sayfasi(client, ali):
    client.force_login(ali)
    assert "Yeni grup kur" in client.get(reverse("projects:my_groups")).content.decode()
    response = client.post(reverse("projects:group_create"), {"name": "Takım A"})
    g = ProjectGroup.objects.get()
    assert response.url == reverse("projects:group_detail", args=[g.pk])
    client.post(reverse("projects:group_create"), {"name": "Takım B"})
    html = client.get(reverse("projects:my_groups")).content.decode()
    assert "Takım A" in html and "Takım B" in html
    assert "Davet gönder" in client.get(reverse("projects:group_detail", args=[g.pk])).content.decode()


def test_baskasinin_grup_sayfasi_404(client, ali, veli):
    g = kur(ali)
    client.force_login(veli)
    assert client.get(reverse("projects:group_detail", args=[g.pk])).status_code == 404
    assert client.post(reverse("projects:invite", args=[g.pk]), {"email": "can@st.edu.tr"}).status_code == 404


def test_davet_sayfadan_gonderilir_ve_kabul_edilir(client, ali, veli):
    client.force_login(ali)
    client.post(reverse("projects:group_create"), {"name": "Takım A"})
    g = ProjectGroup.objects.get()
    client.post(reverse("projects:invite", args=[g.pk]), {"email": "veli@st.edu.tr"})
    assert "Bekliyor" in client.get(reverse("projects:sent_invitations")).content.decode()

    client.force_login(veli)
    inv = GroupInvitation.objects.get()
    assert "Takım A" in client.get(reverse("projects:incoming_invitations")).content.decode()
    client.post(reverse("projects:invitation_action", args=[inv.pk, "kabul"]))
    assert GroupMember.objects.filter(student=veli).exists()


def test_hatali_davet_mesaj_olarak_gosterilir(client, ali):
    g = kur(ali)
    client.force_login(ali)
    response = client.post(reverse("projects:invite", args=[g.pk]), {"email": "yok@st.edu.tr"}, follow=True)
    assert "bulunamadı" in response.content.decode()


def test_ogrenci_istegi_secilen_grubu_adina_gonderir(client, ali, proje):
    kur(ali, "Birinci")
    ikinci = kur(ali, "İkinci")
    client.force_login(ali)
    client.post(reverse("projects:project_request", args=[proje.pk]), {"group_id": ikinci.pk, "message": ""})
    assert ProjectRequest.objects.get().group == ikinci


def test_ogrenci_uyesi_olmadigi_grup_adina_istek_gonderemez(client, ali, veli, proje):
    g = kur(veli)
    client.force_login(ali)
    client.post(reverse("projects:project_request", args=[proje.pk]), {"group_id": g.pk})
    assert not ProjectRequest.objects.exists()


# --- Doğrudan atama ---------------------------------------------------------------------


def test_ogretim_uyesi_proje_olustururken_gruplari_dogrudan_atar(client, ali, veli, hoca):
    g1, g2 = kur(ali, "A"), kur(veli, "B")
    client.force_login(hoca)
    client.post(
        reverse("projects:project_create"),
        {"title": "Doğrudan", "max_groups": 2, "status": "active", "groups": [g1.pk, g2.pk]},
    )
    p = Project.objects.get()
    g1.refresh_from_db(); g2.refresh_from_db()
    assert g1.project == p and g2.project == p
    assert g1.advisor == hoca and g2.advisor == hoca


def test_dogrudan_atamada_kontenjan_asilamaz(client, ali, veli, hoca):
    g1, g2 = kur(ali, "A"), kur(veli, "B")
    client.force_login(hoca)
    response = client.post(
        reverse("projects:project_create"),
        {"title": "Az kontenjan", "max_groups": 1, "status": "active", "groups": [g1.pk, g2.pk]},
    )
    assert response.status_code == 200 and "Kontenjan 1 grup" in response.content.decode()
    assert not Project.objects.exists()


def test_dogrudan_atama_bekleyen_istekleri_sonuclandirir(ali, hoca, hoca2, proje):
    g = kur(ali)
    r1 = services.request_project(g, ali, proje)
    r2 = services.request_project(g, ali, Project.objects.create(advisor=hoca2, title="Başka"))
    services.assign_groups(hoca, proje, [g])
    r1.refresh_from_db(); r2.refresh_from_db()
    assert r1.status == ProjectRequestStatus.APPROVED
    assert r2.status == ProjectRequestStatus.CANCELLED


def test_baska_kurumun_grubu_atanamaz_ve_listelenmez(marmara_ogrenci, hoca, proje):
    g = kur(marmara_ogrenci)
    assert g not in services.assignable_groups(hoca, proje)
    with pytest.raises(GroupRuleError, match="atanamaz"):
        services.assign_groups(hoca, proje, [g])


def test_baska_projeye_atanmis_grup_atanamaz(ali, hoca, hoca2, proje):
    g = kur(ali)
    diger = Project.objects.create(advisor=hoca2, title="Başka")
    services.assign_groups(hoca2, diger, [g])
    with pytest.raises(GroupRuleError, match="atanamaz"):
        services.assign_groups(hoca, proje, [g])


def test_secim_kaldirilan_grup_projeden_cikarilir_ama_teslim_yaptiysa_cikarilamaz(ali, veli, hoca, proje, tmp_path, settings):
    from django.core.files.uploadedfile import SimpleUploadedFile

    from apps.tasks import services as ts

    settings.MEDIA_ROOT = tmp_path
    g1, g2 = kur(ali, "A"), kur(veli, "B")
    services.assign_groups(hoca, proje, [g1, g2])
    assert services.assign_groups(hoca, proje, [g1]) == (0, 1)  # g2 çıkarıldı
    g2.refresh_from_db()
    assert g2.project is None and g2.advisor is None

    g1.refresh_from_db()
    ts.submit(g1, ali, SimpleUploadedFile("r.pdf", b"%PDF"))
    with pytest.raises(GroupRuleError, match="teslim yaptığı"):
        services.assign_groups(hoca, proje, [])


def test_ogretim_uyesi_proje_acar_ve_ogrenci_gorur(client, hoca, ali):
    client.force_login(hoca)
    client.post(
        reverse("projects:project_create"),
        {"title": "Yapay Zeka Projesi", "description": "", "max_groups": 3, "status": "proposed"},
    )
    p = Project.objects.get()
    assert p.advisor == hoca and p.max_groups == 3
    client.force_login(ali)
    assert "Yapay Zeka Projesi" in client.get(reverse("projects:student_projects")).content.decode()


def test_ogretim_uyesi_baskasinin_projesini_goremez(client, hoca2, proje):
    client.force_login(hoca2)
    assert client.get(reverse("projects:advisor_project_detail", args=[proje.pk])).status_code == 404
    assert client.get(reverse("projects:project_update", args=[proje.pk])).status_code == 404


def test_tumunu_onayla_yalnizca_o_projenin_isteklerini_kapsar(client, ali, veli, hoca):
    p1 = Project.objects.create(advisor=hoca, title="P1", max_groups=5)
    p2 = Project.objects.create(advisor=hoca, title="P2", max_groups=5)
    r1 = services.request_project(kur(ali, "A"), ali, p1)
    r2 = services.request_project(kur(veli, "B"), veli, p2)
    client.force_login(hoca)
    client.post(reverse("projects:request_decision"), {"action": "approve_all", "scope": f"proje-{p1.pk}"})
    r1.refresh_from_db(); r2.refresh_from_db()
    assert r1.status == ProjectRequestStatus.APPROVED
    assert r2.status == ProjectRequestStatus.PENDING


def test_secilen_istekler_sayfadan_onaylanir(client, ali, hoca, proje):
    r = services.request_project(kur(ali), ali, proje)
    client.force_login(hoca)
    client.post(reverse("projects:request_decision"), {"action": "approve", "request_ids": [r.pk]})
    assert ProjectGroup.objects.get().advisor == hoca
    assert "Takip Sistemi" in client.get(reverse("projects:advisor_groups")).content.decode()


def test_ogrenci_ogretim_uyesi_sayfalarina_giremez(client, ali):
    client.force_login(ali)
    assert client.get(reverse("projects:advisor_projects")).status_code == 403
    assert client.post(reverse("projects:request_decision"), {"action": "approve_all"}).status_code == 403
