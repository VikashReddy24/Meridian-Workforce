from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView
from core.permissions import IsAdmin, IsAuthenticatedAndPasswordChanged
from core.services import record_audit_log
from .models import Notification
from .serializers import NotificationSerializer
from .services import broadcast_announcement


@login_required
def notification_list_view(request):
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "mark_all_read":
            Notification.objects.filter(recipient=request.user, is_read=False).update(
                is_read=True,
                read_at=timezone.now(),
            )
            messages.success(request, "All notifications marked as read.")
            return redirect("notifications")
        elif action == "broadcast":
            if not request.user.is_admin_role:
                raise PermissionDenied("Only administrators can broadcast announcements.")
            title = request.POST.get("title", "").strip()
            message = request.POST.get("message", "").strip()
            send_email = request.POST.get("send_email") == "on"
            if title and message:
                count = broadcast_announcement(title=title, message=message, link="/notifications/", send_email=send_email)
                record_audit_log(
                    actor=request.user,
                    action="ANNOUNCEMENT_BROADCAST",
                    target_model="Notification",
                    description=f"Broadcast announcement '{title}' to {count} users.",
                    request=request,
                )
                messages.success(request, f"Announcement sent to {count} active user(s).")
            else:
                messages.error(request, "Announcement title and message are required.")
            return redirect("notifications")

    notifications = Notification.objects.filter(recipient=request.user)
    return render(request, "notifications/notification_list.html", {"notifications": notifications})


@login_required
def mark_notification_read_view(request, pk):
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if request.method == "POST":
        notification.mark_as_read()
    return redirect("notifications")


class NotificationListAPI(generics.ListAPIView):
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user)


class MarkNotificationReadAPI(APIView):
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def post(self, request, pk):
        notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
        notification.mark_as_read()
        return Response(NotificationSerializer(notification).data, status=status.HTTP_200_OK)


class NotificationMarkAllReadAPI(APIView):
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def post(self, request):
        updated = Notification.objects.filter(recipient=request.user, is_read=False).update(
            is_read=True,
            read_at=timezone.now(),
        )
        return Response({"marked_read": updated}, status=status.HTTP_200_OK)


class NotificationBroadcastAPI(APIView):
    permission_classes = [IsAdmin]

    def post(self, request):
        title = (request.data.get("title") or "").strip()
        message = (request.data.get("message") or "").strip()
        send_email = bool(request.data.get("send_email", False))
        if not title or not message:
            return Response({"detail": "Announcement title and message are required."}, status=status.HTTP_400_BAD_REQUEST)
        count = broadcast_announcement(title=title, message=message, link="/notifications/", send_email=send_email)
        record_audit_log(
            actor=request.user,
            action="ANNOUNCEMENT_BROADCAST_API",
            target_model="Notification",
            description=f"Broadcast announcement '{title}' to {count} users.",
            request=request,
        )
        return Response({"sent_count": count, "title": title}, status=status.HTTP_201_CREATED)

