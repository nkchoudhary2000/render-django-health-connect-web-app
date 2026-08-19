from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import User

@receiver(post_save, sender=User)
def bootstrap_first_user_admin(sender, instance, created, **kwargs):
    """
    First-User Admin Rule:
    If User.objects.count() == 1, automatically assign:
    is_staff = True, is_superuser = True, role = 'ADMIN'.
    """
    if created:
        total_users = User.objects.count()
        if total_users == 1:
            # We use update to avoid recursive signals
            User.objects.filter(pk=instance.pk).update(
                is_staff=True,
                is_superuser=True,
                role=User.ROLE_ADMIN
            )
            instance.refresh_from_db()
