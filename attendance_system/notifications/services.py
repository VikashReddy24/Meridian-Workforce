import logging
from django.conf import settings
from django.core.mail import send_mail
from accounts.models import CustomUser
from .models import Notification

logger = logging.getLogger(__name__)


def create_notification(*, recipient, title: str, message: str, category: str = Notification.Category.SYSTEM, link: str = "", send_email: bool = False):
    notification = Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        category=category,
        link=link,
    )
    if send_email and recipient.email:
        try:
            send_mail(
                subject=f"[Meridian Workforce] {title}",
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[recipient.email],
                fail_silently=True,
            )
        except Exception as exc:
            logger.warning("Failed sending notification email to %s: %s", recipient.email, exc)
    return notification


def broadcast_announcement(*, title: str, message: str, link: str = "", send_email: bool = False):
    active_users = CustomUser.objects.filter(is_active=True)
    notifications = [
        Notification(
            recipient=user,
            title=title,
            message=message,
            category=Notification.Category.ANNOUNCEMENT,
            link=link,
        )
        for user in active_users
    ]
    created = Notification.objects.bulk_create(notifications)
    if send_email:
        emails = [u.email for u in active_users if u.email]
        if emails:
            try:
                send_mail(
                    subject=f"[Announcement] {title}",
                    message=message,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=emails,
                    fail_silently=True,
                )
            except Exception as exc:
                logger.warning("Broadcast email failed: %s", exc)
    return len(created)
