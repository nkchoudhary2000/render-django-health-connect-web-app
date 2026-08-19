from django.contrib.auth.models import AbstractUser
from django.db import models

class User(AbstractUser):
    ROLE_ADMIN = 'ADMIN'
    ROLE_MEMBER = 'MEMBER'
    ROLE_VIEWER = 'VIEWER'

    ROLE_CHOICES = [
        (ROLE_ADMIN, 'Admin'),
        (ROLE_MEMBER, 'Member'),
        (ROLE_VIEWER, 'Viewer'),
    ]

    email = models.EmailField(unique=True, db_index=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_MEMBER)
    avatar_url = models.URLField(max_length=500, blank=True, null=True)
    
    # Google Drive Preferences
    google_drive_folder_id = models.CharField(max_length=255, blank=True, null=True)
    google_drive_folder_name = models.CharField(max_length=255, blank=True, null=True, default='HealthConnect Backups')
    auto_backup_enabled = models.BooleanField(default=False)
    backup_frequency = models.CharField(max_length=20, default='DAILY', choices=[('DAILY', 'Daily'), ('WEEKLY', 'Weekly')])
    last_backup_at = models.DateTimeField(blank=True, null=True)
    
    # Customizable Top 4 KPI Dashboard Cards configuration
    top_kpis_config = models.JSONField(default=list, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def is_admin(self):
        return self.role == self.ROLE_ADMIN or self.is_superuser or self.is_staff

    def __str__(self):
        return f"{self.email} ({self.get_role_display()})"
