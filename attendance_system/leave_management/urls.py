from django.urls import path
from . import views

urlpatterns = [
    path("", views.leave_applications_view, name="leave-applications"),
    path("approvals/", views.leave_approvals_view, name="leave-approvals"),
    path("<int:pk>/cancel/", views.leave_cancel_view, name="leave-cancel"),
    # API endpoints
    path("api/types/", views.LeaveTypeListCreateAPI.as_view(), name="api-leave-types"),
    path("api/types/<int:pk>/", views.LeaveTypeDetailAPI.as_view(), name="api-leave-type-detail"),
    path("api/balances/", views.LeaveBalanceListAPI.as_view(), name="api-leave-balances"),
    path("api/requests/", views.LeaveRequestListCreateAPI.as_view(), name="api-leave-requests"),
    path("api/requests/<int:pk>/review/", views.LeaveRequestReviewAPI.as_view(), name="api-leave-review"),
    path("api/requests/<int:pk>/cancel/", views.LeaveRequestCancelAPI.as_view(), name="api-leave-cancel"),
]

