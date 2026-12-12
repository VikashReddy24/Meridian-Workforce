from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, redirect, render
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from core.permissions import IsAdmin, role_required
from core.services import record_audit_log
from employees.forms import EmployeeSelfUpdateForm
from .forms import (
    EnterpriseLoginForm,
    EnterprisePasswordChangeForm,
    UserProfileSettingsForm,
    UserRoleManagementForm,
)
from .models import CustomUser
from .serializers import UserSerializer


def _serialize_auth_context(user: CustomUser) -> dict:
    emp = getattr(user, "employee_profile", None)
    emp_data = None
    if emp:
        emp_data = {
            "id": emp.pk,
            "employee_id": emp.employee_id,
            "first_name": emp.first_name,
            "last_name": emp.last_name,
            "full_name": emp.full_name,
            "email": emp.email,
            "phone_number": emp.phone_number,
            "department": emp.department_id,
            "department_name": emp.department.name,
            "department_code": emp.department.code,
            "designation": emp.designation,
            "employment_status": emp.employment_status,
            "assigned_role": emp.assigned_role,
            "date_of_joining": emp.date_of_joining.isoformat(),
        }
    return {
        "user": UserSerializer(user).data,
        "employee": emp_data,
        "must_change_password": user.must_change_password,
    }


def login_view(request):
    if request.user.is_authenticated:
        if request.user.must_change_password:
            return redirect("settings")
        return redirect("dashboard")

    form = EnterpriseLoginForm(request, data=request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            record_audit_log(
                actor=user,
                action="USER_LOGIN",
                target_model="CustomUser",
                target_id=user.pk,
                description=f"{user.email} signed in ({user.role}).",
                request=request,
            )
            if user.must_change_password:
                messages.warning(request, "Please change your initial administrator-provided password before continuing.")
                return redirect("settings")
            next_url = request.GET.get("next") or "dashboard"
            return redirect(next_url)
        messages.error(request, "Invalid email address or password.")

    return render(request, "accounts/login.html", {"form": form})


@login_required
def logout_view(request):
    if request.method == "POST":
        record_audit_log(
            actor=request.user,
            action="USER_LOGOUT",
            target_model="CustomUser",
            target_id=request.user.pk,
            description=f"{request.user.email} signed out.",
            request=request,
        )
        logout(request)
        messages.info(request, "You have been securely signed out.")
    return redirect("login")


@login_required
def settings_view(request):
    user = request.user
    employee = getattr(user, "employee_profile", None)
    profile_form = UserProfileSettingsForm(instance=user)
    self_emp_form = EmployeeSelfUpdateForm(instance=employee) if employee else None
    password_form = EnterprisePasswordChangeForm(user=user)

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "update_profile":
            if user.must_change_password:
                messages.error(request, "You must change your initial password first.")
                return redirect("settings")
            profile_form = UserProfileSettingsForm(request.POST, instance=user)
            self_emp_form = EmployeeSelfUpdateForm(request.POST, request.FILES, instance=employee) if employee else None
            valid_profile = profile_form.is_valid()
            valid_emp = self_emp_form.is_valid() if self_emp_form else True
            if valid_profile and valid_emp:
                updated_user = profile_form.save()
                if self_emp_form:
                    emp = self_emp_form.save(commit=False)
                    emp.first_name = updated_user.first_name
                    emp.last_name = updated_user.last_name
                    emp.email = updated_user.email
                    emp.save()
                messages.success(request, "Your profile settings were updated.")
                return redirect("settings")
        elif action == "change_password":
            password_form = EnterprisePasswordChangeForm(user=user, data=request.POST)
            if password_form.is_valid():
                updated_user = password_form.save(commit=False)
                updated_user.must_change_password = False
                updated_user.save()
                update_session_auth_hash(request, updated_user)
                record_audit_log(
                    actor=user,
                    action="PASSWORD_CHANGED",
                    target_model="CustomUser",
                    target_id=user.pk,
                    description=f"{user.email} updated their password.",
                    request=request,
                )
                messages.success(request, "Password changed successfully.")
                return redirect("dashboard")

    users_list = CustomUser.objects.all().order_by("email") if user.is_admin_role else None
    return render(
        request,
        "accounts/settings.html",
        {
            "profile_form": profile_form,
            "self_emp_form": self_emp_form,
            "password_form": password_form,
            "users_list": users_list,
        },
    )


@role_required(CustomUser.Role.ADMIN)
def update_user_role_view(request, pk):
    target_user = get_object_or_404(CustomUser, pk=pk)
    if request.method == "POST":
        form = UserRoleManagementForm(request.POST, instance=target_user)
        if form.is_valid():
            updated = form.save()
            emp = getattr(updated, "employee_profile", None)
            if emp:
                emp.assigned_role = updated.role
                emp.save(update_fields=["assigned_role", "updated_at"])
            record_audit_log(
                actor=request.user,
                action="USER_ROLE_UPDATED",
                target_model="CustomUser",
                target_id=updated.pk,
                description=f"Updated {updated.email} role={updated.role}, active={updated.is_active}.",
                request=request,
            )
            messages.success(request, f"Account permissions updated for {updated.email}.")
    return redirect("settings")


class CSRFTokenAPI(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class LoginAPI(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = str(request.data.get("email", "")).strip().lower()
        password = str(request.data.get("password", ""))
        if not email or not password:
            return Response({"detail": "Email address and password are required."}, status=status.HTTP_400_BAD_REQUEST)

        user = authenticate(request, username=email, password=password)
        if user is None:
            record_audit_log(
                actor=None,
                action="LOGIN_FAILED",
                target_model="CustomUser",
                description=f"Failed login attempt for {email}.",
                request=request,
            )
            return Response({"detail": "Invalid email address or password."}, status=status.HTTP_401_UNAUTHORIZED)
        if not user.is_active:
            return Response({"detail": "This account has been deactivated."}, status=status.HTTP_403_FORBIDDEN)

        login(request, user)
        record_audit_log(
            actor=user,
            action="USER_LOGIN",
            target_model="CustomUser",
            target_id=user.pk,
            description=f"{user.email} signed in ({user.role}).",
            request=request,
        )
        payload = _serialize_auth_context(user)
        payload["csrfToken"] = get_token(request)
        return Response(payload, status=status.HTTP_200_OK)


class LogoutAPI(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        record_audit_log(
            actor=request.user,
            action="USER_LOGOUT",
            target_model="CustomUser",
            target_id=request.user.pk,
            description=f"{request.user.email} signed out.",
            request=request,
        )
        logout(request)
        return Response({"detail": "Signed out successfully.", "csrfToken": get_token(request)}, status=status.HTTP_200_OK)


class ChangePasswordAPI(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        current_password = str(request.data.get("current_password", ""))
        new_password = str(request.data.get("new_password", ""))
        confirm_password = str(request.data.get("confirm_password", ""))

        if not request.user.check_password(current_password):
            return Response({"detail": "Current password is incorrect."}, status=status.HTTP_400_BAD_REQUEST)
        if new_password != confirm_password:
            return Response({"detail": "New password and confirmation do not match."}, status=status.HTTP_400_BAD_REQUEST)
        if new_password == current_password:
            return Response({"detail": "New password must differ from your current password."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(new_password, user=request.user)
        except ValidationError as exc:
            return Response({"detail": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

        request.user.set_password(new_password)
        request.user.must_change_password = False
        request.user.save(update_fields=["password", "must_change_password", "updated_at"])
        update_session_auth_hash(request, request.user)
        record_audit_log(
            actor=request.user,
            action="PASSWORD_CHANGED",
            target_model="CustomUser",
            target_id=request.user.pk,
            description=f"{request.user.email} changed password.",
            request=request,
        )
        payload = _serialize_auth_context(request.user)
        payload["csrfToken"] = get_token(request)
        return Response(payload, status=status.HTTP_200_OK)


class CurrentUserAPI(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        payload = _serialize_auth_context(request.user)
        payload["csrfToken"] = get_token(request)
        return Response(payload)


class UserManagementListAPI(generics.ListAPIView):
    queryset = CustomUser.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsAdmin]
