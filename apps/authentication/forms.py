import os
import psycopg2
from django import forms
from django.contrib.auth import get_user_model

User = get_user_model()

class CustomLoginForm(forms.Form):
    username = forms.CharField(
        label="Email or Username",
        widget=forms.TextInput(attrs={
            'class': 'w-full px-4 py-3 bg-slate-800/80 border border-slate-700 rounded-xl text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:border-transparent transition-all',
            'placeholder': 'Email address or username'
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'w-full px-4 py-3 bg-slate-800/80 border border-slate-700 rounded-xl text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:border-transparent transition-all',
            'placeholder': 'Password'
        })
    )

    def clean(self):
        cleaned_data = super().clean()
        username_or_email = (cleaned_data.get('username') or '').strip()
        password = cleaned_data.get('password')

        if not username_or_email or not password:
            return cleaned_data

        # 1. Search locally by email (case-insensitive) or username
        user = User.objects.filter(email__iexact=username_or_email).first()
        if not user:
            user = User.objects.filter(username__iexact=username_or_email).first()

        # 2. If not found locally, check Neon PostgreSQL cloud DB and sync account
        if not user and os.getenv('DATABASE_URL'):
            try:
                conn = psycopg2.connect(os.getenv('DATABASE_URL'))
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT id, email, username, password, role, is_superuser, is_staff, is_active, first_name, last_name FROM authentication_user WHERE LOWER(email) = %s OR LOWER(username) = %s LIMIT 1;",
                        [username_or_email.lower(), username_or_email.lower()]
                    )
                    row = cur.fetchone()
                conn.close()

                if row:
                    uid, email, uname, pwd_hash, role, is_super, is_staff, is_act, fn, ln = row
                    user, _ = User.objects.update_or_create(
                        email=email,
                        defaults={
                            'username': uname,
                            'password': pwd_hash,
                            'role': role,
                            'is_superuser': is_super,
                            'is_staff': is_staff,
                            'is_active': is_act,
                            'first_name': fn or '',
                            'last_name': ln or ''
                        }
                    )
            except Exception:
                pass

        if user:
            if user.check_password(password):
                if not user.is_active:
                    raise forms.ValidationError("This account is inactive.")
                self.user_cache = user
                return cleaned_data

        raise forms.ValidationError("Invalid email/username or password.")

    def get_user(self):
        return getattr(self, 'user_cache', None)

class CustomSignupForm(forms.ModelForm):
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'w-full px-4 py-3 bg-slate-800/80 border border-slate-700 rounded-xl text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:border-transparent transition-all',
            'placeholder': 'Create a strong password (min 8 chars)'
        })
    )
    password_confirm = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'w-full px-4 py-3 bg-slate-800/80 border border-slate-700 rounded-xl text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:border-transparent transition-all',
            'placeholder': 'Confirm your password'
        })
    )

    class Meta:
        model = User
        fields = ['email', 'first_name', 'last_name']
        widgets = {
            'email': forms.EmailInput(attrs={
                'class': 'w-full px-4 py-3 bg-slate-800/80 border border-slate-700 rounded-xl text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:border-transparent transition-all',
                'placeholder': 'name@example.com'
            }),
            'first_name': forms.TextInput(attrs={
                'class': 'w-full px-4 py-3 bg-slate-800/80 border border-slate-700 rounded-xl text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:border-transparent transition-all',
                'placeholder': 'First Name'
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'w-full px-4 py-3 bg-slate-800/80 border border-slate-700 rounded-xl text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:border-transparent transition-all',
                'placeholder': 'Last Name'
            }),
        }

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        password_confirm = cleaned_data.get('password_confirm')
        if password and password_confirm and password != password_confirm:
            raise forms.ValidationError("Passwords do not match.")
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = user.email.split('@')[0]
        user.set_password(self.cleaned_data['password'])
        if commit:
            user.save()
        return user

class UserProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'google_drive_folder_id', 'google_drive_folder_name', 'auto_backup_enabled', 'backup_frequency']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'w-full px-4 py-2.5 bg-slate-800 border border-slate-700 rounded-lg text-white'}),
            'last_name': forms.TextInput(attrs={'class': 'w-full px-4 py-2.5 bg-slate-800 border border-slate-700 rounded-lg text-white'}),
            'google_drive_folder_id': forms.TextInput(attrs={'class': 'w-full px-4 py-2.5 bg-slate-800 border border-slate-700 rounded-lg text-white font-mono text-sm'}),
            'google_drive_folder_name': forms.TextInput(attrs={'class': 'w-full px-4 py-2.5 bg-slate-800 border border-slate-700 rounded-lg text-white'}),
            'backup_frequency': forms.Select(attrs={'class': 'w-full px-4 py-2.5 bg-slate-800 border border-slate-700 rounded-lg text-white'}),
        }
