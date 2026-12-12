from django.urls import path
from . import views

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("settings/", views.settings_view, name="settings"),
    path("users/<int:pk>/role/", views.update_user_role_view, name="user-role-update"),
    # REST API endpoints
    path("csrf/", views.CSRFTokenAPI.as_view(), name="api-csrf"),
    path("api/login/", views.LoginAPI.as_view(), name="api-login"),
    path("api/logout/", views.LogoutAPI.as_view(), name="api-logout"),
    path("api/change-password/", views.ChangePasswordAPI.as_view(), name="api-change-password"),
    path("me/", views.CurrentUserAPI.as_view(), name="api-current-user"),
    path("users/", views.UserManagementListAPI.as_view(), name="api-user-list"),
]
