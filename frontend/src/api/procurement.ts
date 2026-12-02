import { request } from './client'

export type ProcResult<T = unknown> = {
  ok: boolean
  message: string
  data: T
}

async function call<T>(path: string, init?: RequestInit): Promise<ProcResult<T>> {
  const response = await request(path, init)
  return (await response.json()) as ProcResult<T>
}

export type BoardRow = {
  标段编号: string
  标段名称: string
  采购范围: string
  开标时刻: string
  状态: string
  当前生效采购人: string | null
  当前任命编号: string | null
  办理中受理号: string | null
  生效定标受理号: string | null
  当前时间: string
}

export type QuoteRow = {
  id: number
  标段编号: string
  报价编号: string
  供应商名称: string
  交件时间: string
  密封状态: string
  报价金额: number | string
  单价明细: number | string
}

export type DutyRow = {
  id: number
  任命编号: string
  标段编号: string
  被授权人: string
  授权来源: string
  任命时间: string
  状态: string
  移交人: string | null
  是否代班: boolean
  备注: string
}

export type ApplicationRow = {
  id: number
  受理号: string
  标段编号: string
  报价编号: string
  供应商名称: string
  报价金额: number
  采购范围: string
  申请人: string
  授权依据: string
  受理时间: string
  状态: string
  生效时间: string | null
  收回时间: string | null
  收回依据: string | null
}

export type AwardRow = {
  id: number
  定标授权凭证号: string
  受理号: string
  标段编号: string
  采购范围: string
  报价编号: string
  供应商名称: string
  标段金额: number
  实际定标人: string
  授权任命编号: string
  定标时间: string
  授权状态: string
}

export type ContractRow = {
  id: number
  合同编号: string
  标段编号: string
  受理号: string
  定标授权凭证号: string
  签约方: string
  服务内容: string
  合同金额: number
  实际定标人: string
  签约发起人: string
  报价编号: string
  签署日期: string
  状态: string
}

export const procurementApi = {
  board: () => call<BoardRow[]>('/api/procurement/board'),
  personnel: () => call('/api/procurement/personnel'),
  quotes: (sectionNo: string, operator: string) =>
    call<QuoteRow[]>(
      `/api/procurement/sections/${encodeURIComponent(sectionNo)}/quotes?operator=${encodeURIComponent(operator)}`,
    ),
  duty: (sectionNo: string) =>
    call<DutyRow[]>(`/api/procurement/sections/${encodeURIComponent(sectionNo)}/duty`),
  applications: (sectionNo: string) =>
    call<ApplicationRow[]>(
      `/api/procurement/sections/${encodeURIComponent(sectionNo)}/applications`,
    ),
  awards: (sectionNo: string) =>
    call<AwardRow[]>(`/api/procurement/sections/${encodeURIComponent(sectionNo)}/awards`),
  contracts: (sectionNo: string) =>
    call<ContractRow[]>(`/api/procurement/sections/${encodeURIComponent(sectionNo)}/contracts`),
  appointActing: (
    sectionNo: string,
    payload: { appointer: string; acting_person: string; revoke_pending: boolean; remark?: string },
  ) =>
    call(`/api/procurement/sections/${encodeURIComponent(sectionNo)}/appoint-acting`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  submitApplication: (sectionNo: string, operator: string, quoteNo: string) =>
    call(`/api/procurement/sections/${encodeURIComponent(sectionNo)}/award-applications`, {
      method: 'POST',
      body: JSON.stringify({ operator, quote_no: quoteNo }),
    }),
  confirmAward: (acceptanceNo: string, operator: string) =>
    call(`/api/procurement/award-applications/${encodeURIComponent(acceptanceNo)}/confirm`, {
      method: 'POST',
      body: JSON.stringify({ operator }),
    }),
  signContract: (
    acceptanceNo: string,
    payload: { operator: string; supplier_name: string; amount: number },
  ) =>
    call(
      `/api/procurement/award-applications/${encodeURIComponent(acceptanceNo)}/sign-contract`,
      { method: 'POST', body: JSON.stringify(payload) },
    ),
}
