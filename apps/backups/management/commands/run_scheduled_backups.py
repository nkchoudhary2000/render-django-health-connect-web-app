from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from apps.backups.tasks import perform_user_backup
from apps.backups.models import BackupLog

User = get_user_model()

class Command(BaseCommand):
    help = 'Executes daily automated backups for users with auto_backup_enabled = True'

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE('Starting automated health database backup job...'))
        users = User.objects.filter(auto_backup_enabled=True)
        
        if not users.exists():
            self.stdout.write(self.style.WARNING('No users with auto-backup enabled found.'))
            return

        for user in users:
            self.stdout.write(f'Processing backup for user: {user.email}')
            res = perform_user_backup(user.id, backup_type=BackupLog.TYPE_AUTO_DAILY, destination=BackupLog.DEST_DRIVE)
            if res.get('status') == 'success':
                self.stdout.write(self.style.SUCCESS(f'Successfully backed up {user.email}: {res.get("file_name")}'))
            else:
                self.stdout.write(self.style.ERROR(f'Failed backup for {user.email}: {res.get("error")}'))

        self.stdout.write(self.style.SUCCESS('Automated backup job complete.'))
