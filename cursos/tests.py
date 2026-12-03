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


class LayoutTests(BaseTestCase):
    def test_home_lista_cursos_com_link(self):
        resp = self.client.get(reverse('home'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, reverse('detalhe_curso', args=[self.curso.slug]))
        self.assertContains(resp, 'cursos/css/emg.css')
        self.assertContains(resp, 'Área do Aluno')

    def test_navbar_mostra_painel_apenas_para_coordenador(self):
        self.client.force_login(self.aluno_user)
        self.assertNotContains(self.client.get(reverse('home')), reverse('painel_coordenador'))
        self.client.force_login(self.coordenador)
        self.assertContains(self.client.get(reverse('home')), reverse('painel_coordenador'))

    def test_mensagem_aparece_uma_vez_no_painel(self):
        self.client.force_login(self.coordenador)
        resp = self.client.post(
            reverse('excluir_material', args=[self.material.id]), follow=True,
        )
        self.assertContains(resp, 'Material excluído.', count=1)
        self.assertContains(resp, 'alert-success')


class AreaAlunoTests(BaseTestCase):
    def test_login_mostra_erro_e_preserva_next(self):
        destino = reverse('detalhe_curso', args=[self.curso.slug])
        resp = self.client.post(reverse('login'), {
            'username': 'aluno', 'password': 'errada', 'next': destino,
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'form-error')
        self.assertContains(resp, f'name="next" value="{destino}"')

    def test_login_com_next_volta_para_o_curso(self):
        destino = reverse('detalhe_curso', args=[self.curso.slug])
        resp = self.client.post(reverse('login'), {
            'username': 'aluno', 'password': 'senha123', 'next': destino,
        })
        self.assertRedirects(resp, destino)

    def test_index_mostra_contagens_e_selo(self):
        self.client.force_login(self.aluno_user)
        resp = self.client.get(reverse('index'))
        curso = resp.context['cursos'][0]
        self.assertEqual((curso.total_modulos, curso.total_materiais), (1, 1))
        self.assertContains(resp, 'Matriculado')
        self.assertNotContains(resp, 'Flauta')

    def test_detalhe_usa_proxy_para_visualizar_e_baixar(self):
        Material.objects.create(modulo=self.modulo, titulo='Aula YT', tipo='link',
                                link_externo='https://youtu.be/xyz')
        self.client.force_login(self.aluno_user)
        resp = self.client.get(reverse('detalhe_curso', args=[self.curso.slug]))
        url = reverse('servir_material', args=[self.material.id])
        self.assertContains(resp, f'href="{url}"')
        self.assertContains(resp, f'href="{url}?download=1"')
        self.assertContains(resp, 'https://www.youtube.com/embed/xyz')
        self.assertContains(resp, 'tipo-youtube')

    def test_download_forca_attachment(self):
        self.client.force_login(self.aluno_user)
        url = reverse('servir_material', args=[self.material.id])
        self.assertTrue(self.client.get(url + '?download=1')['Content-Disposition'].startswith('attachment'))
        self.assertTrue(self.client.get(url)['Content-Disposition'].startswith('inline'))

    def test_tipo_exibicao(self):
        def m(**kw):
            return Material(modulo=self.modulo, titulo='x', **kw)
        self.assertEqual(m(tipo='link', link_externo='https://youtube.com/watch?v=1').tipo_exibicao, 'youtube')
        self.assertEqual(m(tipo='link', link_externo='https://drive.google.com/file/d/1/view').tipo_exibicao, 'drive')
        self.assertEqual(m(tipo='pdf', link_externo='https://exemplo.com/a.pdf').tipo_exibicao, 'link')
        self.assertEqual(self.material.tipo_exibicao, 'pdf')


class GestaoTests(BaseTestCase):
    def test_todas_as_telas_de_gestao_renderizam(self):
        self.client.force_login(self.coordenador)
        urls = [
            reverse('painel_coordenador'),
            reverse('cadastrar_aluno'),
            reverse('editar_aluno', args=[self.aluno_user.id]),
            reverse('cadastrar_curso'),
            reverse('cadastrar_modulo'),
            reverse('upload_material'),
            reverse('editar_material', args=[self.material.id]),
            reverse('gerenciar_galeria'),
        ]
        for url in urls:
            with self.subTest(url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'input-glass')

    def test_painel_metricas_e_exclusao_sem_js_inline(self):
        self.material.titulo = "Partitura d'O Guarani"
        self.material.save()
        self.client.force_login(self.coordenador)
        resp = self.client.get(reverse('painel_coordenador'))
        self.assertEqual(resp.context['total_alunos'], 1)
        self.assertEqual(resp.context['total_materiais'], 1)
        self.assertNotContains(resp, 'onsubmit=')
        self.assertContains(resp, 'data-confirm="Excluir o material “Partitura d&#x27;O Guarani”?')
        self.assertContains(resp, 'id="confirm-dialog"')

    def test_painel_busca_por_email(self):
        self.aluno_user.email = 'fulano@exemplo.com'
        self.aluno_user.save()
        self.client.force_login(self.coordenador)
        resp = self.client.get(reverse('painel_coordenador'), {'search': 'fulano@'})
        self.assertEqual(list(resp.context['alunos']), [self.aluno_user])

    def test_atalhos_preenchem_curso_e_modulo(self):
        self.client.force_login(self.coordenador)
        resp = self.client.get(reverse('cadastrar_modulo'), {'curso': self.curso.id})
        self.assertEqual(str(resp.context['form']['curso'].value()), str(self.curso.id))
        resp = self.client.get(reverse('upload_material'), {'modulo': self.modulo.id})
        self.assertEqual(str(resp.context['form']['modulo'].value()), str(self.modulo.id))

    def test_erro_de_formulario_aparece_destacado(self):
        self.client.force_login(self.coordenador)
        resp = self.client.post(reverse('upload_material'), {'titulo': 'Sem nada', 'tipo': 'pdf', 'modulo': self.modulo.id})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'form-error')
        self.assertContains(resp, 'Forneça um arquivo ou um link externo')

    def test_css_e_js_tem_versao_para_evitar_cache_antigo(self):
        resp = self.client.get(reverse('home'))
        self.assertRegex(resp.content.decode(), r'cursos/css/emg\.css\?v=\d+')
        self.assertRegex(resp.content.decode(), r'cursos/js/emg\.js\?v=\d+')

    def test_dialogo_de_confirmacao_so_para_staff(self):
        self.client.force_login(self.aluno_user)
        self.assertNotContains(self.client.get(reverse('home')), 'id="confirm-dialog"')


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
