from apps.common.enums import InvitationStatus, ProjectRequestStatus


def sidebar_counts(request):
    """Sol menüdeki rozetler: öğrenciye gelen davetler, öğretim üyesine gelen proje istekleri."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    if user.is_student:
        return {
            "incoming_invitation_count": user.received_invitations.filter(status=InvitationStatus.PENDING).count()
        }
    from apps.projects.models import ProjectRequest
    from apps.tasks.services import awaiting_review

    return {
        "pending_request_count": ProjectRequest.objects.filter(
            project__advisor=user, status=ProjectRequestStatus.PENDING
        ).count(),
        "awaiting_review_count": len(awaiting_review(user)),
    }
