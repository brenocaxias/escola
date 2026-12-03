import mimetypes
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Prefetch, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import (
    CadastroAlunoForm, CursoForm, EditarAlunoForm, FotoGaleriaForm,
    MaterialForm, ModuloForm,
)
from .models import Aluno, Curso, Galeria, Material, Modulo


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_coordenador(user):
    """Coordenador = is_staff (superusuários criados pelo Django já são staff)."""
    return user.is_authenticated and (user.is_staff or user.is_superuser)


def coordenador_required(view):
    """Exige login; usuário logado sem permissão recebe 403 em vez de voltar ao login."""
    @login_required
    @wraps(view)
    def _wrapped(request, *args, **kwargs):
        if not _is_coordenador(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return _wrapped


def _pode_ver_curso(user, curso):
    if _is_coordenador(user):
        return True
    aluno = getattr(user, 'aluno', None)
    return aluno is not None and aluno.cursos_matriculados.filter(pk=curso.pk).exists()


# ---------------------------------------------------------------------------
# Views públicas / pós-login
# ---------------------------------------------------------------------------

def index(request):
    # Visitante vê o catálogo; coordenador vê tudo; aluno vê só as matrículas.
    if not request.user.is_authenticated or _is_coordenador(request.user):
        cursos = Curso.objects.all()
    elif hasattr(request.user, 'aluno'):
        cursos = request.user.aluno.cursos_matriculados.all()
    else:
        cursos = Curso.objects.none()

    cursos = cursos.annotate(
        total_modulos=Count('modulos', distinct=True),
        total_materiais=Count('modulos__materiais', distinct=True),
    ).order_by('nome')

    return render(request, 'cursos/index.html', {'cursos': cursos})


@login_required
def detalhe_curso(request, instrumento_slug):
    curso = get_object_or_404(Curso, slug=instrumento_slug)

    if not _pode_ver_curso(request.user, curso):
        return render(request, 'cursos/acesso_negado.html', {
            'curso': curso,
            'mensagem': 'Você não tem permissão para acessar este curso ou não está matriculado.',
        }, status=403)

    modulos = curso.modulos.prefetch_related('aulas', 'materiais')
    return render(request, 'cursos/detalhe_curso.html', {'curso': curso, 'modulos': modulos})


@login_required
def login_sucesso(request):
    if _is_coordenador(request.user):
        return redirect('painel_coordenador')
    return redirect('index')


def home(request):
    fotos_galeria = Galeria.objects.all().order_by('-data_postagem')
    cursos = Curso.objects.all().order_by('nome')
    return render(request, 'cursos/home.html', {'fotos': fotos_galeria, 'cursos': cursos})


# ---------------------------------------------------------------------------
# Proxy para servir materiais pelo próprio domínio
# ---------------------------------------------------------------------------

@login_required
def servir_material(request, material_id):
    """
    Entrega o arquivo do material pelo próprio site (útil para iframes e
    para o botão "Baixar": ?download=1 força o download),
    lendo direto do storage configurado (B2 ou disco local) em blocos,
    sem carregar o arquivo inteiro na memória.
    Só permite acesso a coordenadores ou alunos matriculados no curso.
    """
    material = get_object_or_404(Material.objects.select_related('modulo__curso'), id=material_id)

    if not _pode_ver_curso(request.user, material.modulo.curso):
        raise Http404

    if not material.arquivo:
        raise Http404

    try:
        arquivo = material.arquivo.open('rb')
    except (FileNotFoundError, OSError):
        raise Http404

    content_type, _ = mimetypes.guess_type(material.arquivo.name)
    return FileResponse(
        arquivo,
        as_attachment=request.GET.get('download') == '1',
        filename=material.arquivo.name.rsplit('/', 1)[-1],
        content_type=content_type or 'application/octet-stream',
    )


# ---------------------------------------------------------------------------
# Painel do Coordenador
# ---------------------------------------------------------------------------

@coordenador_required
def painel_coordenador(request):
    busca = request.GET.get('search', '').strip()

    alunos_base = User.objects.filter(aluno__isnull=False)
    alunos_qs = (
        alunos_base
        .select_related('aluno')
        .prefetch_related('aluno__cursos_matriculados')
        .order_by('first_name', 'username')
    )
    if busca:
        alunos_qs = alunos_qs.filter(
            Q(username__icontains=busca) | Q(first_name__icontains=busca) | Q(email__icontains=busca)
        )

    materiais = Material.objects.select_related('modulo__curso').order_by('-data_upload')

    cursos = (
        Curso.objects
        .annotate(
            total_modulos=Count('modulos', distinct=True),
            total_materiais=Count('modulos__materiais', distinct=True),
            total_alunos=Count('aluno', distinct=True),
        )
        .prefetch_related(Prefetch(
            'modulos',
            queryset=Modulo.objects.annotate(total_materiais=Count('materiais')).order_by('ordem'),
        ))
        .order_by('nome')
    )

    return render(request, 'cursos/painel_coordenador.html', {
        'alunos': alunos_qs,
        'materiais': materiais,
        'cursos': cursos,
        'busca': busca,
        'total_alunos': alunos_base.count(),
        'total_cursos': Curso.objects.count(),
        'total_modulos': Modulo.objects.count(),
        'total_materiais': Material.objects.count(),
        'total_fotos': Galeria.objects.count(),
    })


# ---------------------------------------------------------------------------
# Gestão de Alunos
# ---------------------------------------------------------------------------

@coordenador_required
def cadastrar_aluno(request):
    if request.method == 'POST':
        form = CadastroAlunoForm(request.POST)
        if form.is_valid():
            user = User.objects.create_user(
                username=form.cleaned_data['username'],
                email=form.cleaned_data['email'],
                password=form.cleaned_data['password'],
                first_name=form.cleaned_data['first_name'],
            )
            aluno = Aluno.objects.create(user=user)
            aluno.cursos_matriculados.set(form.cleaned_data['cursos'])
            messages.success(request, f'Aluno "{user.username}" cadastrado com sucesso.')
            return redirect('painel_coordenador')
    else:
        form = CadastroAlunoForm()
    return render(request, 'cursos/cadastrar_aluno.html', {'form': form})


@coordenador_required
def editar_aluno(request, aluno_id):
    aluno = get_object_or_404(User, id=aluno_id, aluno__isnull=False)

    if request.method == 'POST':
        form = EditarAlunoForm(request.POST, instance=aluno)
        if form.is_valid():
            form.save()
            messages.success(request, 'Aluno atualizado com sucesso.')
            return redirect('painel_coordenador')
    else:
        form = EditarAlunoForm(instance=aluno)

    return render(request, 'cursos/editar_aluno.html', {'form': form, 'aluno': aluno})


@coordenador_required
@require_POST
def excluir_aluno(request, aluno_id):
    aluno = get_object_or_404(User, id=aluno_id)
    if not aluno.is_staff:
        nome = aluno.username
        aluno.delete()
        messages.success(request, f'Aluno "{nome}" excluído.')
    else:
        messages.error(request, 'Não é possível excluir um administrador por aqui.')
    return redirect('painel_coordenador')


# ---------------------------------------------------------------------------
# Gestão de Materiais
# ---------------------------------------------------------------------------

@coordenador_required
def upload_material(request):
    if request.method == 'POST':
        form = MaterialForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, 'Material enviado com sucesso.')
            return redirect('painel_coordenador')
    else:
        # ?modulo=<id> pré-seleciona o módulo (atalho vindo do painel)
        form = MaterialForm(initial={'modulo': request.GET.get('modulo')})
    return render(request, 'cursos/upload_material.html', {'form': form})


