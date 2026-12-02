import sys
sys.path.insert(0, "/workspace/backend")
from app.procurement.service import procurement_service as svc
from app.procurement.clock import clock

clock.freeze("2026-12-01T09:00:00+08:00")
board = svc.section_board()
for b in board:
    print(b["标段编号"], b["状态"], b["当前生效采购人"])

q = svc.list_quotes("V15", "丙")
print("丙 view V15:", q[0]["报价金额"], q[0]["交件时间"])
q2 = svc.list_quotes("V15", "甲")
print("甲 view V15:", q2[0]["报价金额"])
q3 = svc.list_quotes("V16", "甲")
print("甲 view V16:", q3[0]["报价金额"], q3[0]["交件时间"])

app = svc.submit_award_application(section_no="V15", operator="甲", quote_no="A")
print("受理:", app["受理号"], app["状态"])
try:
    svc.submit_award_application(section_no="V15", operator="甲", quote_no="B")
except Exception as e:
    print("dup reject:", e)
