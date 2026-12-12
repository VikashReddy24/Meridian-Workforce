from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from rest_framework import permissions


def role_required(*allowed_roles):
    """Decorator enforcing role-based access and initial password change on server-rendered views."""

    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            user = request.user
            if getattr(user, "must_change_password", False):
                messages.warning(request, "You must change your initial password before accessing workspace pages.")
                return redirect("settings")
            if user.is_superuser or user.role in allowed_roles:
                return view_func(request, *args, **kwargs)
            raise PermissionDenied("You do not have permission to access this resource.")

        return _wrapped

    return decorator


class IsAuthenticatedAndPasswordChanged(permissions.BasePermission):
    message = "Password change required before accessing workspace features."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated and request.user.is_active):
            return False
        return not getattr(request.user, "must_change_password", False)


class IsAdmin(permissions.BasePermission):
    message = "Administrator privileges required."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and not getattr(request.user, "must_change_password", False)
            and request.user.is_admin_role
        )


class IsAdminOrHR(permissions.BasePermission):
    message = "Administrator or HR Manager privileges required."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and not getattr(request.user, "must_change_password", False)
            and request.user.is_management
        )


class IsOwnerOrAdminOrHR(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        if not (request.user and request.user.is_authenticated):
            return False
        if getattr(request.user, "must_change_password", False):
            return False
        if request.user.is_management:
            return True
        if hasattr(obj, "user_id") and obj.user_id == request.user.id:
            return True
        if hasattr(obj, "employee") and obj.employee and obj.employee.user_id == request.user.id:
            return True
        if hasattr(obj, "recipient_id") and obj.recipient_id == request.user.id:
            return True
        return False
