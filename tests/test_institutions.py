"""
Kurumlar ve e-posta → rol algoritmasının testleri.

- extract_domain ve DomainEmailPolicy: saf Python, veritabanı kullanmaz.
- Kurum tabloları ve kayıt algoritması: migration ile eklenen Maltepe ve Marmara
  kayıtları üzerinden çalışır.
"""

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.db import IntegrityError, transaction

from apps.accounts.institutions import (
    DomainEmailPolicy,
    EmailRolePolicy,
    InvalidEmailError,
    RegistrationEmailError,
    check_registration_email,
    extract_domain,
    get_institution,
    institution_choices,
    institution_for_email,
)
from apps.accounts.models import Institution, InstitutionEmailDomain, User
from apps.common.enums import UserRole


# --- extract_domain --------------------------------------------------------------------


@pytest.mark.parametrize(
    "email, domain",
    [
        ("ali@st.edu.tr", "st.edu.tr"),
        ("  Ali.Veli@ST.EDU.TR ", "st.edu.tr"),
        ("ayse@edu.tr", "edu.tr"),
    ],
)
def test_alan_adi_at_isaretinden_sonrasi_kucuk_harfle_alinir(email, domain):
    assert extract_domain(email) == domain


@pytest.mark.parametrize("email", ["", "ali", "@st.edu.tr", "ali@", "a@b@st.edu.tr"])
def test_gecersiz_eposta_reddedilir(email):
    with pytest.raises(InvalidEmailError):
        extract_domain(email)


# --- Arayüz ve politika (veritabanı yok) -------------------------------------------------

POLICY = DomainEmailPolicy(student_domains=("st.edu.tr",), advisor_domains=("edu.tr",))


def test_arayuz_dogrudan_kullanilamaz():
    with pytest.raises(TypeError):
        EmailRolePolicy()


def test_politika_rolu_alan_adindan_bulur():
    assert POLICY.role_for_email("ali@st.edu.tr") == UserRole.STUDENT
    assert POLICY.role_for_email("ayse@edu.tr") == UserRole.ADVISOR
    assert POLICY.role_for_email("ali@gmail.com") is None


def test_alt_alan_adi_ust_alan_adiyla_eslesmez():
    # "edu.tr" tanımı "cs.edu.tr" adresini kapsamaz (tam eşleşme).
    assert POLICY.role_for_email("ali@cs.edu.tr") is None


def test_ayni_alan_adi_iki_role_tanimlanamaz():
    with pytest.raises(ImproperlyConfigured):
        DomainEmailPolicy(student_domains=("x.edu.tr",), advisor_domains=("x.edu.tr",))


# --- Kurum tabloları ---------------------------------------------------------------------

pytestmark_db = pytest.mark.django_db


@pytestmark_db
def test_migration_maltepe_ve_marmarayi_ekler():
    assert dict(institution_choices()) == {
        "maltepe": "Maltepe Üniversitesi",
        "marmara": "Marmara Üniversitesi",
    }
    marmara = get_institution("marmara")
    assert marmara.domains_for_role(UserRole.STUDENT) == ("marun.edu.tr",)
    assert marmara.domains_for_role(UserRole.ADVISOR) == ("marmara.edu.tr",)
    assert marmara.theme.logo == "institutions/marmara/logo.png"


@pytestmark_db
def test_ayni_alan_adi_iki_kuruma_tanimlanamaz():
    with pytest.raises(IntegrityError), transaction.atomic():
        InstitutionEmailDomain.objects.create(
            institution=get_institution("marmara"), domain="st.edu.tr", role=UserRole.STUDENT
        )


@pytestmark_db
def test_alan_adi_kucuk_harfe_cevrilerek_kaydedilir():
    inst = Institution.objects.create(code="ornek", name="Örnek Üniversitesi")
    row = InstitutionEmailDomain.objects.create(institution=inst, domain="@OGR.Ornek.EDU.TR", role=UserRole.STUDENT)
    assert row.domain == "ogr.ornek.edu.tr"


@pytestmark_db
def test_kurum_eposta_alan_adindan_bulunur():
    assert institution_for_email("ali@st.edu.tr").code == "maltepe"
    assert institution_for_email("ali@MARUN.edu.tr").code == "marmara"
    assert institution_for_email("ali@gmail.com") is None
    assert institution_for_email("bozuk-adres") is None


@pytestmark_db
def test_pasif_kurum_listelenmez_ve_eslesmez():
    Institution.objects.filter(code="marmara").update(is_active=False)
    assert "marmara" not in dict(institution_choices())
    assert institution_for_email("ali@marun.edu.tr") is None


@pytestmark_db
def test_kullanici_olusturulunca_kurumu_epostadan_atanir():
    user = User.objects.create_student("ali@marun.edu.tr", "Ali", "Guclu-Sifre-123")
    assert user.institution.code == "marmara"


@pytestmark_db
def test_kuruma_ait_olmayan_eposta_ile_kullanici_olusturulamaz():
    with pytest.raises(ValueError):
        User.objects.create_student("ali@gmail.com", "Ali", "Guclu-Sifre-123")


# --- Kayıt algoritması -------------------------------------------------------------------


@pytestmark_db
def test_ogrenci_kendi_epostasiyla_ogrenci_olarak_kayit_olur():
    check_registration_email(get_institution("maltepe"), UserRole.STUDENT, "ali@st.edu.tr")


@pytestmark_db
def test_ogretim_uyesi_kendi_epostasiyla_kayit_olur():
    check_registration_email(get_institution("marmara"), UserRole.ADVISOR, "ayse@marmara.edu.tr")


@pytestmark_db
def test_ogrenci_epostasiyla_ogretim_uyesi_kaydi_reddedilir():
    with pytest.raises(RegistrationEmailError) as exc:
        check_registration_email(get_institution("maltepe"), UserRole.ADVISOR, "ali@st.edu.tr")
    assert exc.value.code == "role_mismatch"
    assert "Öğrenci e-postası" in exc.value.message


@pytestmark_db
def test_ogretim_uyesi_epostasiyla_ogrenci_kaydi_reddedilir():
    with pytest.raises(RegistrationEmailError) as exc:
        check_registration_email(get_institution("marmara"), UserRole.STUDENT, "ayse@marmara.edu.tr")
    assert exc.value.code == "role_mismatch"


@pytestmark_db
def test_kuruma_ait_olmayan_eposta_reddedilir_ve_dogru_alan_adi_gosterilir():
    with pytest.raises(RegistrationEmailError) as exc:
        check_registration_email(get_institution("maltepe"), UserRole.STUDENT, "ali@gmail.com")
    assert exc.value.code == "unknown_domain"
    assert "@st.edu.tr" in exc.value.message


@pytestmark_db
def test_baska_kurumun_epostasi_reddedilir():
    with pytest.raises(RegistrationEmailError) as exc:
        check_registration_email(get_institution("maltepe"), UserRole.STUDENT, "ali@marun.edu.tr")
    assert exc.value.code == "other_institution"
    assert "Marmara Üniversitesi" in exc.value.message
