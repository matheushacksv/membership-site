import io
import json
import zipfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from ninja_jwt.tokens import RefreshToken

from courses.models import Course
from enrollments.models import CourseEnrollment
from webapps.models import WebApp, WebAppState
from webapps.services import ZipError, extract_zip, replace_files

User = get_user_model()
FRONT = 'https://cursos.example.com'


def make_zip(files: dict[str, bytes | str]) -> io.BytesIO:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    buf.seek(0)
    return buf


class ExtractZipTests(TestCase):
    def test_index_na_raiz(self):
        files = extract_zip(make_zip({'index.html': '<h1>oi</h1>', 'js/app.js': 'x'}))
        self.assertEqual(sorted(f.path for f in files), ['index.html', 'js/app.js'])

    def test_remove_pasta_unica_do_topo(self):
        files = extract_zip(make_zip({'kit/index.html': 'a', 'kit/config.js': 'b'}))
        self.assertEqual(sorted(f.path for f in files), ['config.js', 'index.html'])

    def test_ignora_lixo_do_mac(self):
        files = extract_zip(make_zip({
            'index.html': 'a', '__MACOSX/._index.html': 'x', '.DS_Store': 'x',
        }))
        self.assertEqual([f.path for f in files], ['index.html'])

    def test_sem_index_falha(self):
        with self.assertRaisesMessage(ZipError, 'index.html'):
            extract_zip(make_zip({'app.js': 'x'}))

    def test_path_traversal_falha(self):
        with self.assertRaisesMessage(ZipError, 'Caminho inválido'):
            extract_zip(make_zip({'index.html': 'a', '../../etc/passwd': 'x'}))

    def test_nao_e_zip(self):
        with self.assertRaisesMessage(ZipError, 'não é um .zip'):
            extract_zip(io.BytesIO(b'isso nao e zip'))


