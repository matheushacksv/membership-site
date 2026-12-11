// Texto copiado pelo botão "Instrução para LLM" em Admin → Apps. É o contrato do recurso:
// se mudar algo em backend/webapps (limites, rotas, status), atualize aqui também.
export const buildWebAppLlmPrompt = (origin: string) => `Preciso que você crie (ou adapte) um app web para rodar dentro da nossa área de membros. Siga estas regras à risca: a plataforma só aceita apps que cumprem este formato.

## Como o app é publicado
- A equipe sobe um arquivo .zip no painel admin. A plataforma serve os arquivos em ${origin}/apps/<endereco-do-app>/ (o endereço é escolhido no painel).
- O .zip precisa ter um index.html na raiz (ou dentro de uma única pasta, que é removida). Ele é a página inicial.
- Só arquivos estáticos: HTML, CSS, JS, imagens, fontes, JSON. Não existe servidor seu: nada de PHP, Node, Python ou banco próprio.
- Limites: zip até 20 MB, até 500 arquivos, 50 MB descompactado.
- Use caminhos RELATIVOS para os próprios arquivos (ex.: "app.js", "img/logo.png"), nunca "/app.js", porque o app não fica na raiz do domínio.
- Bibliotecas externas por CDN (https) funcionam. Pode ser HTML/JS puro ou um build estático (Vite/React/Vue) com base relativa ("./").
- Para navegar entre telas, use rotas por hash (#tela-1). Rotas por caminho (/apps/x/tela-1) dão 404, porque não há fallback para o index.html.
- Só alunos logados com acesso ao curso vinculado conseguem abrir o app. A plataforma cuida disso antes de entregar qualquer arquivo: o app não precisa de tela de login.
- Precisa funcionar bem no celular.
- O app aparece EMBUTIDO na página da aula (iframe do mesmo domínio), abaixo do vídeo, e também pode ser aberto em tela cheia. Por isso:
  - Layout fluido, que funcione de 320px até ~1100px de largura.
  - Não use height: 100vh nem elementos position: fixed que dependam da janela inteira: dentro do iframe a altura acompanha o conteúdo.
  - A aula pode abrir o app numa tela específica (ex.: ${origin}/apps/<endereco-do-app>/#exercicio-2). Leia o hash na carga da página e reaja ao evento hashchange.

## Como salvar os dados do aluno
Cada aluno tem UM documento JSON por app, guardado na plataforma. O app lê e grava esse documento inteiro.

Descubra o endereço do app pela URL, para o mesmo zip funcionar em qualquer endereço:
  const slug = location.pathname.split('/')[2]
  const API = '/api/apps/' + slug + '/state'

Ler (ao abrir o app):
  const r = await fetch(API, { credentials: 'include', cache: 'no-store' })
  - 200: corpo é o JSON salvo da última vez
  - 204: primeiro acesso, ainda não há nada salvo (comece com o estado vazio)
  - 401: a sessão expirou: redirecione para o login (abaixo)
  - 403: o aluno não tem acesso a este app: mostre uma mensagem, NÃO redirecione
  - outros: mostre erro com botão "Tentar de novo"

Gravar (substitui o documento inteiro):
  await fetch(API, {
    method: 'PUT',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(estado)
  })
  - 204: salvo
  - 401: sessão expirou: redirecione para o login
  - 413: passou de 1 MB
  - 400/415: JSON inválido ou sem o Content-Type application/json (obrigatório)

Regras de gravação:
- Máximo 1 MB por aluno. Guarde só dados (respostas, notas, listas), nunca imagens em base64.
- Agrupe as gravações (debounce de ~1 s depois da última alteração) em vez de gravar a cada tecla.
- Ao fechar/ocultar a página (evento visibilitychange), grave o que estiver pendente com fetch(..., { keepalive: true }) se o corpo tiver menos de 60 KB.
- Vale a última gravação: se o aluno usar dois aparelhos ao mesmo tempo, o último a salvar vence. Não tente mesclar.
- Coloque um campo "version" no JSON para conseguir migrar o formato em versões futuras do app.
- O servidor é a fonte da verdade. localStorage só pode ser cache/rascunho, nunca o único lugar dos dados.
- Mostre ao aluno o estado da gravação ("Salvando…", "Salvo", "Erro ao salvar, tentando de novo").

Login (só no 401):
  window.top.location.href = '/login?voltar=' + encodeURIComponent(location.href)
O login devolve o aluno exatamente para a mesma tela, inclusive o #hash. Antes de redirecionar, guarde no localStorage o que ainda não foi salvo e reenvie ao voltar.

## O que NÃO fazer
- Não chame nenhuma outra rota /api/ da plataforma: só a do estado acima é suportada para apps.
- Não leia nem grave cookies, e não mande header Authorization: o login vai sozinho com credentials: 'include'.
- Não use service worker nem tente virar PWA instalável.

## Para testar fora da plataforma
Coloque um modo de desenvolvimento: quando a página for aberta via file:// ou localhost, troque a API por localStorage, com a mesma interface (ler devolve o JSON ou nada; gravar substitui). Assim dá para testar sem subir o zip.

## O que me entregar
1. A estrutura de arquivos do zip, com index.html na raiz.
2. O código completo de cada arquivo.
3. Um resumo do formato do JSON salvo (os campos e o que cada um guarda).
`
