"""
Grup, davet ve proje isteği iş kuralları (FR-02, FR-08).

Sayfalar (views) yalnızca bu fonksiyonları çağırır; kurallar tek yerde durur ve doğrudan
test edilir. Kural ihlalinde GroupRuleError fırlatılır, mesajı kullanıcıya gösterilir.

Kurallar:
- Öğrenci birden fazla grupta olabilir (her proje için ayrı grup); her grubun tek projesi
  vardır ve grupta en fazla MAX_GROUP_MEMBERS öğrenci bulunur.
- Davet yalnızca aynı kurumdaki, grubun üyesi olmayan öğrenciye gönderilir; grup dolunca
  grubun bekleyen davetleri iptal edilir.
- Projesi atanmış gruptan ayrılınamaz; son üye ayrılırsa grup silinir.
- Grup, kendi kurumundaki açık projelere istek gönderir; projesi olan grup istek gönderemez.
- Öğretim üyesi yalnızca kendi projesine gelen istekleri onaylar/reddeder. Onaylanınca grubun
  projesi ve danışmanı atanır, grubun diğer bekleyen istekleri iptal edilir; proje kontenjanı
  dolunca projeye gelen bekleyen istekler reddedilir.
- Öğretim üyesi kurumundaki projesiz grupları istek beklemeden doğrudan projesine atayabilir
  (assign_groups).
"""

from __future__ import annotations

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.common.enums import InvitationStatus, ProjectRequestStatus, UserRole
from apps.projects.models import (
    MAX_GROUP_MEMBERS,
    GroupInvitation,
    GroupMember,
    Project,
    ProjectGroup,
    ProjectRequest,
)


class GroupRuleError(Exception):
    """Bir iş kuralı ihlal edildi; mesaj kullanıcıya gösterilebilir."""


# --- Yardımcılar -----------------------------------------------------------------------


def groups_of(student: User):
    """Öğrencinin üyesi olduğu gruplar (en yeni üstte)."""
    return (
        ProjectGroup.objects.filter(members__student=student)
        .select_related("project", "advisor")
        .order_by("-created_at")
    )


def get_member_group(student: User, group_id) -> ProjectGroup | None:
    """Öğrencinin üyesi olduğu belirli grup; üyesi değilse None."""
    return groups_of(student).filter(pk=group_id).first()


def _require_student(user: User):
    if user.role != UserRole.STUDENT:
        raise GroupRuleError("Bu işlemi yalnızca öğrenciler yapabilir.")


def _require_member(group: ProjectGroup, user: User):
    if not group.members.filter(student=user).exists():
        raise GroupRuleError("Bu grubun üyesi değilsiniz.")


def _cancel_pending_invitations_if_full(group: ProjectGroup):
    if group.members.count() >= MAX_GROUP_MEMBERS:
        group.invitations.filter(status=InvitationStatus.PENDING).update(
            status=InvitationStatus.CANCELLED, responded_at=timezone.now()
        )


# --- Grup ------------------------------------------------------------------------------


@transaction.atomic
def create_group(student: User, name: str) -> ProjectGroup:
    _require_student(student)
    name = (name or "").strip()
    if not name:
        raise GroupRuleError("Grup adı boş olamaz.")
    group = ProjectGroup.objects.create(name=name, created_by=student)
    GroupMember.objects.create(group=group, student=student)
    return group


@transaction.atomic
def leave_group(student: User, group: ProjectGroup) -> None:
    _require_member(group, student)
    if group.project_id:
        raise GroupRuleError("Projesi atanmış gruptan ayrılamazsınız.")
    group.members.filter(student=student).delete()
    if not group.members.exists():
        group.delete()  # davetler ve proje istekleri de silinir


# --- Davetler --------------------------------------------------------------------------


@transaction.atomic
def invite_student(group: ProjectGroup, inviter: User, email: str) -> GroupInvitation:
    _require_member(group, inviter)
    email = (email or "").strip().lower()
    invitee = User.objects.filter(email__iexact=email, is_active=True).first()
    if invitee is None:
        raise GroupRuleError("Bu e-posta adresiyle kayıtlı bir öğrenci bulunamadı.")
    if invitee == inviter:
        raise GroupRuleError("Kendinizi davet edemezsiniz.")
    if invitee.role != UserRole.STUDENT:
        raise GroupRuleError("Gruba yalnızca öğrenciler davet edilebilir.")
    if invitee.institution_id != inviter.institution_id:
        raise GroupRuleError("Yalnızca kendi kurumunuzdaki öğrencileri davet edebilirsiniz.")
    if group.members.filter(student=invitee).exists():
        raise GroupRuleError(f"{invitee.full_name} zaten bu grubun üyesi.")

    pending = group.invitations.filter(status=InvitationStatus.PENDING)
    if pending.filter(invitee=invitee).exists():
        raise GroupRuleError(f"{invitee.full_name} kullanıcısına zaten bekleyen bir davetiniz var.")
    if group.members.count() + pending.count() >= MAX_GROUP_MEMBERS:
        raise GroupRuleError(
            f"Grupta en fazla {MAX_GROUP_MEMBERS} öğrenci olabilir; bekleyen davetlerle birlikte grup dolu."
        )
    return GroupInvitation.objects.create(group=group, invited_by=inviter, invitee=invitee)