@coordenador_required
def editar_material(request, material_id):
    material = get_object_or_404(Material, id=material_id)

    if request.method == 'POST':
        form = MaterialForm(request.POST, request.FILES, instance=material)
        if form.is_valid():
            form.save()
            messages.success(request, 'Material atualizado.')
            return redirect('painel_coordenador')
    else:
        form = MaterialForm(instance=material)

    return render(request, 'cursos/editar_material.html', {'form': form, 'material': material})


@coordenador_required
@require_POST
def excluir_material(request, material_id):
    material = get_object_or_404(Material, id=material_id)
    if material.arquivo:
        material.arquivo.delete(save=False)
    material.delete()
    messages.success(request, 'Material excluído.')
    return redirect('painel_coordenador')


# ---------------------------------------------------------------------------
# Gestão de Cursos e Módulos
# ---------------------------------------------------------------------------

@coordenador_required
def cadastrar_curso(request):
    if request.method == 'POST':
        form = CursoForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, 'Curso criado com sucesso.')
            return redirect('painel_coordenador')
    else:
        form = CursoForm()
    return render(request, 'cursos/cadastrar_curso.html', {'form': form})


@coordenador_required
def cadastrar_modulo(request):
    if request.method == 'POST':
        form = ModuloForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Módulo criado com sucesso.')
            return redirect('painel_coordenador')
    else:
        # ?curso=<id> pré-seleciona o curso (atalho vindo do painel)
        form = ModuloForm(initial={'curso': request.GET.get('curso')})
    return render(request, 'cursos/cadastrar_modulo.html', {'form': form})


# ---------------------------------------------------------------------------
# Galeria
# ---------------------------------------------------------------------------

@coordenador_required
def gerenciar_galeria(request):
    fotos = Galeria.objects.all().order_by('-data_postagem')

    if request.method == 'POST':
        form = FotoGaleriaForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, 'Foto adicionada à galeria.')
            return redirect('gerenciar_galeria')
    else:
        form = FotoGaleriaForm()

    return render(request, 'cursos/gerenciar_galeria.html', {'fotos': fotos, 'form': form})


@coordenador_required
@require_POST
def excluir_foto(request, foto_id):
    foto = get_object_or_404(Galeria, id=foto_id)
    if foto.imagem:
        foto.imagem.delete(save=False)
    foto.delete()
    messages.success(request, 'Foto excluída.')
    return redirect('gerenciar_galeria')