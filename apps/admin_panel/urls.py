from django.urls import path
from . import views

app_name = 'admin_panel'

urlpatterns = [
    path('', views.admin_overview_view, name='overview'),
    path('users/', views.admin_users_view, name='users'),
    path('users/<int:user_id>/role/', views.admin_update_user_role_api, name='update_role'),
    path('tables/', views.admin_tables_view, name='tables'),
    path('audit-logs/', views.admin_audit_logs_view, name='audit_logs'),
    path('wipe-database/', views.admin_wipe_database_api, name='wipe_database'),
]
