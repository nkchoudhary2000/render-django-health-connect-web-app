from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.shortcuts import redirect

urlpatterns = [
    path('django-admin/', admin.site.urls),
    
    # Django AllAuth (OAuth & Social)
    path('accounts/', include('allauth.urls')),

    # Core App Routing
    path('auth/', include('apps.authentication.urls')),
    path('ingestion/', include('apps.ingestion.urls')),
    path('dashboard/', include('apps.dashboard.urls')),
    path('backups/', include('apps.backups.urls')),
    path('admin-console/', include('apps.admin_panel.urls')),

    # Root redirects to dashboard
    path('', lambda request: redirect('dashboard:index') if request.user.is_authenticated else redirect('authentication:login'), name='root'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
