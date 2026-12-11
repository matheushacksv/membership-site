const PUBLIC_ROUTES = new Set<string>([
  '/login',
  '/register',
  '/forgot-password',
  '/reset-password',
  '/magic',
])

const AUTH_ENTRY_ROUTES = new Set<string>(['/login', '/register'])

export default defineNuxtRouteMiddleware((to) => {
  const access = useCookie<string | null>('access')
  const refresh = useCookie<string | null>('refresh')
  // Access pode expirar (30 min) com refresh ainda válido (7 dias): deixa passar.
  // A camada useApi faz refresh-and-retry na primeira chamada e restaura o access.
  const isAuthenticated = !!access.value || !!refresh.value
  // LP de curso grátis (/lp/<slug>) e verificação de certificado (/verificar/<code>) são
  // públicas e dinâmicas, Set não cobre, checa prefixo.
  const isPublic =
    PUBLIC_ROUTES.has(to.path) || to.path.startsWith('/lp/') || to.path.startsWith('/verificar/')

  if (!isAuthenticated && !isPublic) {
    return navigateTo({ path: '/login', query: { redirect: to.fullPath } })
  }

  // /login?voltar=<url>: vindo de um app (/apps/...). Logado, a página de login renova a
  // sessão e devolve pro app, então não pode ser jogado pra home aqui.
  if (isAuthenticated && AUTH_ENTRY_ROUTES.has(to.path) && !to.query.voltar) {
    return navigateTo('/')
  }
})
