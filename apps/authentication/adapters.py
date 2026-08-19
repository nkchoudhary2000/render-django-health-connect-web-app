from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.models import SocialAccount
from django.contrib.auth import get_user_model

User = get_user_model()

class CustomAccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request):
        return True

    def save_user(self, request, user, form, commit=True):
        user = super().save_user(request, user, form, commit=False)
        # Ensure email is lowercase and normalized
        user.email = user.email.lower()
        if not user.username:
            user.username = user.email.split('@')[0]
        if commit:
            user.save()
        return user


class CustomSocialAccountAdapter(DefaultSocialAccountAdapter):
    def pre_social_login(self, request, sociallogin):
        """
        Auto-Linking Logic:
        If a user logs in via Google with an email matching an existing local account,
        link the social account to the existing user instead of creating a duplicate or throwing error.
        """
        # If user is already authenticated in session, connect social login to current user
        if request.user.is_authenticated:
            if not sociallogin.is_existing:
                sociallogin.connect(request, request.user)
            return

        # Extract email from social account extra data
        email = None
        if sociallogin.account.extra_data:
            email = sociallogin.account.extra_data.get('email')
        
        if not email and sociallogin.user:
            email = sociallogin.user.email

        if not email:
            return

        email = email.lower().strip()

        try:
            existing_user = User.objects.filter(email__iexact=email).first()
            if existing_user:
                # Link this social login to existing user
                sociallogin.connect(request, existing_user)
                
                # Update avatar if missing
                picture = sociallogin.account.extra_data.get('picture')
                if picture and not existing_user.avatar_url:
                    existing_user.avatar_url = picture
                    existing_user.save(update_fields=['avatar_url'])
        except Exception as e:
            pass

    def populate_user(self, request, sociallogin, data):
        user = super().populate_user(request, sociallogin, data)
        extra = sociallogin.account.extra_data or {}
        
        if extra.get('picture'):
            user.avatar_url = extra.get('picture')
            
        if extra.get('given_name') and not user.first_name:
            user.first_name = extra.get('given_name', '')
        if extra.get('family_name') and not user.last_name:
            user.last_name = extra.get('family_name', '')

        if not user.username and user.email:
            user.username = user.email.split('@')[0]

        return user
