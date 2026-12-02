"""
Kullanıcı CRUD sayfalarının testleri (OGVPTSS-41, FR-01, FR-07).
"""

import pytest
from django.urls import reverse

from apps.accounts.models import User
from apps.common.enums import UserRole

pytestmark = pytest.mark.django_db

PASSWORD = "Guclu-Sifre-123"


def register(client, kind, email, **extra):
    data = {
        "institution": "maltepe",
        "full_name": "Test Kullanıcı",
        "email": email,
        "password1": PASSWORD,
        "password2": PASSWORD,
        **extra,
    }
    return client.post(reverse("accounts:register", args=[kind]), data)


# --- Kayıt (create) --------------------------------------------------------------------


def test_kayit_ol_dogrudan_ogrenci_kaydini_acar(client):
    response = client.get(reverse("accounts:register_choice"))
    assert response.status_code == 302
    assert response.url == reverse("accounts:register", args=["ogrenci"])


def test_kayit_sayfasinda_ogrenci_ve_ogretim_uyesi_sekmeleri_var(client):
    html = client.get(reverse("accounts:register", args=["ogrenci"])).content.decode()
    assert reverse("accounts:register", args=["ogrenci"]) in html
    assert reverse("accounts:register", args=["ogretim-uyesi"]) in html


def test_sekme_degisince_secili_kurum_korunur(client):
    response = client.get(reverse("accounts:register", args=["ogretim-uyesi"]) + "?kurum=maltepe")
    assert response.context["form"].initial["institution"] == "maltepe"


def test_ogrenci_kaydi_olusur_ve_ogrenci_paneline_gider(client):
    response = register(client, "ogrenci", "Ali@ST.EDU.TR")
    assert response.status_code == 302
    user = User.objects.get(email="ali@st.edu.tr")
    assert user.role == UserRole.STUDENT
    assert user.institution.code == "maltepe"
    assert client.get(reverse("accounts:home")).url == reverse("accounts:student_home")


def test_ogretim_uyesi_kaydi_olusur(client):
    register(client, "ogretim-uyesi", "ayse@edu.tr")
    assert User.objects.get(email="ayse@edu.tr").role == UserRole.ADVISOR


def test_ogrenci_epostasiyla_ogretim_uyesi_kaydi_hata_verir(client):
    response = register(client, "ogretim-uyesi", "ali@st.edu.tr")
    assert response.status_code == 200
    assert "ile öğretim üyesi olarak kayıt olamazsınız" in response.content.decode()
    assert not User.objects.exists()


def test_ogretim_uyesi_epostasiyla_ogrenci_kaydi_hata_verir(client):
    response = register(client, "ogrenci", "ayse@edu.tr")
    assert "ile öğrenci olarak kayıt olamazsınız" in response.content.decode()
    assert not User.objects.exists()


def test_kuruma_ait_olmayan_eposta_hata_verir(client):
    response = register(client, "ogrenci", "ali@gmail.com")
    assert "için tanımlı değil" in response.content.decode()
    assert not User.objects.exists()


def test_marmara_ogrencisi_kayit_olur_ve_marmara_temasini_gorur(client):
    register(client, "ogrenci", "ali@marun.edu.tr", institution="marmara")
    user = User.objects.get(email="ali@marun.edu.tr")
    assert user.institution.code == "marmara"
    html = client.get(reverse("accounts:profile")).content.decode()
    assert "institutions/marmara/logo.png" in html
    assert "Marmara Üniversitesi" in html


def test_baska_kurumun_epostasi_secilen_kurumda_reddedilir(client):
    response = register(client, "ogrenci", "ali@marun.edu.tr", institution="maltepe")
    assert "Marmara Üniversitesi kurumuna ait" in response.content.decode()
    assert not User.objects.exists()


def test_ayni_eposta_ile_ikinci_kayit_hata_verir(client):
    register(client, "ogrenci", "ali@st.edu.tr")
    client.logout()
    response = register(client, "ogrenci", "ALI@st.edu.tr")
    assert "zaten var" in response.content.decode()
    assert User.objects.count() == 1


def test_sifreler_eslesmezse_kayit_olmaz(client):
    response = register(client, "ogrenci", "ali@st.edu.tr", password2="Baska-Sifre-456")
    assert "Şifreler eşleşmiyor" in response.content.decode()
    assert not User.objects.exists()