@transaction.atomic
def accept_invitation(invitation: GroupInvitation, user: User) -> ProjectGroup:
    invitation = GroupInvitation.objects.select_for_update().get(pk=invitation.pk)
    if invitation.invitee_id != user.pk:
        raise GroupRuleError("Bu davet size ait değil.")
    if not invitation.is_pending:
        raise GroupRuleError("Bu davet artık geçerli değil.")
    group = ProjectGroup.objects.select_for_update().get(pk=invitation.group_id)
    if group.members.count() >= MAX_GROUP_MEMBERS:
        raise GroupRuleError("Grup dolu.")

    try:
        with transaction.atomic():
            GroupMember.objects.create(group=group, student=user)
    except IntegrityError as exc:
        raise GroupRuleError("Zaten bu grubun üyesisiniz.") from exc

    invitation.status = InvitationStatus.ACCEPTED
    invitation.responded_at = timezone.now()
    invitation.save(update_fields=["status", "responded_at"])
    _cancel_pending_invitations_if_full(group)
    return group


def _close_invitation(invitation: GroupInvitation, status: InvitationStatus):
    invitation.status = status
    invitation.responded_at = timezone.now()
    invitation.save(update_fields=["status", "responded_at"])


@transaction.atomic
def reject_invitation(invitation: GroupInvitation, user: User) -> None:
    if invitation.invitee_id != user.pk:
        raise GroupRuleError("Bu davet size ait değil.")
    if not invitation.is_pending:
        raise GroupRuleError("Bu davet artık geçerli değil.")
    _close_invitation(invitation, InvitationStatus.REJECTED)


@transaction.atomic
def cancel_invitation(invitation: GroupInvitation, user: User) -> None:
    _require_member(invitation.group, user)
    if not invitation.is_pending:
        raise GroupRuleError("Yalnızca bekleyen davetler iptal edilebilir.")
    _close_invitation(invitation, InvitationStatus.CANCELLED)


# --- Proje istekleri (öğrenci) ---------------------------------------------------------


def open_projects_for(student: User):
    """Öğrencinin kurumundaki, istek alan projeler."""
    from apps.projects.models import OPEN_PROJECT_STATUSES

    return (
        Project.objects.select_related("advisor")
        .filter(advisor__institution_id=student.institution_id, status__in=OPEN_PROJECT_STATUSES)
        .order_by("-created_at")
    )


@transaction.atomic
def request_project(group: ProjectGroup, user: User, project: Project, message: str = "") -> ProjectRequest:
    _require_member(group, user)
    if group.project_id:
        raise GroupRuleError("Grubunuza zaten bir proje atanmış.")
    if project.advisor.institution_id != user.institution_id:
        raise GroupRuleError("Yalnızca kendi kurumunuzdaki projelere istek gönderebilirsiniz.")
    if not project.is_open_for_requests:
        raise GroupRuleError("Bu proje şu an istek kabul etmiyor.")
    if group.project_requests.filter(project=project, status=ProjectRequestStatus.PENDING).exists():
        raise GroupRuleError("Bu projeye zaten bekleyen bir isteğiniz var.")
    return ProjectRequest.objects.create(
        project=project, group=group, requested_by=user, message=(message or "").strip() or None
    )


@transaction.atomic
def cancel_project_request(project_request: ProjectRequest, user: User) -> None:
    _require_member(project_request.group, user)
    if not project_request.is_pending:
        raise GroupRuleError("Yalnızca bekleyen istekler iptal edilebilir.")
    project_request.status = ProjectRequestStatus.CANCELLED
    project_request.decided_at = timezone.now()
    project_request.save(update_fields=["status", "decided_at"])


# --- Proje istekleri (öğretim üyesi) ---------------------------------------------------


def _require_owner(project: Project, advisor: User):
    if project.advisor_id != advisor.pk:
        raise GroupRuleError("Bu proje size ait değil.")


