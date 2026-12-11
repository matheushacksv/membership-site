// `voltar` vem de apps servidos pelo backend em /apps/* (fora do Nuxt): exige reload de
// página inteira. Só aceita o próprio domínio (ou o da API, no dev são portas diferentes);
// relativo resolve contra a origem da API, que é quem serve /apps.
export const safeReturnUrl = (raw: unknown, apiBase: string): string | null => {
  if (typeof raw !== 'string' || !raw) return null
  try {
    const apiOrigin = new URL(apiBase, window.location.origin).origin
    const url = new URL(raw, apiOrigin)
    if (url.protocol !== 'https:' && url.protocol !== 'http:') return null
    if (url.origin !== window.location.origin && url.origin !== apiOrigin) return null
    return url.href
  } catch {
    return null
  }
}
