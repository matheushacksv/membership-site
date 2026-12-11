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
    if (!doc?.documentElement) throw new Error('sem acesso')
    const root = doc.documentElement
    const fit = () => { height.value = Math.max(root.scrollHeight, 200) }
    fit()
    observer = new ResizeObserver(fit)
    observer.observe(root)
  } catch {
    height.value = null // origem diferente (dev com portas distintas)
  }
}

const onLoad = () => {
  loaded.value = true
  attach()
}

onBeforeUnmount(stop)
</script>

<template>
  <section class="space-y-2">
    <div class="flex justify-end">
      <a
        :href="src"
        target="_blank"
        rel="noopener"
        class="inline-flex items-center gap-1 text-xs text-neutral-500 hover:text-orange-300"
      >
        Abrir em tela cheia
        <ExternalLink class="w-3 h-3" />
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
