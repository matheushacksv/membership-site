<script setup lang="ts">
import {
  Bot, Copy, ExternalLink, Eye, EyeOff, FileArchive, Loader2, Pencil, Plus, Trash2, Upload,
} from 'lucide-vue-next'
import type { AdminCourse, WebAppItem } from '~/composables/useAdmin'

definePageMeta({ layout: 'admin', middleware: 'admin' })
useHead({ title: 'Apps | Admin' })

const admin = useAdmin()
const toast = useToast()
const config = useRuntimeConfig()

const MAX_ZIP_MB = 20

const { data: apps, pending, refresh } = await useAsyncData('admin-webapps', () => admin.listWebApps())
const { data: courses } = await useAsyncData('admin-webapps-courses', () => admin.listCourses())

// /apps é servido pelo backend: no prod é o mesmo domínio; no dev, a porta da API.
const origin = computed(() => {
  try {
    return new URL(config.public.apiBase as string).origin
  } catch {
    return ''
  }
})
const appUrl = (a: WebAppItem) => `${origin.value}/apps/${a.slug}/`

const fmtSize = (n: number) =>
  n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`
const fmtDate = (d: string | null) =>
  d ? new Date(d).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }) : '-'

const copy = async (text: string, okMsg: string, promptMsg: string) => {
  try {
    await navigator.clipboard.writeText(text)
    toast.success(okMsg)
  } catch {
    window.prompt(promptMsg, text) // contexto não-seguro: copiar manual
  }
}

const copyPrompt = () =>
  copy(
    buildWebAppLlmPrompt(origin.value || 'https://seu-dominio'),
    'Instrução copiada. Cole na conversa com a LLM.',
    'Copie a instrução:',
  )

const validZip = (f: File | undefined | null): f is File => {
  if (!f) return false
  if (!f.name.toLowerCase().endsWith('.zip')) {
    toast.error('Envie um arquivo .zip')
    return false
  }
  if (f.size > MAX_ZIP_MB * 1024 * 1024) {
    toast.error(`Máximo ${MAX_ZIP_MB} MB`)
    return false
  }
  return true
}

// ---------------------------------------------------------------- criar
const showCreate = ref(false)
const creating = ref(false)
const form = reactive({ name: '', slug: '', course_id: '' as number | '', is_active: true })
const slugTouched = ref(false)
const zip = ref<File | null>(null)

const slugify = (s: string) =>
  s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60)

watch(() => form.name, (n) => {
  if (!slugTouched.value) form.slug = slugify(n)
})

const openCreate = () => {
  Object.assign(form, { name: '', slug: '', course_id: '', is_active: true })
  slugTouched.value = false
  zip.value = null
  showCreate.value = true
}

const onPickCreate = (e: Event) => {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (validZip(f)) zip.value = f
}

const submit = async () => {
  if (!zip.value) return toast.error('Escolha o .zip do app')
  creating.value = true
  try {
    const fd = new FormData()
    fd.append('file', zip.value)
    fd.append('name', form.name)
    fd.append('slug', form.slug)
    if (form.course_id) fd.append('course_id', String(form.course_id))
    fd.append('is_active', String(form.is_active))
    await admin.createWebApp(fd)
    toast.success('App publicado')
    showCreate.value = false
    await refresh()
  } catch (e: any) {
    toast.error(e?.data?.detail || 'Falha ao criar app')
  } finally {
    creating.value = false
  }
}

// ---------------------------------------------------------------- ações por app
const busyId = ref<number | null>(null)

const run = async (a: WebAppItem, fn: () => Promise<unknown>, ok?: string, fail = 'Falha ao atualizar') => {
  busyId.value = a.id
  try {
    await fn()
    if (ok) toast.success(ok)
    await refresh()
  } catch (e: any) {
    toast.error(e?.data?.detail || fail)
  } finally {
    busyId.value = null
  }
}

const toggleActive = (a: WebAppItem) =>
  run(a, () => admin.updateWebApp(a.id, { is_active: !a.is_active }))

const uploadTarget = ref<WebAppItem | null>(null)
const uploadInput = ref<HTMLInputElement | null>(null)
const pickUpload = (a: WebAppItem) => {
  uploadTarget.value = a
  uploadInput.value?.click()
}
const onPickUpload = (e: Event) => {
  const input = e.target as HTMLInputElement
  const f = input.files?.[0]
  input.value = ''
  const a = uploadTarget.value
  if (!a || !validZip(f)) return
  run(a, () => admin.uploadWebApp(a.id, f), 'Zip atualizado. Os dados dos alunos foram mantidos.', 'Falha ao enviar zip')
}

const remove = (a: WebAppItem) => {
  const extra = a.users_count ? ` Os dados salvos por ${a.users_count} aluno(s) também serão apagados.` : ''
  if (!confirm(`Excluir o app "${a.name}"?${extra}`)) return
  run(a, () => admin.deleteWebApp(a.id), 'App excluído', 'Falha ao excluir')
}

// ---------------------------------------------------------------- editar
const editing = ref<WebAppItem | null>(null)
const editForm = reactive({ name: '', course_id: '' as number | '' })
const savingEdit = ref(false)
const files = ref<{ path: string, size: number }[]>([])

const openEdit = async (a: WebAppItem) => {
  editing.value = a
  editForm.name = a.name
  editForm.course_id = a.course_id ?? ''
  files.value = []
  try {
    files.value = await admin.listWebAppFiles(a.id)
  } catch { /* lista é só informativa */ }
}

const saveEdit = async () => {
  const a = editing.value
  if (!a) return
  savingEdit.value = true
  try {
    await admin.updateWebApp(a.id, editForm.course_id
      ? { name: editForm.name, course_id: Number(editForm.course_id) }
      : { name: editForm.name, clear_course: true })
    toast.success('App atualizado')
    editing.value = null
    await refresh()
  } catch (e: any) {
    toast.error(e?.data?.detail || 'Falha ao salvar')
  } finally {
    savingEdit.value = false
  }
}

const courseOptions = computed(() => (courses.value || []) as AdminCourse[])
</script>

<template>
  <div class="space-y-8">
    <header class="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="text-3xl font-medium tracking-tight">Apps</h1>
        <p class="text-sm text-neutral-500 mt-1">
          Ferramentas web (.zip) que os alunos usam logados, com os dados salvos na plataforma
        </p>
      </div>
      <div class="flex gap-2">
        <button
          type="button"
          class="inline-flex items-center gap-2 px-4 py-2.5 border border-white/10 hover:bg-white/5 text-white font-bold uppercase tracking-wider text-xs rounded-lg transition-colors"
          title="Copia um prompt explicando para uma LLM como o app precisa ser feito"
          @click="copyPrompt"
        >
          <Bot class="w-4 h-4" />
          Instrução para LLM
        </button>
        <button
          type="button"
          class="inline-flex items-center gap-2 px-4 py-2.5 bg-orange-500 hover:bg-orange-400 text-white font-bold uppercase tracking-wider text-xs rounded-lg transition-colors"
          @click="openCreate"
        >
          <Plus class="w-4 h-4" />
          Novo app
        </button>
      </div>
    </header>

    <div class="text-xs text-neutral-400 bg-white/[0.02] border border-white/5 rounded-lg px-4 py-3 space-y-1">
      <p>
        <strong class="text-neutral-300">Como funciona:</strong> o app fica em
        <code class="text-orange-300">/apps/&lt;endereço&gt;/</code> e só abre para quem tem o curso vinculado.
        Para o aluno chegar nele, coloque o link no conteúdo da aula.
      </p>
      <p>
        Para criar um app com IA, clique em <strong class="text-neutral-300">Instrução para LLM</strong> e cole na conversa.
        Suba apenas arquivos de fonte confiável: o app roda dentro da plataforma, logado como o aluno.
      </p>
    </div>

    <input ref="uploadInput" type="file" accept=".zip,application/zip" class="hidden" @change="onPickUpload">

    <div v-if="pending" class="flex justify-center py-16">
      <Loader2 class="w-6 h-6 text-orange-500 animate-spin" />
    </div>

    <div v-else-if="apps?.length" class="space-y-3">
      <div
        v-for="a in apps"
        :key="a.id"
        class="flex flex-wrap items-center gap-4 bg-white/[0.03] border border-white/10 rounded-xl p-4"
      >
        <div class="flex-1 min-w-[240px]">
          <div class="flex items-center gap-2">
            <p class="font-medium text-white truncate">{{ a.name }}</p>
            <span
              :class="[
                'text-[10px] font-bold uppercase tracking-widest px-2 py-0.5 rounded border',
                a.course_name
                  ? 'text-sky-300 border-sky-500/30 bg-sky-500/10'
                  : 'text-amber-300 border-amber-500/30 bg-amber-500/10',
              ]"
            >{{ a.course_name || 'Qualquer aluno logado' }}</span>
          </div>
          <div class="flex items-center gap-1.5 mt-1">
            <a
              :href="appUrl(a)"
              target="_blank"
              rel="noopener"
              class="inline-flex items-center gap-1 text-xs text-neutral-500 hover:text-orange-300 truncate"
            >
              <ExternalLink class="w-3 h-3 shrink-0" />
              <span class="truncate">{{ appUrl(a) }}</span>
            </a>
            <button
              type="button"
              aria-label="Copiar link"
              class="p-1 rounded text-neutral-500 hover:text-white hover:bg-white/5"
              @click="copy(appUrl(a), 'Link copiado', 'Copie o link:')"
            >
              <Copy class="w-3 h-3" />
            </button>
          </div>
          <p class="text-[11px] text-neutral-600 mt-1">
            {{ a.file_count }} arquivo(s) · {{ fmtSize(a.total_size) }} · zip de {{ fmtDate(a.uploaded_at) }}
            · {{ a.users_count }} aluno(s) com dados salvos
          </p>
        </div>

        <div class="flex items-center gap-1.5">
          <button
            type="button"
            :disabled="busyId === a.id"
            class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[10px] font-bold uppercase tracking-widest border border-white/10 text-neutral-300 hover:bg-white/5 disabled:opacity-50"
            @click="pickUpload(a)"
          >
            <Upload class="w-3 h-3" />
            Trocar zip
          </button>
          <button
            type="button"
            :disabled="busyId === a.id"
            :class="[
              'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[10px] font-bold uppercase tracking-widest border transition-colors disabled:opacity-50',
              a.is_active
                ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30 hover:bg-emerald-500/25'
                : 'bg-black/40 text-neutral-400 border-white/10 hover:bg-white/5',
            ]"
            @click="toggleActive(a)"
          >
            <component :is="a.is_active ? Eye : EyeOff" class="w-3 h-3" />
            {{ a.is_active ? 'Ativo' : 'Inativo' }}
          </button>
          <button
            type="button"
            aria-label="Editar"
            :disabled="busyId === a.id"
            class="p-2 rounded-lg text-neutral-500 hover:text-white hover:bg-white/5 disabled:opacity-50"
            @click="openEdit(a)"
          >
            <Pencil class="w-4 h-4" />
          </button>
          <button
            type="button"
            aria-label="Excluir"
            :disabled="busyId === a.id"
            class="p-2 rounded-lg text-neutral-500 hover:text-red-300 hover:bg-white/5 disabled:opacity-50"
            @click="remove(a)"
          >
            <Loader2 v-if="busyId === a.id" class="w-4 h-4 animate-spin" />
            <Trash2 v-else class="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>

    <div v-else class="bg-white/[0.02] border border-white/5 rounded-xl py-16 text-center">
      <p class="text-sm text-neutral-500">
        Nenhum app ainda. Clique em <strong>Novo app</strong> e suba o .zip.
      </p>
    </div>

    <!-- Modal: novo app -->
    <AdminModal :open="showCreate" title="Novo app" @close="showCreate = false">
      <form class="space-y-4" @submit.prevent="submit">
        <div>
          <label class="block text-xs font-bold uppercase tracking-wider text-neutral-400 mb-1.5">Arquivo .zip</label>
          <button
            type="button"
            class="w-full flex items-center gap-3 px-4 py-4 rounded-lg border-2 border-dashed border-white/10 hover:border-white/20 bg-white/[0.02] text-left"
            @click="($refs.createInput as HTMLInputElement)?.click()"
          >
            <FileArchive class="w-5 h-5 text-neutral-400 shrink-0" />
            <span class="text-sm truncate" :class="zip ? 'text-white' : 'text-neutral-500'">
              {{ zip ? `${zip.name} (${fmtSize(zip.size)})` : 'Clique para escolher o .zip' }}
            </span>
          </button>
          <input ref="createInput" type="file" accept=".zip,application/zip" class="hidden" @change="onPickCreate">
          <p class="mt-1.5 text-xs text-neutral-500">
            Precisa ter um <code>index.html</code> na raiz. Máximo {{ MAX_ZIP_MB }} MB.
          </p>
        </div>

        <div>
          <label class="block text-xs font-bold uppercase tracking-wider text-neutral-400 mb-1.5">Nome</label>
          <input
            v-model="form.name"
            type="text"
            required
            placeholder="Ex: Kit de Treinos"
            class="w-full px-4 py-2.5 bg-white/5 border border-white/10 rounded-lg text-sm text-white focus:border-orange-500/50 focus:outline-none"
          >
        </div>

        <div>
          <label class="block text-xs font-bold uppercase tracking-wider text-neutral-400 mb-1.5">Endereço</label>
          <div class="flex items-center rounded-lg bg-white/5 border border-white/10 focus-within:border-orange-500/50">
            <span class="pl-4 text-sm text-neutral-500 whitespace-nowrap">/apps/</span>
            <input
              v-model="form.slug"
              type="text"
              required
              pattern="[a-z0-9]+(-[a-z0-9]+)*"
              maxlength="60"
              placeholder="kit-treinos"
              class="flex-1 min-w-0 px-1 py-2.5 bg-transparent text-sm text-white focus:outline-none"
              @input="slugTouched = true"
            >
          </div>
          <p class="mt-1.5 text-xs text-neutral-500">Letras minúsculas, números e hífen. Não muda depois (quebraria os links).</p>
        </div>

        <div>
          <label class="block text-xs font-bold uppercase tracking-wider text-neutral-400 mb-1.5">Quem acessa</label>
          <select
            v-model="form.course_id"
            class="w-full px-4 py-2.5 bg-white/5 border border-white/10 rounded-lg text-sm text-white focus:border-orange-500/50 focus:outline-none"
          >
            <option value="" class="bg-neutral-900">Qualquer aluno logado</option>
            <option v-for="c in courseOptions" :key="c.id" :value="c.id" class="bg-neutral-900">
              Quem tem o curso: {{ c.name }}
            </option>
          </select>
        </div>

        <label class="flex items-center gap-2 text-sm text-neutral-400 cursor-pointer">
          <input v-model="form.is_active" type="checkbox" class="accent-orange-500">
          Ativar agora (inativo, só a staff consegue abrir)
        </label>

        <div class="flex justify-end gap-2 pt-4 border-t border-white/5">
          <button type="button" class="px-4 py-2 text-sm text-neutral-400 hover:text-white" @click="showCreate = false">
            Cancelar
          </button>
          <button
            type="submit"
            :disabled="creating || !zip || !form.name || !form.slug"
            class="inline-flex items-center gap-2 px-5 py-2 bg-orange-500 hover:bg-orange-400 disabled:opacity-50 text-white font-bold uppercase tracking-wider text-xs rounded-lg"
          >
            <Loader2 v-if="creating" class="w-3.5 h-3.5 animate-spin" />
            Publicar app
          </button>
        </div>
      </form>
    </AdminModal>

    <!-- Modal: editar -->
    <AdminModal :open="!!editing" :title="editing ? `Editar: ${editing.name}` : ''" @close="editing = null">
      <form v-if="editing" class="space-y-4" @submit.prevent="saveEdit">
        <div>
          <label class="block text-xs font-bold uppercase tracking-wider text-neutral-400 mb-1.5">Nome</label>
          <input
            v-model="editForm.name"
            type="text"
            required
            class="w-full px-4 py-2.5 bg-white/5 border border-white/10 rounded-lg text-sm text-white focus:border-orange-500/50 focus:outline-none"
          >
        </div>

        <div>
          <label class="block text-xs font-bold uppercase tracking-wider text-neutral-400 mb-1.5">Quem acessa</label>
          <select
            v-model="editForm.course_id"
            class="w-full px-4 py-2.5 bg-white/5 border border-white/10 rounded-lg text-sm text-white focus:border-orange-500/50 focus:outline-none"
          >
            <option value="" class="bg-neutral-900">Qualquer aluno logado</option>
            <option v-for="c in courseOptions" :key="c.id" :value="c.id" class="bg-neutral-900">
              Quem tem o curso: {{ c.name }}
            </option>
          </select>
        </div>

        <div v-if="files.length">
          <p class="text-xs font-bold uppercase tracking-wider text-neutral-400 mb-1.5">Arquivos do zip atual</p>
          <ul class="max-h-48 overflow-y-auto rounded-lg border border-white/5 divide-y divide-white/5 text-xs">
            <li v-for="f in files" :key="f.path" class="flex justify-between gap-3 px-3 py-1.5">
              <code class="text-neutral-300 truncate">{{ f.path }}</code>
              <span class="text-neutral-600 shrink-0">{{ fmtSize(f.size) }}</span>
            </li>
          </ul>
        </div>

        <div class="flex justify-end gap-2 pt-4 border-t border-white/5">
          <button type="button" class="px-4 py-2 text-sm text-neutral-400 hover:text-white" @click="editing = null">
            Cancelar
          </button>
          <button
            type="submit"
            :disabled="savingEdit"
            class="inline-flex items-center gap-2 px-5 py-2 bg-orange-500 hover:bg-orange-400 disabled:opacity-50 text-white font-bold uppercase tracking-wider text-xs rounded-lg"
          >
            <Loader2 v-if="savingEdit" class="w-3.5 h-3.5 animate-spin" />
            Salvar
          </button>
        </div>
      </form>
    </AdminModal>
  </div>
</template>
