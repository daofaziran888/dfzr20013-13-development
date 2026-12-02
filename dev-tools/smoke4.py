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

# 收回路径：任命时收回甲的受理号，乙接管，定标 B
app_a = svc.submit_award_application(section_no="V15", operator="甲", quote_no="A")
no_a = app_a["受理号"]
res = svc.appoint_acting(section_no="V15", appointer="负责人", acting_person="乙",
                         revoke_pending=True, remark="收回并接管")
print("收回:", res["收回的受理号"], "当前:", res["当前生效采购人"])
# 甲的受理号已失效，甲再确认被拒
expect_fail("甲确认已收回受理号", lambda: svc.confirm_award(acceptance_no=no_a, operator="甲"))
# 甲已无授权，新申请被拒
expect_fail("甲新申请", lambda: svc.submit_award_application(section_no="V15", operator="甲", quote_no="B"))
# 乙受理 B 并生效
app_b = svc.submit_award_application(section_no="V15", operator="乙", quote_no="B")
no_b = app_b["受理号"]
print("乙受理:", no_b)
cert = svc.confirm_award(acceptance_no=no_b, operator="乙")
print("乙定标:", cert["供应商名称"], cert["标段金额"], "实际定标人:", cert["实际定标人"])
# 用甲的旧受理号 A 签约 -> 无有效凭证
expect_fail("旧受理号签约", lambda: svc.sign_contract(acceptance_no=no_a, operator="乙",
                                                        supplier_name="花艺供应商甲", amount=88000))
# 乙凭 B 签约
c = svc.sign_contract(acceptance_no=no_b, operator="乙", supplier_name="花艺供应商乙", amount=92500)
print("乙合同:", c["签约方"], c["合同金额"], "实际定标人:", c["实际定标人"])

# 开标前 V16：丙/甲都不能申请，金额不可见
expect_fail("V16开标前申请", lambda: svc.submit_award_application(section_no="V16", operator="甲", quote_no="A"))
expect_fail("V16代班任命", lambda: svc.appoint_acting(section_no="V16", appointer="负责人",
                                                        acting_person="乙", revoke_pending=False))
q = svc.list_quotes("V16", "丙")
print("V16 丙可见字段:", sorted(q[0].keys()))
