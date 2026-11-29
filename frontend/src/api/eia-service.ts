import { request } from './client'

/** 环评代核工作台接口封装：权限、受理意见、闭坑前置核验、补正待办。 */

export type Delegation = {
  id: number
  status: string
  矿山名称: string
  mine_id: number
  监测因子: string
  排放类别: string
  委托人: string
  受托人: string
  单据号: string
  批次: string
  签发资格: string
  撤销原因?: string
  [key: string]: unknown
}

export type Acceptance = {
  id: number
  status: string
  矿山名称: string
  mine_id: number
  监测因子: string
  排放类别: string
  委托人: string
  受托人: string
  单据号: string
  signer: string
  批次: string
  受理意见?: string
  superseded_by?: number | null
  驳回原因?: string
  委托范围?: Record<string, unknown>
  [key: string]: unknown
}

export type Remediation = {
  id: number
  status: string
  矿山名称: string
  监测因子: string
  排放类别: string
  核验结论: string
  缺件说明: string
  签字人?: string
  采用受理意见id?: number | null
  交验记录?: Record<string, unknown>[]
  [key: string]: unknown
}

export type VerificationCheck = {
  remediation_id: number
  监测因子: string
  passed: boolean
  missing: string[]
  acceptance_id: number | null
  signer: string | null
  delegation_id: number | null
}

export type VerifyResult = {
  ok: boolean
  message: string
  mine_id?: number
  checks?: VerificationCheck[]
  adopted?: Record<string, unknown>[]
  missing?: string[]
}

export type TraceResult = {
  ok: boolean
  message?: string
  env_verification_status?: string
  adopted_acceptance_id?: number | null
  adopted_signer?: string
  adopted_scope?: Record<string, unknown> | null
  adopted_acceptance_status?: string
  采用受理意见校验?: unknown
  acceptance?: Acceptance | null
  attempts?: Record<string, unknown>[]
}

async function postJson<T>(path: string, body: Record<string, unknown> = {}): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  const data = (await response.json()) as T & { detail?: string }
  if (!response.ok) throw new Error(data.detail ?? `接口返回 ${response.status}`)
  return data
}

async function getJson<T>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) throw new Error(`接口返回 ${response.status}`)
  return (await response.json()) as T
}

export function listDelegations(mineId?: number) {
  const query = mineId ? `?mine_id=${mineId}` : ''
  return getJson<{ items: Delegation[]; total: number }>(`/api/eia/delegations${query}`)
}

export function createDelegation(values: Record<string, unknown>) {
  return postJson<{ ok: boolean; message: string; entry?: Delegation }>(
    '/api/eia/delegations', values)
}

export function revokeDelegation(delegationId: number, operator: string, reason: string) {
  return postJson<{ ok: boolean; message: string; entry?: Delegation }>(
    `/api/eia/delegations/${delegationId}/revoke`, { operator, reason })
}

export function reopenDelegation(delegationId: number, operator: string, remark: string) {
  return postJson<{ ok: boolean; message: string; entry?: Delegation }>(
    `/api/eia/delegations/${delegationId}/reopen`, { operator, remark })
}

export function listAcceptances(mineId?: number) {
  const query = mineId ? `?mine_id=${mineId}` : ''
  return getJson<{ items: Acceptance[]; total: number }>(`/api/eia/acceptances${query}`)
}

export function createAcceptance(values: Record<string, unknown>) {
  return postJson<{ ok: boolean; message: string; entry?: Acceptance }>(
    '/api/eia/acceptances', values)
}

export function signAcceptance(acceptanceId: number, signer: string) {
  return postJson<{ ok: boolean; message: string; acceptance?: Acceptance }>(
    `/api/eia/acceptances/${acceptanceId}/sign`, { signer })
}

export function submitAcceptance(acceptanceId: number, signer: string) {
  return postJson<{
    ok: boolean
    message: string
    duplicate?: boolean
    revoked?: boolean
    acceptance?: Acceptance
    original?: Record<string, unknown> | null
  }>(`/api/eia/acceptances/${acceptanceId}/submit`, { signer })
}

export function revokeAcceptance(acceptanceId: number, operator: string, reason: string) {
  return postJson<{
    ok: boolean
    message: string
    affected_closures?: number[]
    voided_acceptances?: number[]
  }>(`/api/eia/acceptances/${acceptanceId}/revoke`, { operator, reason })
}

export function lookupAcceptance(mineId: number, factor: string) {
  return getJson<{
    ok: boolean
    message: string
    original: Record<string, unknown> | null
    acceptances: Acceptance[]
    attempts: Record<string, unknown>[]
  }>(`/api/eia/acceptances/lookup?mine_id=${mineId}&factor=${encodeURIComponent(factor)}`)
}

export function verifyClosure(closureId: number) {
  return postJson<VerifyResult>(`/api/eia/closures/${closureId}/verify`)
}

export function closureTrace(closureId: number) {
  return getJson<TraceResult>(`/api/eia/closures/${closureId}/trace`)
}

export function listRemediations(mineId?: number) {
  const query = mineId ? `?mine_id=${mineId}` : ''
  return getJson<{ items: Remediation[]; total: number }>(`/api/eia/remediations${query}`)
}

export function resubmitRemediation(remediationId: number, documents: string) {
  return postJson<{ ok: boolean; message: string; entry?: Remediation }>(
    `/api/eia/remediations/${remediationId}/resubmit`, { documents })
}
