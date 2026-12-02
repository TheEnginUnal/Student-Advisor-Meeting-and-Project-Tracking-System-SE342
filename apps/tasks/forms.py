from django import forms

from apps.common.enums import FeedbackDecision
from apps.tasks.services import ALLOWED_EXTENSIONS, MAX_UPLOAD_MB


class SubmissionForm(forms.Form):
    file = forms.FileField(
        label="Dosya",
        help_text=f"En fazla {MAX_UPLOAD_MB} MB · " + ", ".join(e.lstrip(".") for e in ALLOWED_EXTENSIONS),
        widget=forms.ClearableFileInput(attrs={"accept": ",".join(ALLOWED_EXTENSIONS)}),
    )
    note = forms.CharField(
        label="Bu sürümde neler değişti? (isteğe bağlı)",
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )


class ReviewForm(forms.Form):
    decision = forms.ChoiceField(
        label="Karar",
        choices=FeedbackDecision.choices,
        widget=forms.RadioSelect,
        initial=FeedbackDecision.REVISION_REQUESTED,
    )
    comment = forms.CharField(
        label="Yorum",
        required=False,
        widget=forms.Textarea(attrs={"rows": 4, "placeholder": "Öğrencinin görmesini istediğiniz geri bildirim"}),
    )
    is_final = forms.BooleanField(
        label="Son değerlendirme (grup bundan sonra yeni sürüm yükleyemez)",
        required=False,
    )
