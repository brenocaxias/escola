import shutil
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Aluno, Curso, Material, Modulo, converter_para_embed

MEDIA_TESTE = tempfile.mkdtemp()


@override_settings(
    MEDIA_ROOT=MEDIA_TESTE,
    STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    },
)
class BaseTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TESTE, ignore_errors=True)

    def setUp(self):
        self.curso = Curso.objects.create(nome='Violão', descricao='x')
        self.outro_curso = Curso.objects.create(nome='Flauta', descricao='x')
        self.modulo = Modulo.objects.create(curso=self.curso, titulo='Básico')

        self.coordenador = User.objects.create_user('coord', password='senha123', is_staff=True)

        self.aluno_user = User.objects.create_user('aluno', password='senha123')
        self.aluno = Aluno.objects.create(user=self.aluno_user)
        self.aluno.cursos_matriculados.add(self.curso)

        self.material = Material.objects.create(
            modulo=self.modulo, titulo='Partitura', tipo='pdf',
            arquivo=SimpleUploadedFile('partitura.pdf', b'%PDF-1.4 teste', content_type='application/pdf'),
        )


class AcessoCursoTests(BaseTestCase):
    def test_aluno_matriculado_ve_curso(self):
        self.client.force_login(self.aluno_user)
        resp = self.client.get(reverse('detalhe_curso', args=[self.curso.slug]))
        self.assertEqual(resp.status_code, 200)

    def test_aluno_nao_matriculado_recebe_acesso_negado(self):
        self.client.force_login(self.aluno_user)
        resp = self.client.get(reverse('detalhe_curso', args=[self.outro_curso.slug]))
        self.assertEqual(resp.status_code, 403)
        self.assertContains(resp, 'Flauta', status_code=403)

    def test_coordenador_staff_ve_qualquer_curso(self):
        self.client.force_login(self.coordenador)
        resp = self.client.get(reverse('detalhe_curso', args=[self.outro_curso.slug]))
        self.assertEqual(resp.status_code, 200)

    def test_coordenador_staff_ve_todos_os_cursos_no_index(self):
        self.client.force_login(self.coordenador)
        resp = self.client.get(reverse('index'))
        self.assertEqual(len(resp.context['cursos']), 2)

    def test_login_sucesso_redireciona_coordenador_para_painel(self):
        self.client.force_login(self.coordenador)
        resp = self.client.get(reverse('login_sucesso'))
        self.assertRedirects(resp, reverse('painel_coordenador'))


class PainelPermissaoTests(BaseTestCase):
    def test_aluno_recebe_403_no_painel(self):
        self.client.force_login(self.aluno_user)
        resp = self.client.get(reverse('painel_coordenador'))
        self.assertEqual(resp.status_code, 403)

    def test_anonimo_vai_para_login(self):
        resp = self.client.get(reverse('painel_coordenador'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('login'), resp.url)

    def test_coordenador_staff_envia_material(self):
        self.client.force_login(self.coordenador)
        resp = self.client.post(reverse('upload_material'), {
            'titulo': 'Vídeo aula',
            'tipo': 'link',
            'modulo': self.modulo.id,
            'link_externo': 'https://youtu.be/abc123',
        })
        self.assertRedirects(resp, reverse('painel_coordenador'))
        self.assertTrue(Material.objects.filter(titulo='Vídeo aula').exists())

    def test_editar_material_renderiza(self):
        self.client.force_login(self.coordenador)
        resp = self.client.get(reverse('editar_material', args=[self.material.id]))
        self.assertEqual(resp.status_code, 200)


class EditarAlunoTests(BaseTestCase):
    def _dados(self, **extra):
        dados = {
            'username': 'aluno',
            'first_name': 'Novo Nome',
            'email': 'aluno@exemplo.com',
            'cursos': [self.curso.id, self.outro_curso.id],
        }
        dados.update(extra)
        return dados

    def test_editar_sem_senha_mantem_senha_e_salva_cursos(self):
        self.client.force_login(self.coordenador)
        resp = self.client.post(reverse('editar_aluno', args=[self.aluno_user.id]), self._dados())
        self.assertRedirects(resp, reverse('painel_coordenador'))

        self.aluno_user.refresh_from_db()
        self.assertEqual(self.aluno_user.first_name, 'Novo Nome')
        self.assertTrue(self.aluno_user.check_password('senha123'))
        self.assertEqual(self.aluno.cursos_matriculados.count(), 2)

    def test_editar_com_senha_grava_hash(self):
        self.client.force_login(self.coordenador)
        self.client.post(
            reverse('editar_aluno', args=[self.aluno_user.id]),
            self._dados(password='nova-senha-456', password2='nova-senha-456'),
        )
        self.aluno_user.refresh_from_db()
        self.assertNotEqual(self.aluno_user.password, 'nova-senha-456')
        self.assertTrue(self.aluno_user.check_password('nova-senha-456'))

    def test_form_pre_preenche_cursos(self):
        self.client.force_login(self.coordenador)
        resp = self.client.get(reverse('editar_aluno', args=[self.aluno_user.id]))
        self.assertEqual(list(resp.context['form'].fields['cursos'].initial), [self.curso])


class ServirMaterialTests(BaseTestCase):
    def test_aluno_matriculado_recebe_pdf(self):
        self.client.force_login(self.aluno_user)
        resp = self.client.get(reverse('servir_material', args=[self.material.id]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        self.assertEqual(b''.join(resp.streaming_content), b'%PDF-1.4 teste')

    def test_aluno_nao_matriculado_recebe_404(self):
        outro = User.objects.create_user('outro', password='x')
        Aluno.objects.create(user=outro)
        self.client.force_login(outro)
        resp = self.client.get(reverse('servir_material', args=[self.material.id]))
        self.assertEqual(resp.status_code, 404)


class EmbedTests(TestCase):
    def test_conversoes(self):
        self.assertEqual(converter_para_embed('https://www.youtube.com/watch?v=abc&t=1'),
                         'https://www.youtube.com/embed/abc')
        self.assertEqual(converter_para_embed('https://youtu.be/abc?si=x'),
                         'https://www.youtube.com/embed/abc')
        self.assertEqual(converter_para_embed('https://youtube.com/shorts/abc'),
                         'https://www.youtube.com/embed/abc')
        self.assertEqual(converter_para_embed('https://drive.google.com/file/d/1/view'),
                         'https://drive.google.com/file/d/1/preview')
        self.assertEqual(converter_para_embed(''), '')
