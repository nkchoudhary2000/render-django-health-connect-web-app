from django.shortcuts import render, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .forms import CustomLoginForm, CustomSignupForm, UserProfileForm
from .models import User

def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard:index')

    if request.method == 'POST':
        form = CustomLoginForm(data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            messages.success(request, f"Welcome back, {user.first_name or user.email}!")
            next_url = request.GET.get('next') or 'dashboard:index'
            if next_url.startswith('/auth/login'):
                next_url = 'dashboard:index'
            return redirect(next_url)
        else:
            for error in form.non_field_errors():
                messages.error(request, error)
            for field, errors in form.errors.items():
                if field != '__all__':
                    for error in errors:
                        messages.error(request, f"{field.capitalize()}: {error}")
    else:
        form = CustomLoginForm()

    return render(request, 'authentication/login.html', {'form': form})


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard:index')

    if request.method == 'POST':
        form = CustomSignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            if user.is_superuser:
                messages.success(request, f"Account created! You are the first user and have been granted Administrator privileges.")
            else:
                messages.success(request, f"Account created successfully! Welcome to HealthConnect Studio.")
            return redirect('dashboard:index')
        else:
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f"{field.capitalize()}: {error}")
    else:
        form = CustomSignupForm()

    return render(request, 'authentication/signup.html', {'form': form})


def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect('authentication:login')


@login_required
def profile_view(request):
    user = request.user
    if request.method == 'POST':
        form = UserProfileForm(request.POST, instance=user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile & Drive preferences updated successfully.")
            return redirect('authentication:profile')
    else:
        form = UserProfileForm(instance=user)

    # Check if user has social accounts
    has_google = user.socialaccount_set.filter(provider='google').exists()

    context = {
        'form': form,
        'has_google': has_google,
    }
    return render(request, 'authentication/profile.html', context)
