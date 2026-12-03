"""
{% static_v 'cursos/css/emg.css' %} → /static/cursos/css/emg.css?v=<mtime>

Acrescenta a data de modificação do arquivo à URL estática para que o
navegador baixe a versão nova sempre que o CSS/JS mudar (evita cache antigo,
tanto no runserver quanto em produção com WhiteNoise).
"""
import os

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def static_v(path):
    url = static(path)
    caminho = finders.find(path)
    if not caminho:
        return url
    versao = int(os.path.getmtime(caminho))
    separador = '&' if '?' in url else '?'
    return f'{url}{separador}v={versao}'
