"""
Proje teslimleri ve değerlendirmeleri (OGVPTSS-47, OGVPTSS-48).

Öğrenci: "Projem" sayfasında yönergeyi görür, dosya yükler, sürüm geçmişini ve
değerlendirmeleri izler.
Öğretim üyesi: grubun teslimlerini görür ve değerlendirir; "Teslimler" sayfasında
değerlendirme bekleyenleri toplu görür.
Dosyalar herkese açık media adresinden değil, yetki kontrolü yapan indirme adresinden verilir.
"""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Prefetch
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import TemplateView

from apps.accounts.permissions import AdvisorRequiredMixin, StudentRequiredMixin
from apps.projects import services as group_services
from apps.projects.models import Project, ProjectGroup
from apps.tasks import services
from apps.tasks.forms import ReviewForm, SubmissionForm
from apps.tasks.models import Feedback, Submission


def submissions_with_feedback(group):
    return group.submissions.select_related("uploaded_by").prefetch_related(
        Prefetch("feedback", queryset=Feedback.objects.select_related("advisor").order_by("reviewed_at"))
    ).order_by("-version_no")


# --- Öğrenci ---------------------------------------------------------------------------


def _member_group_or_404(user, group_id):
    group = group_services.get_member_group(user, group_id)
    if group is None:
        raise Http404("Grup bulunamadı.")
    return group


class StudentProjectListView(StudentRequiredMixin, TemplateView):
    """Projelerim: öğrencinin projesi atanmış tüm grupları ve teslim durumları."""

    template_name = "tasks/student_projects.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        groups = list(
            group_services.groups_of(self.request.user)
            .filter(project__isnull=False)
            .select_related("project", "advisor")
        )
        for g in groups:
            g.latest = services.latest_submission(g)
            g.latest_feedback = g.latest.feedback.order_by("-reviewed_at").first() if g.latest else None
            g.closed = g.submissions_closed
        ctx["groups"] = groups
        ctx["groups_without_project"] = group_services.groups_of(self.request.user).filter(project__isnull=True).count()
        return ctx


class StudentProjectView(StudentRequiredMixin, TemplateView):
    """Bir grubun proje sayfası: yönerge, yükleme, sürüm geçmişi ve değerlendirmeler."""

    template_name = "tasks/student_project.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        group = _member_group_or_404(self.request.user, self.kwargs["group_id"])
        ctx["group"] = group
        if group.project_id:
            ctx["project"] = group.project
            ctx["submissions"] = submissions_with_feedback(group)
            ctx["final_feedback"] = group.final_feedback
            ctx["form"] = kwargs.get("form") or SubmissionForm()
        return ctx


class SubmitView(StudentRequiredMixin, View):
    def post(self, request, group_id):
        group = _member_group_or_404(request.user, group_id)
        form = SubmissionForm(request.POST, request.FILES)
        if not form.is_valid():
            messages.error(request, "Yüklenecek bir dosya seçin.")
            return redirect("tasks:student_project", group_id=group.pk)
        try:
            sub = services.submit(group, request.user, form.cleaned_data["file"], form.cleaned_data["note"])
        except services.SubmissionRuleError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, f"v{sub.version_no} yüklendi; öğretim üyesinin değerlendirmesi bekleniyor.")
        return redirect("tasks:student_project", group_id=group.pk)


# --- Dosya indirme (yetki kontrollü) ----------------------------------------------------


class SubmissionDownloadView(LoginRequiredMixin, View):
    def get(self, request, pk):
        sub = get_object_or_404(Submission.objects.select_related("group"), pk=pk)
        if not services.can_view_group_files(request.user, sub.group):
            raise Http404("Dosya bulunamadı.")
        try:
            handle = sub.file.open("rb")
        except FileNotFoundError as exc:
            raise Http404("Dosya sunucuda bulunamadı.") from exc
        return FileResponse(handle, as_attachment=True, filename=sub.file_name)


# --- Öğretim üyesi ---------------------------------------------------------------------


class AdvisorInboxView(AdvisorRequiredMixin, TemplateView):
    """
    Teslimler, proje bazlı: her projenin altında o projeye atanmış gruplar, son sürümleri
    ve değerlendirme durumları. Değerlendirme bekleyen grup sayısı projenin başlığında görünür.
    """

    template_name = "tasks/advisor_inbox.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        projects = list(
            Project.objects.filter(advisor=self.request.user)
            .prefetch_related(
                Prefetch("groups", queryset=ProjectGroup.objects.prefetch_related("members__student").order_by("name"))
            )
            .order_by("-created_at")
        )
        waiting_total = 0
        for project in projects:
            rows = []
            for group in project.groups.all():
                latest = services.latest_submission(group)
                feedback = latest.feedback.order_by("-reviewed_at").first() if latest else None
                closed = group.submissions_closed
                waiting = bool(latest and feedback is None and not closed)
                rows.append({"group": group, "latest": latest, "feedback": feedback, "closed": closed, "waiting": waiting})
            # Değerlendirme bekleyenler üstte
            rows.sort(key=lambda r: (not r["waiting"], r["group"].name))
            project.rows = rows
            project.waiting_count = sum(r["waiting"] for r in rows)
            waiting_total += project.waiting_count
        ctx["projects"] = projects
        ctx["waiting_total"] = waiting_total
        return ctx


class GroupSubmissionsView(AdvisorRequiredMixin, TemplateView):
    """Bir grubun tüm teslim sürümleri, değerlendirmeleri ve değerlendirme formu."""

    template_name = "tasks/advisor_group_submissions.html"

    def get_group(self):
        # Başka öğretim üyesinin grubu 404 döner.
        return get_object_or_404(
            ProjectGroup.objects.select_related("project"), pk=self.kwargs["group_id"], advisor=self.request.user
        )

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        group = self.get_group()
        submissions = list(submissions_with_feedback(group))
        ctx.update(
            group=group,
            members=group.members.select_related("student"),
            submissions=submissions,
            latest=submissions[0] if submissions else None,
            final_feedback=group.final_feedback,
            form=kwargs.get("form") or ReviewForm(),
        )
        return ctx

    def post(self, request, group_id):
        group = self.get_group()
        form = ReviewForm(request.POST)
        sub = group.submissions.filter(pk=request.POST.get("submission_id")).first()
        if sub is None:
            messages.error(request, "Değerlendirilecek teslimi seçin.")
        elif form.is_valid():
            try:
                fb = services.review(
                    request.user,
                    sub,
                    form.cleaned_data["decision"],
                    form.cleaned_data["comment"],
                    form.cleaned_data["is_final"],
                )
            except services.SubmissionRuleError as exc:
                messages.error(request, str(exc))
                return self.render_to_response(self.get_context_data(form=form))
            text = f"v{sub.version_no} değerlendirildi: {fb.get_decision_display()}."
            if fb.is_final:
                text += " Son değerlendirme verildi; grubun teslim süreci kapandı."
            messages.success(request, text)
        else:
            messages.error(request, "Bir karar seçin.")
        return redirect("tasks:group_submissions", group_id=group.pk)
