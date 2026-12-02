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

# 凭证核验：先定标生效但不签约，再测错供应商/错金额
app_a = svc.submit_award_application(section_no="V15", operator="甲", quote_no="A")
no_a = app_a["受理号"]
svc.appoint_acting(section_no="V15", appointer="负责人", acting_person="乙", revoke_pending=False)
cert = svc.confirm_award(acceptance_no=no_a, operator="甲")
print("定标:", cert["供应商名称"], cert["标段金额"], "定标人:", cert["实际定标人"])
expect_fail("错供应商", lambda: svc.sign_contract(acceptance_no=no_a, operator="乙",
                                                    supplier_name="花艺供应商乙", amount=92500))
expect_fail("错金额", lambda: svc.sign_contract(acceptance_no=no_a, operator="乙",
                                                  supplier_name="花艺供应商甲", amount=1))
expect_fail("丙签约", lambda: svc.sign_contract(acceptance_no=no_a, operator="丙",
                                                  supplier_name="花艺供应商甲", amount=88000))
ok = svc.sign_contract(acceptance_no=no_a, operator="乙", supplier_name="花艺供应商甲", amount=88000)
print("正确签约:", ok["合同编号"], ok["签约方"], ok["合同金额"])
