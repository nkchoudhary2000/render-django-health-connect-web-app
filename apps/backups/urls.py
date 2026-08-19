from django.urls import path
from . import views

app_name = 'backups'

urlpatterns = [
    path('', views.backups_index_view, name='index'),
    path('trigger/', views.trigger_backup_api, name='trigger'),
    path('settings/drive/', views.save_drive_settings_api, name='save_drive_settings'),
    path('settings/create-folder/', views.create_drive_folder_api, name='create_folder'),
]
