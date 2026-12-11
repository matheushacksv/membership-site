<script setup lang="ts">
import { ExternalLink, Loader2 } from 'lucide-vue-next'

const props = defineProps<{ url: string; name: string }>()

const config = useRuntimeConfig()

// /apps é servido pelo backend: no prod é o mesmo domínio; no dev, a porta da API.
const src = computed(() => {
  let origin = ''
  try {
    origin = new URL(config.public.apiBase as string).origin
  } catch { /* fica relativo */ }
  return `${origin}${props.url}`
})

const frame = ref<HTMLIFrameElement | null>(null)
const loaded = ref(false)
const height = ref<number | null>(null) // null = altura fixa (sem acesso ao conteúdo)

let observer: ResizeObserver | null = null
const stop = () => {
  observer?.disconnect()
  observer = null
}

const attach = () => {
  stop()
  try {
    const doc = frame.value?.contentDocument
    const body = doc?.body
    if (!body) throw new Error('sem acesso')
    // Mede o <body>, não o <html>: o scrollHeight do <html> nunca é menor que a altura
    // do próprio iframe, então a altura só cresceria e nunca voltaria a diminuir.
    const fit = () => {
      const cs = doc.defaultView?.getComputedStyle(body)
      const margins = cs ? parseFloat(cs.marginTop) + parseFloat(cs.marginBottom) : 0
      height.value = Math.max(Math.ceil(body.getBoundingClientRect().height + margins), 200)
    }
    fit()
    observer = new ResizeObserver(fit)
    observer.observe(body)
  } catch {
    height.value = null // origem diferente (dev com portas distintas)
  }
}

const onLoad = () => {
  loaded.value = true
  attach()
}

// O iframe vem do SSR e pode terminar de carregar antes da hidratação ligar o @load:
// nesse caso o evento já passou e o loader ficaria girando pra sempre.
onMounted(() => {
  try {
    const doc = frame.value?.contentDocument
    if (doc?.readyState === 'complete' && doc.location.href !== 'about:blank') onLoad()
  } catch {
    onLoad() // origem diferente: não dá pra saber, assume carregado (o @load ainda religa)
  }
})

onBeforeUnmount(stop)
</script>

<template>
  <section class="space-y-2">
    <div class="flex justify-end">
      <a
        :href="src"
        target="_blank"
        rel="noopener"
        class="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-orange-500 hover:bg-orange-400 text-white text-xs font-bold uppercase tracking-wider transition-colors"
      >
        <ExternalLink class="w-3.5 h-3.5" />
        Abrir em tela cheia
      </a>
    </div>
    <div class="relative rounded-xl overflow-hidden border border-white/10 bg-white/[0.02]">
      <div v-if="!loaded" class="absolute inset-0 flex items-center justify-center min-h-40">
        <Loader2 class="w-6 h-6 text-orange-500 animate-spin" />
      </div>
      <iframe
        ref="frame"
        :src="src"
        :title="name"
        allow="clipboard-write"
        class="block w-full border-0"
        :class="loaded ? '' : 'min-h-40'"
        :style="{ height: height != null ? `${height}px` : 'min(85vh, 900px)' }"
        :scrolling="height != null ? 'no' : 'auto'"
        @load="onLoad"
      />
    </div>
  </section>
</template>
