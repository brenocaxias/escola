from django import forms
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError

from .models import Aluno, Galeria, Material, Curso, Modulo


# ---------------------------------------------------------------------------
# Alunos
# ---------------------------------------------------------------------------

class CadastroAlunoForm(forms.ModelForm):
    """
    MELHORIAS:
    - Campo 'password' com confirmação (password2)
    - Campo 'email' obrigatório
    - Validação de username duplicado tratada pelo ModelForm automaticamente
    """
    username = forms.CharField(
        label="Nome de Usuário (Login)",
        widget=forms.TextInput(attrs={'class': 'input-glass'}),
    )
    password = forms.CharField(
        label="Senha",
        widget=forms.PasswordInput(attrs={'class': 'input-glass'}),
    )
    password2 = forms.CharField(
        label="Confirmar Senha",
        widget=forms.PasswordInput(attrs={'class': 'input-glass'}),
    )
    cursos = forms.ModelMultipleChoiceField(
        queryset=Curso.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        label="Vincular aos Cursos:",
        required=False,
    )

    class Meta:
        model = User
        fields = ['username', 'first_name', 'email', 'password']
        widgets = {
            'first_name': forms.TextInput(attrs={
                'class': 'input-glass',
                'placeholder': 'Ex: Breno',
            }),
            'email': forms.EmailInput(attrs={
                'class': 'input-glass',
                'placeholder': 'email@exemplo.com',
            }),
        }

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        password2 = cleaned_data.get('password2')

        # BUG CORRIGIDO: valida que as senhas coincidem
        if password and password2 and password != password2:
            raise ValidationError("As senhas não coincidem.")

        return cleaned_data

    def clean_email(self):
        email = self.cleaned_data.get('email')
        # MELHORIA: impede e-mails duplicados
        if email and User.objects.filter(email=email).exclude(pk=self.instance.pk).exists():
            raise ValidationError("Este e-mail já está em uso.")
        return email


class EditarAlunoForm(forms.ModelForm):
    """
    Edição de aluno: senha opcional (salva com hash via set_password)
    e cursos matriculados pré-preenchidos e salvos no perfil Aluno.
    """
    password = forms.CharField(
        label="Nova Senha (deixe em branco para manter)",
        required=False,
        widget=forms.PasswordInput(attrs={'class': 'input-glass'}),
    )
    password2 = forms.CharField(
        label="Confirmar Nova Senha",
        required=False,
        widget=forms.PasswordInput(attrs={'class': 'input-glass'}),
    )
    cursos = forms.ModelMultipleChoiceField(
        queryset=Curso.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        label="Vincular aos Cursos:",
        required=False,
    )

    class Meta:
        model = User
        fields = ['username', 'first_name', 'email']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'input-glass'}),
            'first_name': forms.TextInput(attrs={'class': 'input-glass'}),
            'email': forms.EmailInput(attrs={'class': 'input-glass'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aluno = getattr(self.instance, 'aluno', None)
        if aluno is not None and not self.is_bound:
            self.fields['cursos'].initial = aluno.cursos_matriculados.all()

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if email and User.objects.filter(email=email).exclude(pk=self.instance.pk).exists():
            raise ValidationError("Este e-mail já está em uso.")
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        password2 = cleaned_data.get('password2')
        if (password or password2) and password != password2:
            raise ValidationError("As senhas não coincidem.")
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get('password'):
            user.set_password(self.cleaned_data['password'])
        if commit:
            user.save()
            aluno, _ = Aluno.objects.get_or_create(user=user)
            aluno.cursos_matriculados.set(self.cleaned_data['cursos'])
        return user


# ---------------------------------------------------------------------------
# Materiais
# ---------------------------------------------------------------------------

class MaterialForm(forms.ModelForm):
    class Meta:
        model = Material
        fields = ['titulo', 'tipo', 'modulo', 'arquivo', 'link_externo']
        widgets = {
            'titulo': forms.TextInput(attrs={
                'class': 'input-glass',
                'placeholder': 'Ex: Partitura de Flauta',
            }),
            'tipo': forms.Select(attrs={'class': 'input-glass'}),
            'modulo': forms.Select(attrs={'class': 'input-glass'}),
            'arquivo': forms.FileInput(attrs={'class': 'input-glass'}),
            'link_externo': forms.URLInput(attrs={
                'class': 'input-glass',
                'placeholder': 'https://youtube.com/... ou https://drive.google.com/...',
            }),
        }

    def clean(self):
        cleaned_data = super().clean()
        arquivo = cleaned_data.get('arquivo')
        link_externo = cleaned_data.get('link_externo')
        if not arquivo and not link_externo:
            raise ValidationError("Forneça um arquivo ou um link externo (YouTube, Drive, etc).")
        return cleaned_data


# ---------------------------------------------------------------------------
# Galeria
# ---------------------------------------------------------------------------

class FotoGaleriaForm(forms.ModelForm):
    class Meta:
        model = Galeria
        fields = ['titulo', 'imagem']
        widgets = {
            'titulo': forms.TextInput(attrs={
                'class': 'input-glass',
                'placeholder': 'Título da foto',
            }),
            'imagem': forms.FileInput(attrs={
                'class': 'input-glass',
                'accept': 'image/*',
                'data-preview-target': '#preview-foto',
            }),
        }


# ---------------------------------------------------------------------------
# Cursos e Módulos
# ---------------------------------------------------------------------------

class CursoForm(forms.ModelForm):
    """
    MELHORIA: campo 'slug' removido do formulário pois agora é gerado
    automaticamente no model.save(). Adicionados campos descricao e cor_neon.
    """
    class Meta:
        model = Curso
        fields = ['nome', 'descricao', 'imagem_fundo', 'cor_neon']
        widgets = {
            'nome': forms.TextInput(attrs={
                'class': 'input-glass',
                'placeholder': 'Ex: Violão Popular',
            }),
            'descricao': forms.Textarea(attrs={
                'class': 'input-glass',
                'placeholder': 'Descrição do curso...',
                'rows': 3,
            }),
            'imagem_fundo': forms.FileInput(attrs={'class': 'input-glass', 'accept': 'image/*'}),
            'cor_neon': forms.TextInput(attrs={
                'class': 'input-glass',
                'type': 'color',  # Abre seletor de cor no browser
            }),
        }


class ModuloForm(forms.ModelForm):
    class Meta:
        model = Modulo
        fields = ['titulo', 'descricao', 'curso', 'ordem']
        widgets = {
            'titulo': forms.TextInput(attrs={
                'class': 'input-glass',
                'placeholder': 'Ex: Básico I ou Teoria Musical',
            }),
            'descricao': forms.Textarea(attrs={
                'class': 'input-glass',
                'placeholder': 'O que será estudado neste módulo...',
                'rows': 3,
            }),
            'curso': forms.Select(attrs={'class': 'input-glass'}),
            'ordem': forms.NumberInput(attrs={'class': 'input-glass'}),
        }