def test_zayif_sifre_reddedilir(client):
    response = register(client, "ogrenci", "ali@st.edu.tr", password1="123", password2="123")
    assert response.status_code == 200
    assert not User.objects.exists()


def test_tanimsiz_kayit_turu_404(client):
    assert client.get(reverse("accounts:register", args=["yonetici"])).status_code == 404


# --- Giriş / çıkış ---------------------------------------------------------------------


@pytest.fixture
def student(db):
    return User.objects.create_student("ali@st.edu.tr", "Ali Öğrenci", PASSWORD)


@pytest.fixture
def advisor(db):
    return User.objects.create_advisor("ayse@edu.tr", "Ayşe Hoca", PASSWORD)


def test_eposta_ve_sifre_ile_giris(client, student):
    response = client.post(reverse("accounts:login"), {"username": "ALI@st.edu.tr", "password": PASSWORD})
    assert response.status_code == 302
    assert client.get(reverse("accounts:student_home")).status_code == 200


def test_hatali_sifre_ile_giris_yapilamaz(client, student):
    response = client.post(reverse("accounts:login"), {"username": "ali@st.edu.tr", "password": "yanlis"})
    assert "E-posta veya şifre hatalı" in response.content.decode()


def test_cikis_yapilinca_oturum_kapanir(client, student):
    client.force_login(student)
    client.post(reverse("accounts:logout"))
    assert client.get(reverse("accounts:profile")).status_code == 302


# --- Rol bazlı erişim (FR-07) ----------------------------------------------------------


def test_giris_yapmamis_kullanici_giris_sayfasina_yonlenir(client):
    response = client.get(reverse("accounts:student_home"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))


def test_ogrenci_ogretim_uyesi_paneline_giremez(client, student):
    client.force_login(student)
    assert client.get(reverse("accounts:advisor_home")).status_code == 403


def test_ogretim_uyesi_ogrenci_paneline_giremez(client, advisor):
    client.force_login(advisor)
    assert client.get(reverse("accounts:student_home")).status_code == 403


# --- Profil (read / update) ------------------------------------------------------------


def test_profil_kurumu_ve_rolu_gosterir(client, student):
    client.force_login(student)
    html = client.get(reverse("accounts:profile")).content.decode()
    assert "Maltepe Üniversitesi" in html
    assert "Öğrenci" in html


def test_kurum_logosu_ve_renkleri_sayfaya_gelir(client, student):
    client.force_login(student)
    html = client.get(reverse("accounts:profile")).content.decode()
    assert student.institution.theme.primary in html
    assert student.institution.theme.logo in html


def test_sol_menu_role_gore_degisir(client, student, advisor):
    client.force_login(student)
    assert "Görüşmelerim" in client.get(reverse("accounts:student_home")).content.decode()
    client.force_login(advisor)
    html = client.get(reverse("accounts:advisor_home")).content.decode()
    assert "Görüşme saatlerim" in html
    assert "Görüşmelerim" not in html


def test_ad_guncellenir_ama_eposta_degismez(client, student):
    client.force_login(student)
    client.post(
        reverse("accounts:profile_edit"),
        {"full_name": "Ali Yeni", "email": "hacker@edu.tr"},
    )
    student.refresh_from_db()
    assert student.full_name == "Ali Yeni"
    assert student.email == "ali@st.edu.tr"


def test_sifre_degistirilir(client, student):
    client.force_login(student)
    client.post(
        reverse("accounts:password_change"),
        {"old_password": PASSWORD, "new_password1": "Yeni-Sifre-789", "new_password2": "Yeni-Sifre-789"},
    )
    student.refresh_from_db()
    assert student.check_password("Yeni-Sifre-789")


# --- Hesabı kapatma (silme yerine pasifleştirme) ---------------------------------------


def test_hesap_kapatilinca_silinmez_ve_giris_yapilamaz(client, student):
    client.force_login(student)
    client.post(reverse("accounts:deactivate"), {"password": PASSWORD})
    student.refresh_from_db()
    assert student.is_active is False
    assert not client.login(username="ali@st.edu.tr", password=PASSWORD)


def test_yanlis_sifreyle_hesap_kapatilamaz(client, student):
    client.force_login(student)
    client.post(reverse("accounts:deactivate"), {"password": "yanlis"})
    student.refresh_from_db()
    assert student.is_active is True
