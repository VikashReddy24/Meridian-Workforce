from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.models import CustomUser
from core.permissions import IsAdmin, IsAdminOrHR, IsAuthenticatedAndPasswordChanged, role_required
from core.services import record_audit_log
from .forms import EmployeeShiftForm, ShiftForm
from .models import EmployeeShift, Shift
from .serializers import EmployeeShiftSerializer, ShiftSerializer


@login_required
def shift_list_view(request):
    shifts = Shift.objects.all()
    edit_id = request.GET.get("edit")
    edit_instance = get_object_or_404(Shift, pk=edit_id) if edit_id else None
    form = ShiftForm(instance=edit_instance)

    if request.method == "POST":
        if not request.user.is_admin_role:
            raise PermissionDenied("Only administrators can create or modify shifts.")
        post_id = request.POST.get("shift_id")
        instance = get_object_or_404(Shift, pk=post_id) if post_id else None
        form = ShiftForm(request.POST, instance=instance)
        if form.is_valid():
            shift = form.save()
            record_audit_log(
                actor=request.user,
                action="SHIFT_SAVED",
                target_model="Shift",
                target_id=shift.pk,
                description=f"Saved shift {shift.name}.",
                request=request,
            )
            messages.success(request, f"Shift '{shift.name}' saved.")
            return redirect("shift-list")
        messages.error(request, "Please fix the errors in the shift form.")

    return render(
        request,
        "shifts/shift_list.html",
        {"shifts": shifts, "form": form, "edit_instance": edit_instance},
    )


@login_required
def shift_assignments_view(request):
    if request.user.is_management:
        assignments = EmployeeShift.objects.select_related("employee", "shift", "employee__department").all()
    else:
        employee = getattr(request.user, "employee_profile", None)
        assignments = (
            EmployeeShift.objects.select_related("employee", "shift")
            .filter(employee=employee)
            if employee
            else EmployeeShift.objects.none()
        )

    form = EmployeeShiftForm()
    if request.method == "POST":
        if not request.user.is_management:
            raise PermissionDenied("Only Admin or HR Manager can assign shifts.")
        form = EmployeeShiftForm(request.POST)
        if form.is_valid():
            try:
                assignment = form.save()
                record_audit_log(
                    actor=request.user,
                    action="SHIFT_ASSIGNED",
                    target_model="EmployeeShift",
                    target_id=assignment.pk,
                    description=f"Assigned {assignment.shift.name} to {assignment.employee.employee_id}.",
                    request=request,
                )
                messages.success(request, f"Assigned shift '{assignment.shift.name}' to {assignment.employee.full_name}.")
                return redirect("shift-assignments")
            except ValidationError as exc:
                form.add_error(None, exc)

    return render(
        request,
        "shifts/shift_assignments.html",
        {"assignments": assignments, "form": form},
    )


@role_required(CustomUser.Role.ADMIN, CustomUser.Role.HR_MANAGER)
def shift_assignment_deactivate_view(request, pk):
    assignment = get_object_or_404(EmployeeShift, pk=pk)
    if request.method == "POST":
        assignment.is_active = False
        assignment.save(update_fields=["is_active", "updated_at"])
        record_audit_log(
            actor=request.user,
            action="SHIFT_ASSIGNMENT_DEACTIVATED",
            target_model="EmployeeShift",
            target_id=assignment.pk,
            description=f"Deactivated shift assignment #{assignment.pk}.",
            request=request,
        )
        messages.success(request, "Shift assignment deactivated.")
    return redirect("shift-assignments")


class ShiftListCreateAPI(generics.ListCreateAPIView):
    queryset = Shift.objects.all()
    serializer_class = ShiftSerializer

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsAuthenticatedAndPasswordChanged()]
        return [IsAdmin()]

    def perform_create(self, serializer):
        shift = serializer.save()
        record_audit_log(
            actor=self.request.user,
            action="SHIFT_CREATED_API",
            target_model="Shift",
            target_id=shift.pk,
            description=f"Created shift {shift.name}.",
            request=self.request,
        )


class ShiftDetailAPI(generics.RetrieveUpdateDestroyAPIView):
    queryset = Shift.objects.all()
    serializer_class = ShiftSerializer

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsAuthenticatedAndPasswordChanged()]
        return [IsAdmin()]


class EmployeeShiftListCreateAPI(generics.ListCreateAPIView):
    serializer_class = EmployeeShiftSerializer

    def get_queryset(self):
        if self.request.user.is_management:
            return EmployeeShift.objects.select_related("employee", "shift").all()
        return EmployeeShift.objects.select_related("employee", "shift").filter(employee__user=self.request.user)

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsAuthenticatedAndPasswordChanged()]
        return [IsAdminOrHR()]

    def perform_create(self, serializer):
        assignment = serializer.save()
        record_audit_log(
            actor=self.request.user,
            action="SHIFT_ASSIGNED_API",
            target_model="EmployeeShift",
            target_id=assignment.pk,
            description=f"Assigned {assignment.shift.name} to {assignment.employee.employee_id}.",
            request=self.request,
        )


class EmployeeShiftDeactivateAPI(APIView):
    permission_classes = [IsAdminOrHR]

    def post(self, request, pk):
        assignment = get_object_or_404(EmployeeShift, pk=pk)
        assignment.is_active = False
        assignment.save(update_fields=["is_active", "updated_at"])
        record_audit_log(
            actor=request.user,
            action="SHIFT_ASSIGNMENT_DEACTIVATED_API",
            target_model="EmployeeShift",
            target_id=assignment.pk,
            description=f"Deactivated shift assignment #{assignment.pk}.",
            request=request,
        )
        return Response(EmployeeShiftSerializer(assignment).data)

