from apps.accounts.institutions import DEFAULT_THEME


def institution_theme(request):
    """Giriş yapmış kullanıcının kurumunu ve kuruma özel renkleri şablonlara verir."""
    institution = None
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        institution = user.institution
    return {
        "current_institution": institution,
        "theme": institution.theme if institution else DEFAULT_THEME,
    }
