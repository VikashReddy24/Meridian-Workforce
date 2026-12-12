from django.urls import path
from . import views

urlpatterns = [
    path("", views.notification_list_view, name="notifications"),
    path("<int:pk>/read/", views.mark_notification_read_view, name="notification-read"),
    path("api/", views.NotificationListAPI.as_view(), name="api-notifications"),
    path("api/<int:pk>/read/", views.MarkNotificationReadAPI.as_view(), name="api-notification-read"),
    path("api/mark-all-read/", views.NotificationMarkAllReadAPI.as_view(), name="api-notifications-mark-all-read"),
    path("api/broadcast/", views.NotificationBroadcastAPI.as_view(), name="api-notifications-broadcast"),
]

