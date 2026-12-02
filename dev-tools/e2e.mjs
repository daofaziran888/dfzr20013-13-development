// 端到端核对：甲已拿到受理号、定标未生效时切换成乙，分别用甲的 A 与乙的 B 发起签约。
const BASE = process.env.BASE_URL ?? 'http://127.0.0.1:8011'
const revoke = process.env.BRANCH === 'revoke'

async function api(path, body) {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  return res.json()
}
async function get(path) {
  const res = await fetch(`${BASE}${path}`)
  return res.json()
}
function check(label, cond, detail) {
  if (cond) console.log(`PASS ${label}`)
  else {
    console.log(`FAIL ${label}`, detail ?? '')
    process.exitCode = 1
  }
}

async function run() {
  const tag = revoke ? '【收回接管分支】' : '【办结交接分支】'
  console.log(`\n========== ${tag} revoke_pending=${revoke} ==========`)

  // 密封期可见性：普通采购丙看不到 V15 金额；甲在未开标的 V16 看不到金额
  const qBing = await get('/api/procurement/sections/V15/quotes?operator=丙')
  check('丙（普通采购）看不到报价金额但能看交件时间',
    qBing.data.every((r) => r.报价金额 === '无权限查看报价金额' && r.交件时间))
  const qV16 = await get('/api/procurement/sections/V16/quotes?operator=甲')
  check('未到开标时刻，甲也取不到 V16 报价金额',
    qV16.data.every((r) => r.报价金额 === '密封中·开标前不可见'))
  const qJia = await get('/api/procurement/sections/V15/quotes?operator=甲')
  check('开标后持授权的甲能看到 V15 金额',
    qJia.data.find((r) => r.报价编号 === 'A').报价金额 === 88000)

  // 甲对 A 发起定标申请，拿到受理号但未生效
  const applyA = await api('/api/procurement/sections/V15/award-applications',
    { operator: '甲', quote_no: 'A' })
  check('甲的 A 定标申请已受理', applyA.ok && applyA.data.状态 === '已受理', applyA.message)
  const noA = applyA.data.受理号

  // 未生效时签约必须被拒
  const earlySign = await api(`/api/procurement/award-applications/${noA}/sign-contract`,
    { operator: '甲', supplier_name: '花艺供应商甲', amount: 88000 })
  check('受理未生效不能单开合同', !earlySign.ok, earlySign.message)

  // 负责人随即签发代班任命给乙
  const appoint = await api('/api/procurement/sections/V15/appoint-acting',
    { appointer: '负责人', acting_person: '乙', revoke_pending: revoke })
  check('代班任命生效', appoint.ok && appoint.data.当前生效采购人 === '乙', appoint.message)
  if (revoke) check('任命时收回甲的受理号', appoint.data.收回的受理号.includes(noA))

  let noB = null
  if (revoke) {
    // 甲再确认已被收回的受理号 -> 拒绝
    const jiaConfirm = await api(`/api/procurement/award-applications/${noA}/confirm`, { operator: '甲' })
    check('甲确认已收回的受理号被拒', !jiaConfirm.ok, jiaConfirm.message)
    // 乙受理 B 并确认生效
    const applyB = await api('/api/procurement/sections/V15/award-applications',
      { operator: '乙', quote_no: 'B' })
    check('乙受理 B', applyB.ok, applyB.message)
    noB = applyB.data.受理号
    const confirmB = await api(`/api/procurement/award-applications/${noB}/confirm`, { operator: '乙' })
    check('乙定标 B 生效，实际定标人为乙',
      confirmB.ok && confirmB.data.实际定标人 === '乙' && confirmB.data.标段金额 === 92500,
      confirmB.message)
  } else {
    // 不收回：甲仅办结这笔已受理事务
    const confirmA = await api(`/api/procurement/award-applications/${noA}/confirm`, { operator: '甲' })
    check('甲办结 A 生效，实际定标人为甲',
      confirmA.ok && confirmA.data.实际定标人 === '甲' && confirmA.data.标段金额 === 88000,
      confirmA.message)
    // 乙再想就 B 出第二个定标 -> 拒绝
    const applyB = await api('/api/procurement/sections/V15/award-applications',
      { operator: '乙', quote_no: 'B' })
    check('一个标段只能有一个生效定标，乙的 B 申请被拒', !applyB.ok, applyB.message)
  }

  // 分别用甲的 A、乙的 B 发起签约
  const signA = await api(`/api/procurement/award-applications/${noA}/sign-contract`,
    { operator: revoke ? '乙' : '乙', supplier_name: '花艺供应商甲', amount: 88000 })
  const signB = noB
    ? await api(`/api/procurement/award-applications/${noB}/sign-contract`,
        { operator: '乙', supplier_name: '花艺供应商乙', amount: 92500 })
    : { ok: false, message: 'B 从未被受理（唯一生效定标约束）' }

  if (revoke) {
    check('甲的 A 已收回，用 A 发起签约被拒', !signA.ok, signA.message)
    check('乙的 B 可签约', signB.ok, signB.message)
  } else {
    check('甲的 A 已生效，可凭凭证签约（乙当前持授权发起）', signA.ok, signA.message)
    check('乙的 B 无生效定标，签约被拒', !signB.ok, signB.message)
  }

  // 核对最终能签的供应商、实际定标人、标段金额
  const contracts = (await get('/api/procurement/sections/V15/contracts')).data
  check('标段只产生一份合同', contracts.length === 1)
  const only = contracts[0]
  const expectedSupplier = revoke ? '花艺供应商乙' : '花艺供应商甲'
  const expectedAmount = revoke ? 92500 : 88000
  const expectedAwarder = revoke ? '乙' : '甲'
  check('签约供应商正确', only.签约方 === expectedSupplier, JSON.stringify(only))
  check('标段金额正确', only.合同金额 === expectedAmount)
  check('实际定标人正确且留痕', only.实际定标人 === expectedAwarder)
  check('合同保留当时采购范围', typeof only.服务内容 === 'string' && only.服务内容.length > 0)

  // 越权：无资格的丙使用受理号发起签约
  const targetNo = revoke ? noB : noA
  const bingSign = await api(`/api/procurement/award-applications/${targetNo}/sign-contract`,
    { operator: '丙', supplier_name: expectedSupplier, amount: expectedAmount })
  check('越权（无资格丙）使用受理号签约被拒', !bingSign.ok, bingSign.message)

  // 错供应商/错金额均被拒
  const wrongSupplier = await api(`/api/procurement/award-applications/${targetNo}/sign-contract`,
    { operator: '乙', supplier_name: '不存在供应商', amount: expectedAmount })
  check('凭证核验供应商不一致被拒', !wrongSupplier.ok, wrongSupplier.message)
  const wrongAmount = await api(`/api/procurement/award-applications/${targetNo}/sign-contract`,
    { operator: '乙', supplier_name: expectedSupplier, amount: 1 })
  check('凭证核验报价范围/金额不符被拒', !wrongAmount.ok, wrongAmount.message)

  // 历史签约不随后续换班重写
  await api('/api/procurement/sections/V15/appoint-acting',
    { appointer: '负责人', acting_person: '甲', revoke_pending: true })
  const contractsAfter = (await get('/api/procurement/sections/V15/contracts')).data
  check('再次换班不重写旧定标/旧合同',
    contractsAfter.length === 1 && contractsAfter[0].实际定标人 === expectedAwarder)

  console.log('\n结束，exitCode =', process.exitCode ?? 0)
}

await run()
