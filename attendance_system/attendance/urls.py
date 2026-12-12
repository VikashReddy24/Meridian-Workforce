from django.urls import path
from . import views

urlpatterns = [
    path("", views.attendance_list_view, name="attendance-list"),
    path("qr/", views.qr_scanner_view, name="qr-scanner"),
    path("<int:pk>/correct/", views.attendance_correct_view, name="attendance-correct"),
    # API endpoints
    path("api/", views.AttendanceListAPI.as_view(), name="api-attendance-list"),
    path("api/check-in/", views.CheckInAPI.as_view(), name="api-check-in"),
    path("api/check-out/", views.CheckOutAPI.as_view(), name="api-check-out"),
    path("api/qr/generate/", views.QRTokenGenerateAPI.as_view(), name="api-qr-generate"),
    path("api/qr/verify/", views.QRTokenVerifyAPI.as_view(), name="api-qr-verify"),
    path("api/<int:pk>/correct/", views.AttendanceCorrectionAPI.as_view(), name="api-attendance-correct"),
]
