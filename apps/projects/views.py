"""
Grup, davet ve proje sayfaları (OGVPTSS-42, OGVPTSS-43).

Öğrenci: Gruplarım (liste + grup sayfası), Gönderilen davetler, Gelen davetler,
Proje havuzu (istek gönderme).
Öğretim üyesi: Projelerim (oluştur/düzenle, grupları doğrudan ata), Proje istekleri
(toplu onay/ret), Gruplarım.

Kurallar apps/projects/services.py içindedir; view'lar yalnızca çağırır ve sonucu gösterir.
"""

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView

from apps.accounts.permissions import AdvisorRequiredMixin, StudentRequiredMixin
from apps.common.enums import InvitationStatus, ProjectRequestStatus
from apps.projects import services
from apps.projects.forms import GroupCreateForm, InviteForm, ProjectForm, ProjectRequestForm
from apps.projects.models import MAX_GROUP_MEMBERS, GroupInvitation, Project, ProjectGroup, ProjectRequest
from apps.tasks.models import Feedback


def _run(request, func, *args, success=None, **kwargs):
    """Servis fonksiyonunu çalıştırır; kural hatasını kullanıcıya mesaj olarak gösterir."""
    try:
        result = func(*args, **kwargs)
    except services.GroupRuleError as exc:
        messages.error(request, str(exc))
        return None, False
    if success:
        messages.success(request, success)
    return result, True


# =====================================================================================
# Öğrenci
# =====================================================================================


class MemberGroupMixin(StudentRequiredMixin):
    """URL'deki grubu, öğrencinin üyesi olduğu gruplar arasından getirir (değilse 404)."""

    def get_group(self):
        group = services.get_member_group(self.request.user, self.kwargs["group_id"])
        if group is None:
            raise Http404("Grup bulunamadı.")
        return group


class MyGroupsView(StudentRequiredMixin, TemplateView):
    """Gruplarım: öğrencinin tüm grupları ve yeni grup kurma."""

    template_name = "projects/my_groups.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        ctx["groups"] = services.groups_of(user).prefetch_related("members__student")
        ctx["create_form"] = GroupCreateForm()
        ctx["max_members"] = MAX_GROUP_MEMBERS
        ctx["incoming_count"] = user.received_invitations.filter(status=InvitationStatus.PENDING).count()
        return ctx


class GroupDetailView(MemberGroupMixin, TemplateView):
    """Grup sayfası: üyeler, davet gönderme, projesi, son teslim durumu, ayrılma."""

    template_name = "projects/group_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        group = self.get_group()
        pending_invitations = list(
            group.invitations.filter(status=InvitationStatus.PENDING).select_related("invitee")
        )
        ctx.update(
            group=group,
            max_members=MAX_GROUP_MEMBERS,
            members=group.members.select_related("student"),
            pending_invitations=pending_invitations,
            can_invite=group.members.count() + len(pending_invitations) < MAX_GROUP_MEMBERS,
            invite_form=InviteForm(),
            pending_requests=group.project_requests.filter(status=ProjectRequestStatus.PENDING).select_related(
                "project__advisor"
            ),
            latest_submission=group.submissions.prefetch_related(
                Prefetch("feedback", queryset=Feedback.objects.order_by("reviewed_at"))
            )
            .order_by("-version_no")
            .first(),
        )
        return ctx


class GroupCreateView(StudentRequiredMixin, View):
    def post(self, request):
        form = GroupCreateForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Geçerli bir grup adı girin.")
            return redirect("projects:my_groups")
        group, ok = _run(request, services.create_group, request.user, form.cleaned_data["name"], success="Grubunuz oluşturuldu.")
        return redirect("projects:group_detail", group_id=group.pk) if ok else redirect("projects:my_groups")


class InviteView(MemberGroupMixin, View):
    def post(self, request, group_id):
        group = self.get_group()
        form = InviteForm(request.POST)
        if form.is_valid():
            _run(request, services.invite_student, group, request.user, form.cleaned_data["email"], success="Davet gönderildi.")
        else:
            messages.error(request, "Geçerli bir e-posta adresi girin.")
        return redirect("projects:group_detail", group_id=group.pk)


class LeaveGroupView(MemberGroupMixin, View):
    def post(self, request, group_id):
        group = self.get_group()
        _, ok = _run(request, services.leave_group, request.user, group, success=f"{group.name} grubundan ayrıldınız.")
        return redirect("projects:my_groups") if ok else redirect("projects:group_detail", group_id=group.pk)


