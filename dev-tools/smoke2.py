import sys
sys.path.insert(0, "/workspace/backend")
from app.procurement.service import procurement_service as svc, ProcurementError
from app.procurement.clock import clock

clock.freeze("2026-12-01T09:00:00+08:00")

def expect_fail(label, fn):
    try:
        fn()
        print("!! 未拒绝:", label)
    except ProcurementError as e:
        print("OK 拒绝[%s]:" % label, e)

# 1) 甲已拿到 A 的受理号、尚未生效
app_a = svc.submit_award_application(section_no="V15", operator="甲", quote_no="A")
no_a = app_a["受理号"]
print("甲受理:", no_a, app_a["状态"])

# 2) 负责人签出代班任命给乙（允许甲完成已受理事务：revoke_pending=False）
res = svc.appoint_acting(section_no="V15", appointer="负责人", acting_person="乙",
                         revoke_pending=False, remark="换班交接")
print("任命:", res["任命"]["任命编号"], "当前:", res["当前生效采购人"], "收回:", res["收回的受理号"])

# 3) 甲的受理号仍可由甲确认生效（交接允许甲仅完成这笔已受理事务）
cert = svc.confirm_award(acceptance_no=no_a, operator="甲")
print("甲定标生效:", cert["定标授权凭证号"], "实际定标人:", cert["实际定标人"], "金额:", cert["标段金额"])

# 4) 乙此时再想定标 B：一个标段只能有一个生效定标
expect_fail("乙重复定标", lambda: svc.submit_award_application(section_no="V15", operator="乙", quote_no="B"))

# 5) 签约核验：乙用甲的受理号 A 签约（乙当前持生效授权，且凭证记载供应商 A）
c1 = svc.sign_contract(acceptance_no=no_a, operator="乙",
                       supplier_name="花艺供应商甲", amount=88000)
print("合同:", c1["合同编号"], c1["签约方"], c1["合同金额"], "实际定标人:", c1["实际定标人"], "发起人:", c1["签约发起人"])

# 6) 越权：用 A 受理号签 B 的供应商 / 错误金额
expect_fail("错供应商", lambda: svc.sign_contract(acceptance_no=no_a, operator="乙",
                                                    supplier_name="花艺供应商乙", amount=92500))
expect_fail("错金额", lambda: svc.sign_contract(acceptance_no=no_a, operator="乙",
                                                  supplier_name="花艺供应商甲", amount=1))
expect_fail("重复签约", lambda: svc.sign_contract(acceptance_no=no_a, operator="乙",
                                                    supplier_name="花艺供应商甲", amount=88000))
# 无资格的丙不能发起
expect_fail("丙签约", lambda: svc.sign_contract(acceptance_no=no_a, operator="丙",
                                                  supplier_name="花艺供应商甲", amount=88000))
print("历史签约:", [(c["签约方"], c["实际定标人"], c["服务内容"]) for c in svc.list_contracts("V15")])
