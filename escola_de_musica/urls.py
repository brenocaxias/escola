from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from cursos import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('cursos/', include('cursos.urls')),
    path('accounts/', include('django.contrib.auth.urls')),
    path('', views.home, name='home'),
]

# BUG CORRIGIDO: static() de media adicionado apenas uma vez, apenas em DEBUG.
# Em produção os uploads ficam no Backblaze B2 (URLs assinadas) — não precisa desta rota.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)