class SentInvitationsView(StudentRequiredMixin, ListView):
    """Üyesi olduğum grupların gönderdiği davetler ve durumları."""

    template_name = "projects/sent_invitations.html"
    context_object_name = "invitations"

    def get_queryset(self):
        return GroupInvitation.objects.filter(group__members__student=self.request.user).select_related(
            "group", "invitee", "invited_by"
        )

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["has_groups"] = services.groups_of(self.request.user).exists()
        return ctx


class IncomingInvitationsView(StudentRequiredMixin, ListView):
    template_name = "projects/incoming_invitations.html"
    context_object_name = "invitations"

    def get_queryset(self):
        return self.request.user.received_invitations.select_related("group", "invited_by").annotate(
            member_count=Count("group__members")
        )


class InvitationActionView(StudentRequiredMixin, View):
    ACTIONS = {
        "kabul": (services.accept_invitation, "Davet kabul edildi; artık bu gruptasınız."),
        "ret": (services.reject_invitation, "Davet reddedildi."),
        "iptal": (services.cancel_invitation, "Davet iptal edildi."),
    }

    def post(self, request, pk, action):
        if action not in self.ACTIONS:
            return redirect("projects:my_groups")
        func, success = self.ACTIONS[action]
        invitation = get_object_or_404(GroupInvitation, pk=pk)
        _, ok = _run(request, func, invitation, request.user, success=success)
        if action == "kabul" and ok:
            return redirect("projects:group_detail", group_id=invitation.group_id)
        if action == "iptal":
            return redirect("projects:sent_invitations")
        return redirect("projects:incoming_invitations")


class StudentProjectListView(StudentRequiredMixin, TemplateView):
    """Proje havuzu: kurumdaki açık projeler; projesi olmayan gruplarımdan biriyle istek."""

    template_name = "projects/student_projects.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        groups = list(services.groups_of(user))
        free_groups = [g for g in groups if not g.project_id]
        projects = services.open_projects_for(user).annotate(assigned=Count("groups", distinct=True))
        pending = {}
        for r in ProjectRequest.objects.filter(group__in=free_groups, status=ProjectRequestStatus.PENDING):
            pending.setdefault(r.project_id, set()).add(r.group_id)
        for p in projects:
            p.requestable_groups = [g for g in free_groups if g.pk not in pending.get(p.pk, set())]
            p.pending_group_names = [g.name for g in free_groups if g.pk in pending.get(p.pk, set())]
        ctx.update(
            groups=groups,
            free_groups=free_groups,
            projects=projects,
            request_form=ProjectRequestForm(),
            my_requests=ProjectRequest.objects.filter(group__in=groups).select_related("project__advisor", "group"),
        )
        return ctx


class ProjectRequestCreateView(StudentRequiredMixin, View):
    def post(self, request, pk):
        project = get_object_or_404(Project, pk=pk)
        group = services.get_member_group(request.user, request.POST.get("group_id"))
        if group is None:
            messages.error(request, "İstek gönderecek grubu seçin.")
            return redirect("projects:student_projects")
        form = ProjectRequestForm(request.POST)
        message = form.cleaned_data["message"] if form.is_valid() else ""
        _run(
            request,
            services.request_project,
            group,
            request.user,
            project,
            message,
            success=f"{group.name} grubu adına istek gönderildi.",
        )
        return redirect("projects:student_projects")


class ProjectRequestCancelView(StudentRequiredMixin, View):
    def post(self, request, pk):
        project_request = get_object_or_404(ProjectRequest, pk=pk)
        _run(request, services.cancel_project_request, project_request, request.user, success="İstek iptal edildi.")
        return redirect("projects:student_projects")


# =====================================================================================
# Öğretim üyesi
# =====================================================================================


class AdvisorProjectListView(AdvisorRequiredMixin, ListView):
    template_name = "projects/advisor_projects.html"
    context_object_name = "projects"

    def get_queryset(self):
        return self.request.user.projects.annotate(
            assigned=Count("groups", distinct=True),
            pending=Count("requests", filter=Q(requests__status=ProjectRequestStatus.PENDING), distinct=True),
        )


