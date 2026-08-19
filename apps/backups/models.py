from django.db import models
from django.conf import settings

class BackupLog(models.Model):
    TYPE_MANUAL_SQL = 'MANUAL_SQL'
    TYPE_MANUAL_SQLITE = 'MANUAL_SQLITE'
    TYPE_MANUAL_CSV = 'MANUAL_CSV'
    TYPE_AUTO_DAILY = 'AUTO_DAILY'
    TYPE_AUTO_WEEKLY = 'AUTO_WEEKLY'

    TYPE_CHOICES = [
        (TYPE_MANUAL_SQL, 'Manual PostgreSQL Dump (.sql.gz)'),
        (TYPE_MANUAL_SQLITE, 'Manual SQLite DB (.sqlite)'),
        (TYPE_MANUAL_CSV, 'Manual CSV Archive (.zip)'),
        (TYPE_AUTO_DAILY, 'Automated Daily Backup'),
        (TYPE_AUTO_WEEKLY, 'Automated Weekly Backup'),
    ]

    DEST_LOCAL = 'LOCAL_DOWNLOAD'
    DEST_DRIVE = 'GOOGLE_DRIVE'

    DEST_CHOICES = [
        (DEST_LOCAL, 'Local Download'),
        (DEST_DRIVE, 'Google Drive'),
    ]

    STATUS_IN_PROGRESS = 'IN_PROGRESS'
    STATUS_COMPLETED = 'COMPLETED'
    STATUS_FAILED = 'FAILED'

    STATUS_CHOICES = [
        (STATUS_IN_PROGRESS, 'In Progress'),
        (STATUS_COMPLETED, 'Completed'),
        (STATUS_FAILED, 'Failed'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='backup_logs')
    backup_type = models.CharField(max_length=30, choices=TYPE_CHOICES, default=TYPE_MANUAL_SQLITE)
    file_name = models.CharField(max_length=255)
    file_size = models.BigIntegerField(default=0)
    storage_destination = models.CharField(max_length=30, choices=DEST_CHOICES, default=DEST_LOCAL)
    google_drive_file_id = models.CharField(max_length=255, blank=True, null=True)
    google_drive_folder_id = models.CharField(max_length=255, blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_IN_PROGRESS)
    error_message = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.get_backup_type_display()} - {self.status} ({self.user.email})"