@override_settings(FRONTEND_URL=FRONT)
class WebAppAccessTests(TestCase):
    def setUp(self):
        self.course = Course.objects.create(name='Kit')
        self.app = WebApp.objects.create(slug='kit', name='Kit', course=self.course)
        replace_files(self.app, extract_zip(make_zip({
            'index.html': '<h1>kit</h1>', 'config.js': 'window.X=1',
        })))
        self.aluno = User.objects.create_user(email='aluno@test.com', password='x')
        self.outro = User.objects.create_user(email='outro@test.com', password='x')
        CourseEnrollment.objects.create(user=self.aluno, course=self.course, is_active=True)

    def login(self, user, which='access'):
        refresh = RefreshToken.for_user(user)
        self.client.cookies['access' if which == 'access' else 'refresh'] = (
            str(refresh.access_token) if which == 'access' else str(refresh)
        )

    # ---- arquivos
    def test_anonimo_vai_pro_login_com_voltar(self):
        r = self.client.get('/apps/kit/?x=1')
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], f'{FRONT}/login?voltar=%2Fapps%2Fkit%2F%3Fx%3D1')

    def test_sem_barra_redireciona(self):
        r = self.client.get('/apps/kit')
        self.assertEqual((r.status_code, r['Location']), (302, '/apps/kit/'))

    def test_matriculado_recebe_index_e_assets(self):
        self.login(self.aluno)
        r = self.client.get('/apps/kit/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, b'<h1>kit</h1>')
        self.assertTrue(r['Content-Type'].startswith('text/html'))
        r = self.client.get('/apps/kit/config.js')
        self.assertTrue(r['Content-Type'].startswith('text/javascript'))

    def test_x_frame_options_sameorigin(self):
        self.login(self.aluno)
        self.assertEqual(self.client.get('/apps/kit/')['X-Frame-Options'], 'SAMEORIGIN')
        self.assertEqual(self.client.get('/apps/kit/nao-existe.js')['X-Frame-Options'], 'SAMEORIGIN')
        self.assertEqual(self.client.get('/apps/outro/')['X-Frame-Options'], 'SAMEORIGIN')

    def test_etag_devolve_304(self):
        self.login(self.aluno)
        etag = self.client.get('/apps/kit/')['ETag']
        r = self.client.get('/apps/kit/', HTTP_IF_NONE_MATCH=etag)
        self.assertEqual(r.status_code, 304)

    def test_refresh_cookie_basta(self):
        self.login(self.aluno, which='refresh')
        self.assertEqual(self.client.get('/apps/kit/').status_code, 200)

    def test_sem_matricula_403(self):
        self.login(self.outro)
        self.assertEqual(self.client.get('/apps/kit/').status_code, 403)

    def test_matricula_expirada_403(self):
        CourseEnrollment.objects.filter(user=self.aluno).update(
            expires_at=timezone.now() - timedelta(days=1)
        )
        self.login(self.aluno)
        self.assertEqual(self.client.get('/apps/kit/').status_code, 403)

    def test_app_sem_curso_libera_qualquer_logado(self):
        self.app.course = None
        self.app.save()
        self.login(self.outro)
        self.assertEqual(self.client.get('/apps/kit/').status_code, 200)

    def test_inativo_404_pro_aluno_e_staff_ve(self):
        self.app.is_active = False
        self.app.save()
        self.login(self.aluno)
        self.assertEqual(self.client.get('/apps/kit/').status_code, 404)
        staff = User.objects.create_user(email='s@test.com', password='x')
        staff.is_staff = True
        staff.save()
        self.login(staff)
        self.assertEqual(self.client.get('/apps/kit/').status_code, 200)

    def test_arquivo_inexistente_404(self):
        self.login(self.aluno)
        self.assertEqual(self.client.get('/apps/kit/nada.js').status_code, 404)

    # ---- estado
    def test_state_anonimo_401(self):
        self.assertEqual(self.client.get('/api/apps/kit/state').status_code, 401)

    def test_state_sem_matricula_403(self):
        self.login(self.outro)
        self.assertEqual(self.client.get('/api/apps/kit/state').status_code, 403)

    def test_state_primeiro_acesso_204_depois_grava_e_le(self):
        self.login(self.aluno)
        self.assertEqual(self.client.get('/api/apps/kit/state').status_code, 204)
        body = {'team': ['Ana'], 'attempts': [{'nota': 8}]}
        r = self.client.put('/api/apps/kit/state', json.dumps(body), content_type='application/json')
        self.assertEqual(r.status_code, 204)
        r = self.client.get('/api/apps/kit/state')
        self.assertEqual((r.status_code, r.json()), (200, body))
        self.assertEqual(r['Cache-Control'], 'no-store')
        # PUT substitui o documento inteiro
        self.client.put('/api/apps/kit/state', '{"v":2}', content_type='application/json')
        self.assertEqual(self.client.get('/api/apps/kit/state').json(), {'v': 2})
        self.assertEqual(WebAppState.objects.count(), 1)

    def test_state_aceita_bearer(self):
        token = str(RefreshToken.for_user(self.aluno).access_token)
        r = self.client.get('/api/apps/kit/state', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(r.status_code, 204)

    def test_state_exige_json(self):
        self.login(self.aluno)
        r = self.client.put('/api/apps/kit/state', 'a=1', content_type='application/x-www-form-urlencoded')
        self.assertEqual(r.status_code, 415)

    def test_state_json_invalido_400(self):
        self.login(self.aluno)
        r = self.client.put('/api/apps/kit/state', '{nope', content_type='application/json')
        self.assertEqual(r.status_code, 400)

    def test_state_maior_que_1mb_413(self):
        self.login(self.aluno)
        big = json.dumps({'x': 'a' * (1024 * 1024)})
        r = self.client.put('/api/apps/kit/state', big, content_type='application/json')
        self.assertEqual(r.status_code, 413)


class WebAppAdminTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(email='staff@test.com', password='x')
        self.staff.is_staff = True
        self.staff.save()
        self.auth = {'HTTP_AUTHORIZATION': f'Bearer {RefreshToken.for_user(self.staff).access_token}'}
        self.course = Course.objects.create(name='Kit')

    def _create(self, **over):
        data = {
            'name': 'Kit de Treinos', 'slug': 'kit-treinos', 'course_id': self.course.id,
            'file': make_zip({'pasta/index.html': 'oi', 'pasta/config.js': 'x'}),
        }
        data['file'].name = 'kit.zip'
        data.update(over)
        return self.client.post('/api/admin/apps', data, **self.auth)

    def test_cria_lista_e_troca_zip(self):
        r = self._create()
        self.assertEqual(r.status_code, 201, r.content)
        app = r.json()
        self.assertEqual((app['file_count'], app['course_name']), (2, 'Kit'))

        listed = self.client.get('/api/admin/apps', **self.auth).json()
        self.assertEqual([a['slug'] for a in listed], ['kit-treinos'])

        z = make_zip({'index.html': 'v2'})
        z.name = 'v2.zip'
        r = self.client.post(f'/api/admin/apps/{app["id"]}/upload', {'file': z}, **self.auth)
        self.assertEqual(r.json()['file_count'], 1)
        files = self.client.get(f'/api/admin/apps/{app["id"]}/files', **self.auth).json()
        self.assertEqual([f['path'] for f in files], ['index.html'])

    def test_slug_invalido_ou_repetido(self):
        self.assertEqual(self._create(slug='Kit Treinos').status_code, 400)
        self.assertEqual(self._create().status_code, 201)
        r = self._create()
        self.assertEqual(r.status_code, 400)
        self.assertIn('Já existe', r.json()['detail'])

    def test_zip_sem_index_400(self):
        z = make_zip({'a.js': 'x'})
        z.name = 'a.zip'
        r = self._create(file=z)
        self.assertEqual(r.status_code, 400)
        self.assertIn('index.html', r.json()['detail'])
        self.assertFalse(WebApp.objects.exists())

    def test_patch_tira_curso_e_desativa(self):
        app_id = self._create().json()['id']
        r = self.client.patch(
            f'/api/admin/apps/{app_id}', {'clear_course': True, 'is_active': False},
            content_type='application/json', **self.auth,
        )
        self.assertEqual((r.json()['course_id'], r.json()['is_active']), (None, False))

    def test_delete(self):
        app_id = self._create().json()['id']
        self.assertEqual(self.client.delete(f'/api/admin/apps/{app_id}', **self.auth).status_code, 204)
        self.assertFalse(WebApp.objects.exists())

    def test_aluno_nao_administra(self):
        aluno = User.objects.create_user(email='a@test.com', password='x')
        auth = {'HTTP_AUTHORIZATION': f'Bearer {RefreshToken.for_user(aluno).access_token}'}
        self.assertEqual(self.client.get('/api/admin/apps', **auth).status_code, 403)
