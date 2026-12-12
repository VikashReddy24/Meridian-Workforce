from notifications.models import Notification


def enterprise_context(request):
    unread_count = 0
    recent_notifications = []
    if request.user.is_authenticated:
        qs = Notification.objects.filter(recipient=request.user)
        unread_count = qs.filter(is_read=False).count()
        recent_notifications = list(qs[:5])
    return {
        "unread_notifications_count": unread_count,
        "header_notifications": recent_notifications,
    }
