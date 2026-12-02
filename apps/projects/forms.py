from django import forms

from apps.projects.models import Project, ProjectGroup


class GroupCreateForm(forms.Form):
    name = forms.CharField(label="Grup adı", max_length=150)


class InviteForm(forms.Form):
    email = forms.EmailField(
        label="Davet edilecek öğrencinin e-postası",
        widget=forms.EmailInput(attrs={"placeholder": "ornek@st.edu.tr"}),
    )


class ProjectRequestForm(forms.Form):
    message = forms.CharField(
        label="Öğretim üyesine mesajınız (isteğe bağlı)",
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = [
            "title",
            "description",
            "submission_guidelines",
            "max_groups",
            "status",
            "started_at",
            "completed_at",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 5}),
            "submission_guidelines": forms.Textarea(
                attrs={
                    "rows": 6,
                    "placeholder": "Ör. Rapor PDF olarak yüklenmeli; kaynak kod ZIP içinde; dosya adı GrupAdi_Rapor_vX.pdf …",
                }
            ),
            "started_at": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "completed_at": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }
        help_texts = {
            "max_groups": "Bu projenin en fazla kaç gruba atanabileceği.",
            "status": "Önerildi ve Devam ediyor durumundaki projeler öğrencilere görünür ve istek alır.",
        }

    # Doğrudan atama: öğretim üyesi kurumundaki projesiz grupları seçer.
    groups = forms.ModelMultipleChoiceField(
        label="Projeye atanacak gruplar",
        queryset=ProjectGroup.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Seçtiğiniz gruplar istek göndermeden projeye atanır ve danışmanları siz olursunuz. "
        "Seçimi kaldırılan grup projeden çıkarılır (teslim yapmış grup çıkarılamaz).",
    )

    def __init__(self, *args, group_queryset=None, **kwargs):
        super().__init__(*args, **kwargs)
        if group_queryset is not None:
            self.fields["groups"].queryset = group_queryset
        if self.instance.pk:
            self.fields["groups"].initial = list(self.instance.groups.values_list("pk", flat=True))
        self.fields["groups"].label_from_instance = self._group_label

    @staticmethod
    def _group_label(group):
        names = ", ".join(m.student.full_name for m in group.members.all())
        return f"{group.name} — {names}" if names else group.name

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("started_at"), cleaned.get("completed_at")
        if start and end and end < start:
            self.add_error("completed_at", "Bitiş tarihi başlangıçtan önce olamaz.")
        max_groups = cleaned.get("max_groups")
        selected = cleaned.get("groups") or []
        if max_groups is not None and max_groups < 1:
            self.add_error("max_groups", "Kontenjan en az 1 olmalıdır.")
        elif max_groups is not None and len(selected) > max_groups:
            self.add_error(
                "groups",
                f"Kontenjan {max_groups} grup; {len(selected)} grup seçtiniz. Kontenjanı artırın ya da daha az grup seçin.",
            )
        return cleaned
