<template>
  <section class="page" data-module="eia_acceptance">
    <header class="page-head">
      <div>
        <h2>环评代核</h2>
        <p class="page-desc">
          给达标复测材料登记带矿山和监测因子归属的复核权限，受托人出具环评受理意见，
          交闭坑审查办理本矿前置核验。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-delegation" type="button" @click="openDelegation">
          登记复核权限
        </button>
        <button class="btn" data-testid="open-acceptance" type="button" @click="openAcceptance">
          登记受理意见
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">有效复核权限</span>
        <strong class="stat-value">{{ activeDelegations.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">在途受理意见</span>
        <strong class="stat-value">{{ pendingAcceptances.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">有效受理意见</span>
        <strong class="stat-value">{{ effectiveAcceptances.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">待补正事项</span>
        <strong class="stat-value">{{ openRemediations.length }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span class="legend-item">权限只对登记时的矿山、监测因子和受托人生效，其他矿山与粉尘材料不得沿用。</span>
      <span class="legend-item">同一批材料只采纳一份有效意见，重复签发可回查原受理结果。</span>
      <span class="legend-item">已采用的受理意见可追溯到当时签字人与委托范围。</span>
    </p>

    <h3 class="section-title">复核权限</h3>
    <table class="data-table">
      <thead>
        <tr>
          <th>矿山</th><th>监测因子</th><th>类别</th><th>委托人</th><th>受托人</th>
          <th>批次</th><th>当前状态</th><th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in delegations" :key="`d-${row.id}`" :data-testid="`delegation-${row.id}`">
          <td>{{ row.矿山名称 }}</td>
          <td>{{ row.监测因子 }}</td>
          <td>{{ row.排放类别 }}</td>
          <td>{{ row.委托人 }}</td>
          <td>{{ row.受托人 }}</td>
          <td>{{ row.批次 }}</td>
          <td>{{ row.status }}<span v-if="row.撤销原因" class="muted-note">（{{ row.撤销原因 }}）</span></td>
          <td class="row-actions">
            <button
              v-if="row.status === '有效'"
              class="link"
              type="button"
              :data-testid="`revoke-delegation-${row.id}`"
              @click="revokeScope(row)"
            >撤销权限</button>
            <button
              v-else
              class="link"
              type="button"
              :data-testid="`reopen-delegation-${row.id}`"
              @click="reopen(row)"
            >重开签字页</button>
          </td>
        </tr>
        <tr v-if="!delegations.length">
          <td colspan="8" class="empty-state">暂无复核权限，可先给达标复测材料登记一条。</td>
        </tr>
      </tbody>
    </table>

    <h3 class="section-title">环评受理意见</h3>
    <table class="data-table">
      <thead>
        <tr>
          <th>单据号</th><th>矿山</th><th>监测因子</th><th>批次</th><th>签字人</th>
          <th>当前状态</th><th>关联</th><th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in acceptances" :key="`a-${row.id}`" :data-testid="`acceptance-${row.id}`" :data-status="row.status">
          <td>{{ row.单据号 }}</td>
          <td>{{ row.矿山名称 }}</td>
          <td>{{ row.监测因子 }}</td>
          <td>{{ row.批次 }}</td>
          <td>{{ row.signer || row.受托人 }}</td>
          <td>
            {{ row.status }}
            <span v-if="row.superseded_by" class="muted-note">（已由 {{ row.superseded_by }} 替代）</span>
            <span v-if="row.驳回原因" class="muted-note">（{{ row.驳回原因 }}）</span>
          </td>
          <td>
            <button class="link" type="button" :data-testid="`lookup-${row.id}`" @click="lookup(row)">
              回查原受理
            </button>
          </td>
          <td class="row-actions">
            <button
              v-if="row.status === '草稿' || row.status === '待确认'"
              class="link"
              type="button"
              :data-testid="`sign-${row.id}`"
              @click="sign(row)"
            >签字</button>
            <button
              v-if="row.status === '提交中'"
              class="link"
              type="button"
              :data-testid="`submit-${row.id}`"
              @click="submit(row)"
            >提交</button>
            <button
              v-if="row.status === '提交中' || row.status === '有效'"
              class="link"
              type="button"
              :data-testid="`revoke-${row.id}`"
              @click="withdraw(row)"
            >撤销</button>
          </td>
        </tr>
        <tr v-if="!acceptances.length">
          <td colspan="8" class="empty-state">暂无受理意见。</td>
        </tr>
      </tbody>
    </table>

    <h3 class="section-title">闭坑前置核验</h3>
    <table class="data-table">
      <thead>
        <tr><th>闭坑范围</th><th>矿山</th><th>核验状态</th><th>采用受理意见</th><th>签字人</th><th>可执行动作</th></tr>
      </thead>
      <tbody>
        <tr v-for="row in closures" :key="`c-${row.id}`" :data-testid="`closure-${row.id}`">
          <td>{{ row.闭坑范围 }}</td>
          <td>{{ row.矿山名称 || row.mine_id }}</td>
          <td>{{ row.env_verification_status || '未核验' }}</td>
          <td>{{ row.adopted_acceptance_id ?? '—' }}</td>
          <td>{{ row.adopted_signer || '—' }}</td>
          <td class="row-actions">
            <button class="link" type="button" :data-testid="`verify-${row.id}`" @click="verify(row)">
              办理前置核验
            </button>
            <button class="link" type="button" :data-testid="`trace-${row.id}`" @click="trace(row)">
              追溯采用意见
            </button>
            <button class="link" type="button" :data-testid="`audit-${row.id}`" @click="audit(row)">
              审核闭坑
            </button>
          </td>
        </tr>
      </tbody>
    </table>

    <h3 class="section-title">环境影响补正待办</h3>
    <table class="data-table">
      <thead>
        <tr><th>登记编号</th><th>矿山</th><th>监测因子</th><th>状态</th><th>核验结论</th><th>缺件说明</th><th>可执行动作</th></tr>
      </thead>
      <tbody>
        <tr v-for="row in remediations" :key="`r-${row.id}`" :data-testid="`remediation-${row.id}`">
          <td>{{ row.登记编号 }}</td>
          <td>{{ row.矿山名称 }}</td>
          <td>{{ row.监测因子 }}</td>
          <td>{{ row.status }}</td>
          <td>{{ row.核验结论 }}</td>
          <td>{{ row.缺件说明 || '—' }}</td>
          <td class="row-actions">
            <button
              v-if="row.status !== '已核验'"
              class="link"
              type="button"
              :data-testid="`resubmit-${row.id}`"
              @click="resubmit(row)"
            >重新交验</button>
          </td>
        </tr>
      </tbody>
    </table>

    <div v-if="result" class="result-panel" data-testid="result-panel">
      <header class="result-head">
        <strong>办理结果</strong>
        <button class="link" type="button" data-testid="close-result" @click="result = null">关闭</button>
      </header>
      <p :class="result.ok ? 'ok-text' : 'error-text'">{{ result.message }}</p>
      <p v-if="result.original" class="result-line">
        原受理结果：受理意见 {{ result.original.acceptance_id }}，签字人 {{ result.original.signer }}，
        批次 {{ result.original.批次 }}
      </p>
      <ul v-if="result.missing?.length" class="result-list">
        <li v-for="item in result.missing" :key="item">{{ item }}</li>
      </ul>
      <table v-if="result.checks?.length" class="data-table">
        <thead>
          <tr><th>补正事项</th><th>监测因子</th><th>采用受理意见</th><th>签字人</th><th>缺件</th></tr>
        </thead>
        <tbody>
          <tr v-for="check in result.checks" :key="check.remediation_id">
            <td>{{ check.remediation_id }}</td>
            <td>{{ check.监测因子 }}</td>
            <td>{{ check.acceptance_id ?? '—' }}</td>
            <td>{{ check.signer ?? '—' }}</td>
            <td>{{ check.missing.join('；') || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="modal" class="modal-backdrop" data-testid="eia-modal">
      <form class="modal" @submit.prevent="submitModal">
        <h3>{{ modalTitle }}</h3>
        <label v-for="field in modalFields" :key="field" class="create-field">
          <span>{{ field }}<em v-if="field === 'delegation_id'" class="muted-note">（可留空，按矿山与因子自动匹配）</em></span>
          <input
            v-model="modalValues[field]"
            :data-testid="`modal-${field}`"
            :required="field !== 'delegation_id' && field !== '批次'"
          />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="modal = null">取消</button>
          <button class="btn primary" data-testid="modal-submit" type="submit" :disabled="busy">
            {{ busy ? '提交中…' : '确认' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>复核权限 {{ delegations.length }} 条 · 受理意见 {{ acceptances.length }} 份</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  closureTrace,
  createAcceptance,
  createDelegation,
  listAcceptances,
  listDelegations,
  listRemediations,
  lookupAcceptance,
  reopenDelegation,
  resubmitRemediation,
  revokeDelegation,
  revokeAcceptance,
  signAcceptance,
  submitAcceptance,
  verifyClosure,
  type Acceptance,
  type Delegation,
  type Remediation,
} from '@/api/eia-service'
import { request } from '@/api/client'

type ClosureRow = {
  id: number
  闭坑范围: string
  矿山名称?: string
  mine_id?: number
  env_verification_status?: string
  adopted_acceptance_id?: number | null
  adopted_signer?: string
  [key: string]: unknown
}

type ResultView = {
  ok: boolean
  message: string
  original?: Record<string, unknown> | null
  missing?: string[]
  checks?: { remediation_id: number; 监测因子: string; passed: boolean; acceptance_id: number | null; signer: string | null; missing: string[] }[]
}

const delegations = ref<Delegation[]>([])
const acceptances = ref<Acceptance[]>([])
const closures = ref<ClosureRow[]>([])
const remediations = ref<Remediation[]>([])
const result = ref<ResultView | null>(null)
const errorMessage = ref('')
const busy = ref(false)

const activeDelegations = computed(() => delegations.value.filter((row) => row.status === '有效'))
const pendingAcceptances = computed(() => acceptances.value.filter((row) => row.status === '提交中'))
const effectiveAcceptances = computed(() => acceptances.value.filter((row) => row.status === '有效'))
const openRemediations = computed(() => remediations.value.filter((row) => row.status !== '已核验'))

const modal = ref<'delegation' | 'acceptance' | null>(null)
const modalValues = ref<Record<string, string>>({})
const modalTitle = computed(() => (modal.value === 'delegation' ? '登记复核权限' : '登记受理意见'))
const modalFields = computed(() =>
  modal.value === 'delegation'
    ? ['mine_id', '矿山名称', '监测因子', '排放类别', '委托人', '受托人', '批次']
    : ['mine_id', '监测因子', '排放类别', '批次', 'delegation_id', 'signer', '受理意见'],
)

function failure(error: unknown) {
  errorMessage.value = error instanceof Error ? error.message : '操作失败'
}

async function reload() {
  errorMessage.value = ''
  try {
    const [d, a, r, c, m] = await Promise.all([
      listDelegations(),
      listAcceptances(),
      listRemediations(),
      request('/api/closure_audit?size=200'),
      request('/api/mine_register?size=200'),
    ])
    delegations.value = d.items
    acceptances.value = a.items
    remediations.value = r.items
    const closurePayload = (await c.json()) as { items?: ClosureRow[] }
    const minePayload = (await m.json()) as { items?: { id: number; 矿山名称: string }[] }
    const mineNames = new Map(
      (minePayload.items ?? []).map((row) => [Number(row.id), row.矿山名称]))
    closures.value = (closurePayload.items ?? []).map((row) => ({
      ...row,
      矿山名称: mineNames.get(Number(row.mine_id)) ?? String(row.mine_id ?? '—'),
    }))
  } catch (error) {
    failure(error)
  }
}

function openDelegation() {
  modalValues.value = {
    mine_id: '1', 矿山名称: '西山煤业一号矿', 监测因子: '地表水污染', 排放类别: '排水',
    委托人: '陈专家', 受托人: '钱工程师', 批次: '',
  }
  modal.value = 'delegation'
}

function openAcceptance() {
  modalValues.value = {
    mine_id: '1', 监测因子: '地表水污染', 排放类别: '排水', 批次: 'B-M1-W',
    delegation_id: '', signer: '钱工程师', 受理意见: '',
  }
  modal.value = 'acceptance'
}

async function submitModal() {
  if (!modal.value) return
  busy.value = true
  errorMessage.value = ''
  try {
    const payload: Record<string, string> = { ...modalValues.value }
    if (!payload.delegation_id) delete payload.delegation_id
    if (!payload.批次) delete payload.批次
    const message = modal.value === 'delegation'
      ? await createDelegation(payload)
      : await createAcceptance(payload)
    if (!message.ok) throw new Error(message.message)
    result.value = { ok: true, message: message.message }
    modal.value = null
    await reload()
  } catch (error) {
    failure(error)
  } finally {
    busy.value = false
  }
}

async function sign(row: Acceptance) {
  try {
    const data = await signAcceptance(row.id, String(row.受托人))
    result.value = { ok: data.ok, message: data.message }
    await reload()
  } catch (error) {
    failure(error)
  }
}

async function submit(row: Acceptance) {
  try {
    const data = await submitAcceptance(row.id, String(row.受托人 || row.signer))
    result.value = { ok: data.ok, message: data.message, original: data.original }
    await reload()
  } catch (error) {
    failure(error)
  }
}

async function withdraw(row: Acceptance) {
  try {
    const data = await revokeAcceptance(row.id, String(row.委托人 || row.受托人), '原专家撤销并准备重核')
    result.value = { ok: data.ok, message: data.message }
    await reload()
  } catch (error) {
    failure(error)
  }
}

async function lookup(row: Acceptance) {
  try {
    const data = await lookupAcceptance(Number(row.mine_id), String(row.监测因子))
    result.value = {
      ok: data.ok,
      message: data.message,
      original: data.original as Record<string, unknown> | null,
    }
  } catch (error) {
    failure(error)
  }
}

async function verify(row: ClosureRow) {
  try {
    const data = await verifyClosure(row.id)
    result.value = {
      ok: data.ok,
      message: data.message,
      missing: data.missing,
      checks: data.checks,
    }
    await reload()
  } catch (error) {
    failure(error)
  }
}

async function trace(row: ClosureRow) {
  try {
    const data = await closureTrace(row.id)
    result.value = {
      ok: data.ok,
      message: data.ok
        ? `闭坑采用受理意见 ${data.adopted_acceptance_id}，签字人 ${data.adopted_signer}`
        : (data.message ?? '闭坑审查尚未采用任何受理意见'),
      original: data.ok ? {
        acceptance_id: data.adopted_acceptance_id,
        signer: data.adopted_signer,
        委托范围: JSON.stringify(data.adopted_scope ?? {}),
      } : null,
    }
  } catch (error) {
    failure(error)
  }
}

async function audit(row: ClosureRow) {
  try {
    const response = await request(`/api/closure_audit/${row.id}/actions`, {
      method: 'POST',
      body: JSON.stringify({ action: '审核闭坑' }),
    })
    const data = (await response.json()) as { ok: boolean; message: string }
    result.value = { ok: data.ok, message: data.message }
    await reload()
  } catch (error) {
    failure(error)
  }
}

async function resubmit(row: Remediation) {
  try {
    const data = await resubmitRemediation(row.id, '补充交验材料')
    result.value = { ok: data.ok, message: data.message }
    await reload()
  } catch (error) {
    failure(error)
  }
}

async function revokeScope(row: Delegation) {
  try {
    const data = await revokeDelegation(
      row.id, String(row.委托人), '原专家撤销并准备重核')
    result.value = { ok: data.ok, message: data.message }
    await reload()
  } catch (error) {
    failure(error)
  }
}

async function reopen(row: Delegation) {
  try {
    const data = await reopenDelegation(row.id, String(row.委托人), '晚班重开签字页')
    result.value = { ok: data.ok, message: data.message }
    await reload()
  } catch (error) {
    failure(error)
  }
}

onMounted(reload)
</script>

<style scoped>
.section-title { margin: 18px 0 8px; font-size: 15px; }
.muted-note { color: var(--muted); font-size: 12px; }
.result-panel { margin-top: 16px; background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px; }
.result-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.result-line { font-size: 13px; color: var(--muted); margin: 4px 0; }
.result-list { margin: 6px 0 0; padding-left: 18px; color: #b42318; font-size: 13px; }
.ok-text { color: #067647; margin: 4px 0; }
</style>