@transaction.atomic
def approve_requests(advisor: User, request_ids) -> tuple[int, list[str]]:
    """
    Seçilen istekleri onaylar (toplu işlem). Kontenjanı dolan projeye ait istekler atlanır.

    Döner: (onaylanan sayısı, atlanan isteklerin açıklamaları)
    """
    approved, skipped = 0, []
    request_ids = list(request_ids)
    requests = (
        ProjectRequest.objects.select_related("project", "group")
        .filter(pk__in=list(request_ids), project__advisor=advisor)
        .order_by("created_at")
    )
    now = timezone.now()
    for req in requests:
        project = Project.objects.select_for_update().get(pk=req.project_id)
        group = ProjectGroup.objects.select_for_update().get(pk=req.group_id)
        # Aynı toplu işlemde önceki onaylar bu isteğin durumunu değiştirmiş olabilir.
        req.refresh_from_db(fields=["status"])
        if req.status != ProjectRequestStatus.PENDING:
            if req.status == ProjectRequestStatus.REJECTED:
                skipped.append(f"{group.name}: “{project.title}” projesinin kontenjanı doldu.")
            elif req.status == ProjectRequestStatus.CANCELLED:
                skipped.append(f"{group.name}: gruba bu işlemde başka bir proje atandı.")
            continue
        if group.project_id:
            skipped.append(f"{group.name}: gruba zaten bir proje atanmış.")
            continue
        if project.remaining_slots <= 0:
            skipped.append(f"{group.name}: “{project.title}” projesinin kontenjanı dolu.")
            continue

        _attach(group, project, now)
        approved += 1
    return approved, skipped


def _attach(group: ProjectGroup, project: Project, now) -> None:
    """
    Grubu projeye bağlar; projenin öğretim üyesi grubun danışmanı olur.
    Grubun bu projeye bekleyen isteği onaylanır, diğer bekleyen istekleri iptal edilir;
    kontenjan dolduysa projeye gelen bekleyen istekler reddedilir.
    """
    group.project = project
    group.advisor_id = project.advisor_id
    group.save(update_fields=["project", "advisor"])

    pending = group.project_requests.filter(status=ProjectRequestStatus.PENDING)
    pending.filter(project=project).update(status=ProjectRequestStatus.APPROVED, decided_at=now)
    pending.exclude(project=project).update(status=ProjectRequestStatus.CANCELLED, decided_at=now)

    if project.remaining_slots <= 0:
        project.requests.filter(status=ProjectRequestStatus.PENDING).update(
            status=ProjectRequestStatus.REJECTED,
            decided_at=now,
            decision_note="Projenin kontenjanı doldu.",
        )


# --- Doğrudan atama (öğretim üyesi) ----------------------------------------------------


def assignable_groups(advisor: User, project: Project | None = None):
    """
    Öğretim üyesinin projesine doğrudan atayabileceği gruplar: kendi kurumundaki, henüz
    projesi olmayan gruplar (düzenlemede bu projeye zaten atanmış olanlar da listelenir).
    """
    from django.db.models import Q

    free = Q(project__isnull=True)
    if project is not None and project.pk:
        free |= Q(project=project)
    return (
        ProjectGroup.objects.filter(free, created_by__institution_id=advisor.institution_id)
        .prefetch_related("members__student")
        .order_by("name")
    )


@transaction.atomic
def assign_groups(advisor: User, project: Project, groups) -> tuple[int, int]:
    """
    Projeye atanmış grupları seçilen gruplarla eşitler (proje formundaki seçim).

    - Yeni seçilen gruplar istek beklemeden projeye atanır.
    - Seçimden çıkarılan gruplar projeden alınır; teslim yapmış grup projeden alınamaz.
    - Seçilen grup sayısı kontenjanı aşamaz.

    Döner: (eklenen grup sayısı, çıkarılan grup sayısı)
    """
    _require_owner(project, advisor)
    project = Project.objects.select_for_update().get(pk=project.pk)
    selected = {g.pk: g for g in groups}
    allowed = set(assignable_groups(advisor, project).values_list("pk", flat=True))
    invalid = [g.name for pk, g in selected.items() if pk not in allowed]
    if invalid:
        raise GroupRuleError("Şu gruplar atanamaz (başka projeye atanmış ya da başka kurumda): " + ", ".join(invalid))
    if len(selected) > project.max_groups:
        raise GroupRuleError(
            f"Kontenjan {project.max_groups} grup; {len(selected)} grup seçtiniz. Kontenjanı artırın ya da daha az grup seçin."
        )

    now = timezone.now()
    removed = 0
    for group in ProjectGroup.objects.select_for_update().filter(project=project).exclude(pk__in=selected):
        if group.submissions.exists():
            raise GroupRuleError(f"{group.name} grubu bu projeye teslim yaptığı için projeden çıkarılamaz.")
        group.project = None
        group.advisor = None
        group.save(update_fields=["project", "advisor"])
        removed += 1

    added = 0
    for group in ProjectGroup.objects.select_for_update().filter(pk__in=selected).exclude(project=project):
        _attach(group, project, now)
        added += 1
    return added, removed


@transaction.atomic
def reject_requests(advisor: User, request_ids, note: str = "") -> int:
    return (
        ProjectRequest.objects.filter(
            pk__in=list(request_ids), project__advisor=advisor, status=ProjectRequestStatus.PENDING
        ).update(
            status=ProjectRequestStatus.REJECTED,
            decided_at=timezone.now(),
            decision_note=(note or "").strip() or None,
        )
    )