class ProjectFormMixin:
    """Proje formu + doğrudan grup ataması (seçilen gruplar projeye atanır)."""

    form_class = ProjectForm
    template_name = "projects/project_form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        project = getattr(self, "object", None)
        kwargs["group_queryset"] = services.assignable_groups(self.request.user, project)
        return kwargs

    def form_valid(self, form):
        try:
            with transaction.atomic():
                form.instance.advisor = self.request.user
                self.object = form.save()
                added, removed = services.assign_groups(
                    self.request.user, self.object, form.cleaned_data.get("groups") or []
                )
        except services.GroupRuleError as exc:
            form.add_error("groups", str(exc))
            return self.form_invalid(form)
        text = self.success_text
        if added:
            text += f" {added} grup projeye atandı."
        if removed:
            text += f" {removed} grup projeden çıkarıldı."
        messages.success(self.request, text)
        return redirect(self.get_success_url())

    def get_success_url(self):
        return reverse("projects:advisor_project_detail", args=[self.object.pk])


class ProjectCreateView(AdvisorRequiredMixin, ProjectFormMixin, CreateView):
    model = Project
    success_text = "Proje oluşturuldu."


class AdvisorOwnedProjectMixin(AdvisorRequiredMixin):
    """Öğretim üyesi yalnızca kendi projelerini görür/düzenler (başkasınınki 404)."""

    def get_queryset(self):
        return Project.objects.filter(advisor=self.request.user)


class ProjectUpdateView(AdvisorOwnedProjectMixin, ProjectFormMixin, UpdateView):
    success_text = "Proje güncellendi."


class AdvisorProjectDetailView(AdvisorOwnedProjectMixin, DetailView):
    template_name = "projects/advisor_project_detail.html"
    context_object_name = "project"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        project = self.object
        ctx["assigned_groups"] = project.groups.prefetch_related("members__student")
        ctx["pending_requests"] = project.requests.filter(status=ProjectRequestStatus.PENDING).select_related(
            "group", "requested_by"
        ).prefetch_related("group__members__student")
        ctx["closed_requests"] = project.requests.exclude(status=ProjectRequestStatus.PENDING).select_related("group")
        ctx["request_scope"] = f"proje-{project.pk}"  # "Tümünü onayla" yalnızca bu projenin istekleri
        return ctx


class AdvisorRequestListView(AdvisorRequiredMixin, ListView):
    """Tüm projelerime gelen bekleyen istekler (toplu onay/ret)."""

    template_name = "projects/advisor_requests.html"
    context_object_name = "pending_requests"

    def get_queryset(self):
        return (
            ProjectRequest.objects.filter(project__advisor=self.request.user, status=ProjectRequestStatus.PENDING)
            .select_related("project", "group", "requested_by")
            .prefetch_related("group__members__student")
            .order_by("project__title", "created_at")
        )


class RequestDecisionView(AdvisorRequiredMixin, View):
    """
    Toplu karar: seçilenleri onayla / seçilenleri reddet / tümünü onayla.
    Formdan gelen `scope` = "proje-<id>" ise "tümü" yalnızca o projenin istekleridir.
    """

    def post(self, request):
        action = request.POST.get("action")
        scope = request.POST.get("scope", "")
        pending = ProjectRequest.objects.filter(project__advisor=request.user, status=ProjectRequestStatus.PENDING)
        if scope.startswith("proje-"):
            pending = pending.filter(project_id=scope.removeprefix("proje-"))

        if action == "approve_all":
            ids = list(pending.values_list("pk", flat=True))
        else:
            ids = [int(i) for i in request.POST.getlist("request_ids") if i.isdigit()]
            ids = list(pending.filter(pk__in=ids).values_list("pk", flat=True))

        if not ids:
            messages.error(request, "İşlem yapılacak istek seçmediniz.")
        elif action in ("approve", "approve_all"):
            approved, skipped = services.approve_requests(request.user, ids)
            if approved:
                messages.success(request, f"{approved} istek onaylandı; gruplar projeye atandı.")
            for reason in skipped:
                messages.warning(request, f"Atlandı — {reason}")
        elif action == "reject":
            count = services.reject_requests(request.user, ids, request.POST.get("note", ""))
            messages.info(request, f"{count} istek reddedildi.")

        return redirect(request.POST.get("next") or "projects:advisor_requests")


class AdvisorGroupListView(AdvisorRequiredMixin, ListView):
    template_name = "projects/advisor_groups.html"
    context_object_name = "groups"

    def get_queryset(self):
        return (
            ProjectGroup.objects.filter(advisor=self.request.user)
            .select_related("project")
            .prefetch_related("members__student")
            .order_by("project__title", "name")
        )
