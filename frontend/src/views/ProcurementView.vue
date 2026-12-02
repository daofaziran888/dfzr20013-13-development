<template>
  <section class="page procurement-page" data-testid="procurement-page">
    <header class="page-head">
      <div>
        <h2>密封采购定标</h2>
        <p class="page-desc">
          密封期报价只读：普通采购只能查看标段与供应商交件时间；开标后由当班/代班采购人凭授权定标，
          合同管理凭定标授权凭证核验签约。
        </p>
      </div>
      <div class="page-actions">
        <label class="operator-picker">
          <span>当前办理人</span>
          <select v-model="operator" data-testid="operator-picker" @change="reloadAll">
            <option v-for="person in personnel" :key="person.人员编号" :value="person.姓名">
              {{ person.姓名 }}（{{ person.角色 }}<template v-if="!person.具备定标资格">·无定标资格</template>）
            </option>
          </select>
        </label>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" data-testid="proc-error">{{ errorMessage }}</p>
    <p v-if="infoMessage" class="info-text" data-testid="proc-info">{{ infoMessage }}</p>

    <h3 class="block-title">开标看板</h3>
    <div class="table-scroll">
      <table class="data-table">
        <thead>
          <tr>
            <th>标段编号</th><th>标段名称</th><th>采购范围</th><th>开标时刻</th>
            <th>状态</th><th>当前生效采购人</th><th>办理中受理号</th><th>生效定标受理号</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in board"
            :key="row.标段编号"
            :data-testid="`board-row-${row.标段编号}`"
            :class="{ selected: row.标段编号 === selectedSection }"
            @click="selectSection(row.标段编号)"
          >
            <td>{{ row.标段编号 }}</td>
            <td>{{ row.标段名称 }}</td>
            <td>{{ row.采购范围 }}</td>
            <td>{{ row.开标时刻 }}</td>
            <td>{{ row.状态 }}</td>
            <td>{{ row.当前生效采购人 ?? '—' }}</td>
            <td>{{ row.办理中受理号 ?? '—' }}</td>
            <td>{{ row.生效定标受理号 ?? '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <template v-if="selectedSection">
      <h3 class="block-title">标段 {{ selectedSection }} · 密封报价（只读）</h3>
      <p class="sealed-tip">
        报价金额仅在开标后向持生效授权且具备定标资格的采购人公开，其余办理人只可见供应商交件时间。
      </p>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>报价编号</th><th>供应商名称</th><th>交件时间</th><th>密封状态</th>
              <th>单价明细</th><th>报价金额</th><th>定标操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="quote in quotes" :key="String(quote.id)" :data-testid="`quote-row-${quote.报价编号}`">
              <td>{{ quote.报价编号 }}</td>
              <td>{{ quote.供应商名称 }}</td>
              <td>{{ quote.交件时间 }}</td>
              <td>{{ quote.密封状态 }}</td>
              <td :class="{ masked: typeof quote.单价明细 === 'string' }">{{ quote.单价明细 }}</td>
              <td :class="{ masked: typeof quote.报价金额 === 'string' }" data-testid="quote-amount">
                {{ quote.报价金额 }}
              </td>
              <td>
                <button
                  class="link"
                  type="button"
                  :data-testid="`apply-${quote.报价编号}`"
                  @click="applyAward(quote.报价编号)"
                >
                  发起定标申请
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <h3 class="block-title">当班委托 / 代班任命</h3>
      <div class="action-bar">
        <input v-model="actingPerson" placeholder="代班采购人（如 乙）" data-testid="acting-person" />
        <label class="check-pill">
          <input v-model="revokePending" type="checkbox" data-testid="revoke-pending" />
          任命时收回未生效的已受理申请
        </label>
        <button class="btn primary" type="button" data-testid="appoint-btn" @click="appoint">
          负责人签发代班任命
        </button>
      </div>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>任命编号</th><th>被授权人</th><th>授权来源</th><th>移交人</th><th>任命时间</th><th>状态</th><th>备注</th></tr>
          </thead>
          <tbody>
            <tr v-for="duty in dutyRows" :key="String(duty.id)">
              <td>{{ duty.任命编号 }}</td><td>{{ duty.被授权人 }}</td><td>{{ duty.授权来源 }}</td>
              <td>{{ duty.移交人 ?? '—' }}</td><td>{{ duty.任命时间 }}</td><td>{{ duty.状态 }}</td><td>{{ duty.备注 }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h3 class="block-title">定标申请（受理号）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>受理号</th><th>报价</th><th>供应商</th><th>金额</th><th>申请人</th>
              <th>授权依据</th><th>状态</th><th>定标确认</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="app in applications" :key="String(app.id)" :data-testid="`app-row-${app.受理号}`">
              <td>{{ app.受理号 }}</td><td>{{ app.报价编号 }}</td><td>{{ app.供应商名称 }}</td>
              <td>{{ app.报价金额 }}</td><td>{{ app.申请人 }}</td><td>{{ app.授权依据 }}</td>
              <td>{{ app.状态 }}</td>
              <td>
                <button
                  v-if="app.状态 === '已受理'"
                  class="link"
                  type="button"
                  :data-testid="`confirm-${app.受理号}`"
                  @click="confirm(app.受理号)"
                >
                  定标确认
                </button>
                <span v-else>{{ app.收回依据 ? `已收回·${app.收回依据}` : '—' }}</span>
              </td>
            </tr>
            <tr v-if="!applications.length"><td colspan="8" class="empty-state">暂无定标申请</td></tr>
          </tbody>
        </table>
      </div>

      <h3 class="block-title">生效定标与授权凭证</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>凭证号</th><th>受理号</th><th>供应商</th><th>标段金额</th>
              <th>实际定标人</th><th>采购范围</th><th>授权状态</th><th>签约</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="award in awards" :key="String(award.id)" :data-testid="`award-row-${award.受理号}`">
              <td>{{ award.定标授权凭证号 }}</td><td>{{ award.受理号 }}</td><td>{{ award.供应商名称 }}</td>
              <td>{{ award.标段金额 }}</td><td>{{ award.实际定标人 }}</td><td>{{ award.采购范围 }}</td>
              <td>{{ award.授权状态 }}</td>
              <td>
                <button
                  class="link"
                  type="button"
                  :data-testid="`sign-${award.受理号}`"
                  @click="sign(award)"
                >
                  凭凭证发起签约
                </button>
              </td>
            </tr>
            <tr v-if="!awards.length"><td colspan="8" class="empty-state">暂无生效定标</td></tr>
          </tbody>
        </table>
      </div>

      <h3 class="block-title">历史签约（不随后续换班重写）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>合同编号</th><th>签约方</th><th>合同金额</th><th>服务内容（采购范围）</th>
              <th>实际定标人</th><th>签约发起人</th><th>凭证号</th><th>签署日期</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="contract in contracts" :key="String(contract.id)" :data-testid="`contract-row-${contract.合同编号}`">
              <td>{{ contract.合同编号 }}</td><td>{{ contract.签约方 }}</td><td>{{ contract.合同金额 }}</td>
              <td>{{ contract.服务内容 }}</td><td>{{ contract.实际定标人 }}</td>
              <td>{{ contract.签约发起人 }}</td><td>{{ contract.定标授权凭证号 }}</td><td>{{ contract.签署日期 }}</td>
            </tr>
            <tr v-if="!contracts.length"><td colspan="8" class="empty-state">暂无签约记录</td></tr>
          </tbody>
        </table>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  procurementApi,
  type ApplicationRow,
  type AwardRow,
  type BoardRow,
  type ContractRow,
  type DutyRow,
  type QuoteRow,
} from '@/api/procurement'

type Personnel = { 人员编号: string; 姓名: string; 角色: string; 具备定标资格: boolean }

const operator = ref('甲')
const personnel = ref<Personnel[]>([])
const board = ref<BoardRow[]>([])
const selectedSection = ref('V15')
const quotes = ref<QuoteRow[]>([])
const dutyRows = ref<DutyRow[]>([])
const applications = ref<ApplicationRow[]>([])
const awards = ref<AwardRow[]>([])
const contracts = ref<ContractRow[]>([])
const actingPerson = ref('乙')
const revokePending = ref(false)
const errorMessage = ref('')
const infoMessage = ref('')

function notify(ok: boolean, message: string) {
  if (ok) {
    infoMessage.value = message
    errorMessage.value = ''
  } else {
    errorMessage.value = message
    infoMessage.value = ''
  }
}

async function loadBoard() {
  const result = await procurementApi.board()
  if (result.ok) board.value = (result.data as BoardRow[]) ?? []
}

async function loadPersonnel() {
  const result = await procurementApi.personnel()
  if (result.ok) personnel.value = (result.data as Personnel[]) ?? []
}

async function loadSectionDetail() {
  if (!selectedSection.value) return
  const section = selectedSection.value
  const [q, d, a, w, c] = await Promise.all([
    procurementApi.quotes(section, operator.value),
    procurementApi.duty(section),
    procurementApi.applications(section),
    procurementApi.awards(section),
    procurementApi.contracts(section),
  ])
  quotes.value = q.ok ? ((q.data as QuoteRow[]) ?? []) : []
  dutyRows.value = d.ok ? ((d.data as DutyRow[]) ?? []) : []
  applications.value = a.ok ? ((a.data as ApplicationRow[]) ?? []) : []
  awards.value = w.ok ? ((w.data as AwardRow[]) ?? []) : []
  contracts.value = c.ok ? ((c.data as ContractRow[]) ?? []) : []
  if (!q.ok) notify(false, q.message)
}

async function reloadAll() {
  errorMessage.value = ''
  try {
    await loadBoard()
    await loadSectionDetail()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '采购数据读取失败'
  }
}

function selectSection(sectionNo: string) {
  selectedSection.value = sectionNo
  void loadSectionDetail()
}

async function applyAward(quoteNo: string) {
  const result = await procurementApi.submitApplication(selectedSection.value, operator.value, quoteNo)
  notify(result.ok, result.message)
  await reloadAll()
}

async function appoint() {
  if (!actingPerson.value.trim()) {
    notify(false, '请填写代班采购人')
    return
  }
  const result = await procurementApi.appointActing(selectedSection.value, {
    appointer: '负责人',
    acting_person: actingPerson.value.trim(),
    revoke_pending: revokePending.value,
  })
  notify(result.ok, result.message)
  await reloadAll()
}

async function confirm(acceptanceNo: string) {
  const result = await procurementApi.confirmAward(acceptanceNo, operator.value)
  notify(result.ok, result.message)
  await reloadAll()
}

async function sign(award: AwardRow) {
  const result = await procurementApi.signContract(award.受理号, {
    operator: operator.value,
    supplier_name: award.供应商名称,
    amount: Number(award.标段金额),
  })
  notify(result.ok, result.message)
  await reloadAll()
}

onMounted(reloadAll)
</script>

<style scoped>
.operator-picker {
  display: flex;
  align-items: center;
  gap: 8px;
}
.operator-picker select {
  padding: 6px 10px;
}
.block-title {
  margin: 22px 0 10px;
  font-size: 16px;
}
.sealed-tip {
  color: #8a6d3b;
  background: #fcf8e3;
  padding: 8px 12px;
  border-radius: 6px;
  font-size: 13px;
}
.action-bar {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.action-bar input {
  padding: 6px 10px;
}
.check-pill {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}
.masked {
  color: #b0b0b0;
  font-style: italic;
}
tr.selected {
  background: #eef4ff;
}
tr[data-testid^='board-row'] {
  cursor: pointer;
}
.info-text {
  color: #3c763d;
}
</style>
