"""
Kurum ve e-posta → rol algoritmasının birim testleri (veritabanı kullanmaz).
"""

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.accounts.institutions import (
    DomainEmailPolicy,
    EmailRolePolicy,
    Institution,
    InvalidEmailError,
    RegistrationEmailError,
    _build_registry,
    check_registration_email,
    extract_domain,
    get_institution,
    institution_for_email,
)
from apps.common.enums import UserRole

MALTEPE = get_institution("maltepe")
OTHER = Institution(
    code="ornek",
    name="Örnek Üniversitesi",
    email_policy=DomainEmailPolicy(student_domains=("ogr.ornek.edu.tr",), advisor_domains=("ornek.edu.tr",)),
)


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


# --- Arayüz ve politika -----------------------------------------------------------------


def test_arayuz_dogrudan_kullanilamaz():
    with pytest.raises(TypeError):
        EmailRolePolicy()


def test_politika_rolu_alan_adindan_bulur():
    policy = MALTEPE.email_policy
    assert policy.role_for_email("ali@st.edu.tr") == UserRole.STUDENT
    assert policy.role_for_email("ayse@edu.tr") == UserRole.ADVISOR
    assert policy.role_for_email("ali@gmail.com") is None


def test_alt_alan_adi_ust_alan_adiyla_eslesmez():
    # "edu.tr" tanımı "cs.edu.tr" adresini kapsamaz (tam eşleşme).
    assert MALTEPE.email_policy.role_for_email("ali@cs.edu.tr") is None


def test_ayni_alan_adi_iki_role_tanimlanamaz():
    with pytest.raises(ImproperlyConfigured):
        DomainEmailPolicy(student_domains=("x.edu.tr",), advisor_domains=("x.edu.tr",))


def test_ayni_alan_adi_iki_kuruma_tanimlanamaz():
    clone = Institution(code="kopya", name="Kopya", email_policy=MALTEPE.email_policy)
    with pytest.raises(ImproperlyConfigured):
        _build_registry([MALTEPE, clone])


def test_kurum_eposta_alan_adindan_bulunur():
    assert institution_for_email("ali@st.edu.tr") == MALTEPE
    assert institution_for_email("ali@gmail.com") is None
    assert institution_for_email("bozuk-adres") is None


# --- Kayıt algoritması ------------------------------------------------------------------


def test_ogrenci_kendi_epostasiyla_ogrenci_olarak_kayit_olur():
    check_registration_email(MALTEPE, UserRole.STUDENT, "ali@st.edu.tr")


def test_ogretim_uyesi_kendi_epostasiyla_kayit_olur():
    check_registration_email(MALTEPE, UserRole.ADVISOR, "ayse@edu.tr")


def test_ogrenci_epostasiyla_ogretim_uyesi_kaydi_reddedilir():
    with pytest.raises(RegistrationEmailError) as exc:
        check_registration_email(MALTEPE, UserRole.ADVISOR, "ali@st.edu.tr")
    assert exc.value.code == "role_mismatch"
    assert "Öğrenci e-postası" in exc.value.message


def test_ogretim_uyesi_epostasiyla_ogrenci_kaydi_reddedilir():
    with pytest.raises(RegistrationEmailError) as exc:
        check_registration_email(MALTEPE, UserRole.STUDENT, "ayse@edu.tr")
    assert exc.value.code == "role_mismatch"


def test_kuruma_ait_olmayan_eposta_reddedilir_ve_dogru_alan_adi_gosterilir():
    with pytest.raises(RegistrationEmailError) as exc:
        check_registration_email(MALTEPE, UserRole.STUDENT, "ali@gmail.com")
    assert exc.value.code == "unknown_domain"
    assert "@st.edu.tr" in exc.value.message


def test_baska_kurumun_epostasi_reddedilir(monkeypatch):
    import apps.accounts.institutions as inst

    monkeypatch.setattr(inst, "INSTITUTIONS", (MALTEPE, OTHER))
    with pytest.raises(RegistrationEmailError) as exc:
        check_registration_email(MALTEPE, UserRole.STUDENT, "ali@ogr.ornek.edu.tr")
    assert exc.value.code == "other_institution"
    assert "Örnek Üniversitesi" in exc.value.message
