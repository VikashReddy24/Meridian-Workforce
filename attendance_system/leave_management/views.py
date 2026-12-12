from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.models import CustomUser
from core.permissions import IsAdmin, IsAdminOrHR, IsAuthenticatedAndPasswordChanged, role_required
from .forms import LeaveRequestForm, LeaveTypeForm
from .models import LeaveBalance, LeaveRequest, LeaveType
from .serializers import LeaveBalanceSerializer, LeaveRequestSerializer, LeaveTypeSerializer
from .services import (
    cancel_leave_request,
    ensure_employee_leave_balances,
    review_leave_request,
    submit_leave_request,
)


@login_required
def leave_applications_view(request):
    employee = getattr(request.user, "employee_profile", None)
    year = timezone.localdate().year
    balances = []
    my_requests = []
    if employee:
        ensure_employee_leave_balances(employee, year)
        balances = LeaveBalance.objects.select_related("leave_type").filter(employee=employee, year=year)
        my_requests = LeaveRequest.objects.select_related("leave_type", "approver").filter(employee=employee)

    form = LeaveRequestForm()
    if request.method == "POST":
        if not employee:
            messages.error(request, "No employee profile is linked to your account.")
            return redirect("leave-applications")
        form = LeaveRequestForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                submit_leave_request(
                    employee,
                    leave_type=form.cleaned_data["leave_type"],
                    start_date=form.cleaned_data["start_date"],
                    end_date=form.cleaned_data["end_date"],
                    reason=form.cleaned_data["reason"],
                    supporting_document=form.cleaned_data.get("supporting_document"),
                    request=request,
                )
                messages.success(request, "Leave application submitted for review.")
                return redirect("leave-applications")
            except ValidationError as exc:
                form.add_error(None, exc)

    return render(
        request,
        "leave/leave_applications.html",
        {
            "employee": employee,
            "balances": balances,
            "my_requests": my_requests,
            "form": form,
        },
    )


@role_required(CustomUser.Role.ADMIN, CustomUser.Role.HR_MANAGER)
def leave_approvals_view(request):
    status_filter = request.GET.get("status", "PENDING")
    qs = LeaveRequest.objects.select_related("employee", "employee__department", "leave_type", "approver")
    if status_filter:
        qs = qs.filter(status=status_filter)

    leave_types = LeaveType.objects.all()
    leave_type_form = LeaveTypeForm()

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "save_leave_type":
            if not request.user.is_admin_role:
                raise PermissionDenied("Only administrators can manage leave types.")
            leave_type_form = LeaveTypeForm(request.POST)
            if leave_type_form.is_valid():
                lt = leave_type_form.save()
                messages.success(request, f"Leave type '{lt.name}' saved.")
                return redirect("leave-approvals")
        elif action in ("APPROVED", "REJECTED"):
            req_id = request.POST.get("leave_request_id")
            leave_req = get_object_or_404(LeaveRequest, pk=req_id)
            remarks = request.POST.get("approval_remarks", "")
            try:
                review_leave_request(
                    leave_req,
                    approver=request.user,
                    decision=action,
                    remarks=remarks,
                    request=request,
                )
                messages.success(request, f"Leave request #{leave_req.pk} marked as {action.title()}.")
            except ValidationError as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
            return redirect("leave-approvals")

    return render(
        request,
        "leave/leave_approvals.html",
        {
            "leave_requests": qs,
            "status_filter": status_filter,
            "status_choices": LeaveRequest.Status.choices,
            "leave_types": leave_types,
            "leave_type_form": leave_type_form,
        },
    )


@login_required
def leave_cancel_view(request, pk):
    leave_req = get_object_or_404(LeaveRequest, pk=pk)
    if request.method == "POST":
        try:
            cancel_leave_request(leave_req, actor=request.user, request=request)
            messages.success(request, "Leave application cancelled.")
        except ValidationError as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
    return redirect("leave-applications")


class LeaveTypeListCreateAPI(generics.ListCreateAPIView):
    queryset = LeaveType.objects.all()
    serializer_class = LeaveTypeSerializer

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsAuthenticatedAndPasswordChanged()]
        return [IsAdmin()]


class LeaveTypeDetailAPI(generics.RetrieveUpdateDestroyAPIView):
    queryset = LeaveType.objects.all()
    serializer_class = LeaveTypeSerializer

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsAuthenticatedAndPasswordChanged()]
        return [IsAdmin()]


class LeaveBalanceListAPI(generics.ListAPIView):
    serializer_class = LeaveBalanceSerializer
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def get_queryset(self):
        employee = getattr(self.request.user, "employee_profile", None)
        if not employee:
            return LeaveBalance.objects.none()
        ensure_employee_leave_balances(employee)
        return LeaveBalance.objects.select_related("leave_type").filter(employee=employee)


class LeaveRequestListCreateAPI(generics.ListCreateAPIView):
    serializer_class = LeaveRequestSerializer
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def get_queryset(self):
        qs = LeaveRequest.objects.select_related("employee", "leave_type", "approver")
        if self.request.user.is_management:
            return qs
        return qs.filter(employee__user=self.request.user)

    def create(self, request, *args, **kwargs):
        employee = getattr(request.user, "employee_profile", None)
        if not employee:
            return Response({"detail": "Employee profile required to apply for leave."}, status=status.HTTP_400_BAD_REQUEST)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            leave_req = submit_leave_request(
                employee,
                leave_type=serializer.validated_data["leave_type"],
                start_date=serializer.validated_data["start_date"],
                end_date=serializer.validated_data["end_date"],
                reason=serializer.validated_data["reason"],
                supporting_document=serializer.validated_data.get("supporting_document"),
                request=request,
            )
        except ValidationError as exc:
            return Response({"detail": exc.messages[0] if hasattr(exc, "messages") else str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(LeaveRequestSerializer(leave_req).data, status=status.HTTP_201_CREATED)


class LeaveRequestReviewAPI(APIView):
    permission_classes = [IsAdminOrHR]

    def post(self, request, pk):
        leave_req = get_object_or_404(LeaveRequest, pk=pk)
        decision = request.data.get("decision", "")
        remarks = request.data.get("approval_remarks", "")
        try:
            updated = review_leave_request(
                leave_req,
                approver=request.user,
                decision=decision,
                remarks=remarks,
                request=request,
            )
        except ValidationError as exc:
            return Response({"detail": exc.messages[0] if hasattr(exc, "messages") else str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(LeaveRequestSerializer(updated).data)


class LeaveRequestCancelAPI(APIView):
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def post(self, request, pk):
        leave_req = get_object_or_404(LeaveRequest, pk=pk)
        try:
            updated = cancel_leave_request(leave_req, actor=request.user, request=request)
        except ValidationError as exc:
            return Response({"detail": exc.messages[0] if hasattr(exc, "messages") else str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(LeaveRequestSerializer(updated).data)

