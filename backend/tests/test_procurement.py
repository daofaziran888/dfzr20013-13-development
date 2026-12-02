"""密封采购 / 代班定标领域规则测试。

覆盖需求要点：
1. 密封期报价页只读，普通采购只能查看标段与供应商交件时间，取不到报价金额；
2. 定标权限来自当班委托/代班任命，未到开标时刻不能取得报价金额；
3. 定标必须由实际有资格的人确认，越权使用受理号的签约被拒绝；
4. V15 开标后甲已拿到 A 的受理号但未生效，负责人随即签出代班任命；
5. 交接允许甲仅完成这笔已受理事务，也允许任命时收回让乙接管；两个有效动作冲突；
6. 一个标段只能有一个生效定标，甲/乙选不同供应商不得各出合同；
7. 历史签约能查到实际定标人和当时的采购范围，再次换班不重写旧定标；
8. 合同管理凭定标授权凭证核验供应商、报价范围与授权状态，未取得资格不能单开合同。
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

_TMP_DB = os.path.join(tempfile.mkdtemp(prefix="proc_test_"), "workbench.sqlite3")
os.environ["WORKBENCH_DB"] = _TMP_DB

from fastapi import FastAPI  # noqa: E402

from app.procurement.router import router as procurement_router  # noqa: E402
from app.procurement.clock import clock  # noqa: E402
from app.procurement.service import (  # noqa: E402
    ProcurementError,
    procurement_service as svc,
)
from app.store import store  # noqa: E402

OPENED_NOW = "2026-12-01T09:00:00+08:00"


def reset_state() -> None:
    """每个用例使用全新的种子库与时钟，保证互不污染。"""
    clock.reset()
    if os.path.exists(_TMP_DB):
        os.remove(_TMP_DB)
    # 重新初始化建表与种子数据
    store.__init__()
    clock.freeze(OPENED_NOW)


class SealedQuoteVisibilityTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_state()

    def test_ordinary_buyer_only_sees_section_and_submission_time(self) -> None:
        # 丙是普通采购、无定标资格：开标后也看不到金额
        rows = svc.list_quotes("V15", "丙")
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertNotIn("服务品类", row)
            self.assertEqual(row["报价金额"], "无权限查看报价金额")
            self.assertEqual(row["单价明细"], "无权限查看报价金额")
            self.assertTrue(row["交件时间"])  # 交件时间仍可见
            self.assertTrue(row["供应商名称"])

    def test_sealed_section_hides_amounts_even_from_qualified_buyer(self) -> None:
        rows = svc.list_quotes("V16", "甲")
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(row["报价金额"], "密封中·开标前不可见")
        # 开标后甲可看到真实金额
        clock.freeze("2030-01-02T09:00:00+08:00")
        opened = svc.list_quotes("V16", "甲")
        self.assertEqual({r["报价金额"] for r in opened}, {26000, 24500})

    def test_qualified_on_duty_buyer_sees_amounts_after_opening(self) -> None:
        rows = svc.list_quotes("V15", "甲")
        self.assertEqual({r["报价编号"]: r["报价金额"] for r in rows}, {"A": 88000, "B": 92500})


class AwardApplicationRuleTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_state()

    def test_application_rejected_before_opening(self) -> None:
        with self.assertRaises(ProcurementError):
            svc.submit_award_application(section_no="V16", operator="甲", quote_no="A")

    def test_unqualified_person_cannot_apply(self) -> None:
        with self.assertRaises(ProcurementError):
            svc.submit_award_application(section_no="V15", operator="丙", quote_no="A")

    def test_off_duty_qualified_person_cannot_apply(self) -> None:
        # 乙有资格但 V15 当前未授权给乙
        with self.assertRaises(ProcurementError):
            svc.submit_award_application(section_no="V15", operator="乙", quote_no="A")

    def test_accepted_application_gets_acceptance_no_but_not_effective(self) -> None:
        app = svc.submit_award_application(section_no="V15", operator="甲", quote_no="A")
        self.assertEqual(app["状态"], "已受理")
        self.assertTrue(app["受理号"].startswith("AWD-V15-"))
        self.assertIsNone(app["生效时间"])
        section = svc.get_section("V15")
        self.assertIsNone(section["生效定标受理号"])
        # 受理但未生效时没有授权凭证，不能签约
        with self.assertRaises(ProcurementError):
            svc.sign_contract(
                acceptance_no=app["受理号"],
                operator="甲",
                supplier_name="花艺供应商甲",
                amount=88000,
            )

    def test_only_one_inflight_application_per_section(self) -> None:
        svc.submit_award_application(section_no="V15", operator="甲", quote_no="A")
        with self.assertRaises(ProcurementError):
            svc.submit_award_application(section_no="V15", operator="甲", quote_no="B")


class HandoverConflictTest(unittest.TestCase):
    """V15：甲已拿到 A 的受理号但未生效，负责人随即签出代班任命。"""

    def setUp(self) -> None:
        reset_state()
        self.app_a = svc.submit_award_application(
            section_no="V15", operator="甲", quote_no="A"
        )
        self.no_a = self.app_a["受理号"]

    def test_appointment_requires_leader_and_qualified_acting(self) -> None:
        with self.assertRaises(ProcurementError):
            svc.appoint_acting(
                section_no="V15", appointer="甲", acting_person="乙", revoke_pending=False
            )
        # 丙不具备定标资格，不能被任命
        with self.assertRaises(ProcurementError):
            svc.appoint_acting(
                section_no="V15", appointer="负责人", acting_person="丙", revoke_pending=False
            )

    def test_grandfathered_jia_finishes_accepted_transaction(self) -> None:
        svc.appoint_acting(
            section_no="V15", appointer="负责人", acting_person="乙",
            revoke_pending=False,
        )
        # 甲已无生效授权，但仍可办结本人这笔已受理事务
        cert = svc.confirm_award(acceptance_no=self.no_a, operator="甲")
        self.assertEqual(cert["实际定标人"], "甲")
        self.assertEqual(cert["供应商名称"], "花艺供应商甲")
        self.assertEqual(cert["标段金额"], 88000)
        self.assertEqual(cert["授权状态"], "有效")
        self.assertEqual(svc.get_section("V15")["生效定标受理号"], self.no_a)

    def test_conflict_yi_cannot_create_second_effective_award(self) -> None:
        svc.appoint_acting(
            section_no="V15", appointer="负责人", acting_person="乙",
            revoke_pending=False,
        )
        svc.confirm_award(acceptance_no=self.no_a, operator="甲")
        # 乙想选 B 再出一个定标：被唯一性拒绝
        with self.assertRaises(ProcurementError):
            svc.submit_award_application(section_no="V15", operator="乙", quote_no="B")

    def test_revoke_at_appointment_lets_yi_take_over_with_quote_b(self) -> None:
        result = svc.appoint_acting(
            section_no="V15", appointer="负责人", acting_person="乙",
            revoke_pending=True,
        )
        self.assertEqual(result["收回的受理号"], [self.no_a])
        # 甲的受理号已收回，确认被拒
        with self.assertRaises(ProcurementError):
            svc.confirm_award(acceptance_no=self.no_a, operator="甲")
        # 甲失去授权，新申请被拒
        with self.assertRaises(ProcurementError):
            svc.submit_award_application(section_no="V15", operator="甲", quote_no="A")
        # 乙接管并定标 B
        app_b = svc.submit_award_application(
            section_no="V15", operator="乙", quote_no="B"
        )
        cert = svc.confirm_award(acceptance_no=app_b["受理号"], operator="乙")
        self.assertEqual(cert["实际定标人"], "乙")
        self.assertEqual(cert["供应商名称"], "花艺供应商乙")
        self.assertEqual(cert["标段金额"], 92500)

    def test_yi_can_confirm_jia_accepted_application_first(self) -> None:
        """另一个有效办理动作：乙凭生效代班任命直接让甲的 A 受理号生效。"""
        svc.appoint_acting(
            section_no="V15", appointer="负责人", acting_person="乙",
            revoke_pending=False,
        )
        cert = svc.confirm_award(acceptance_no=self.no_a, operator="乙")
        self.assertEqual(cert["实际定标人"], "乙")
        # 甲随后再确认同一受理号：状态已不是已受理
        with self.assertRaises(ProcurementError):
            svc.confirm_award(acceptance_no=self.no_a, operator="甲")


class ContractSigningTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_state()
        app = svc.submit_award_application(section_no="V15", operator="甲", quote_no="A")
        self.no_a = app["受理号"]

    def _effective_award(self) -> None:
        svc.confirm_award(acceptance_no=self.no_a, operator="甲")

    def test_sign_requires_effective_credential(self) -> None:
        with self.assertRaises(ProcurementError):
            svc.sign_contract(
                acceptance_no=self.no_a, operator="甲",
                supplier_name="花艺供应商甲", amount=88000,
            )

    def test_sign_verifies_supplier_amount_and_authorization(self) -> None:
        self._effective_award()
        # 错误供应商
        with self.assertRaises(ProcurementError):
            svc.sign_contract(
                acceptance_no=self.no_a, operator="甲",
                supplier_name="花艺供应商乙", amount=88000,
            )
        # 错误金额（超出报价范围）
        with self.assertRaises(ProcurementError):
            svc.sign_contract(
                acceptance_no=self.no_a, operator="甲",
                supplier_name="花艺供应商甲", amount=99999,
            )
        # 无资格的丙不能发起
        with self.assertRaises(ProcurementError):
            svc.sign_contract(
                acceptance_no=self.no_a, operator="丙",
                supplier_name="花艺供应商甲", amount=88000,
            )
        contract = svc.sign_contract(
            acceptance_no=self.no_a, operator="甲",
            supplier_name="花艺供应商甲", amount=88000,
        )
        self.assertEqual(contract["状态"], "已签署")
        self.assertEqual(contract["合同金额"], 88000.0)
        self.assertEqual(contract["实际定标人"], "甲")
        self.assertEqual(contract["服务内容"], "主舞台花艺、迎宾区布置、餐桌花饰")

    def test_only_one_contract_per_section(self) -> None:
        self._effective_award()
        svc.sign_contract(
            acceptance_no=self.no_a, operator="甲",
            supplier_name="花艺供应商甲", amount=88000,
        )
        with self.assertRaises(ProcurementError):
            svc.sign_contract(
                acceptance_no=self.no_a, operator="甲",
                supplier_name="花艺供应商甲", amount=88000,
            )

    def test_unknown_acceptance_no_rejected(self) -> None:
        with self.assertRaises(ProcurementError):
            svc.sign_contract(
                acceptance_no="AWD-V15-9999", operator="甲",
                supplier_name="花艺供应商甲", amount=88000,
            )

    def test_revoked_acceptance_no_cannot_sign_contract(self) -> None:
        svc.appoint_acting(
            section_no="V15", appointer="负责人", acting_person="乙",
            revoke_pending=True,
        )
        app_b = svc.submit_award_application(
            section_no="V15", operator="乙", quote_no="B"
        )
        svc.confirm_award(acceptance_no=app_b["受理号"], operator="乙")
        # 甲被收回的旧受理号 A 没有有效凭证，不能单开合同
        with self.assertRaises(ProcurementError):
            svc.sign_contract(
                acceptance_no=self.no_a, operator="乙",
                supplier_name="花艺供应商甲", amount=88000,
            )


class HistoryImmutabilityTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_state()

    def test_later_handover_does_not_rewrite_historical_award_and_contract(self) -> None:
        # 甲定标 A 并签约
        app = svc.submit_award_application(section_no="V15", operator="甲", quote_no="A")
        no_a = app["受理号"]
        svc.confirm_award(acceptance_no=no_a, operator="甲")
        svc.sign_contract(
            acceptance_no=no_a, operator="甲",
            supplier_name="花艺供应商甲", amount=88000,
        )
        # 再次换班给乙（此时无在途申请可收回）
        svc.appoint_acting(
            section_no="V15", appointer="负责人", acting_person="乙",
            revoke_pending=True,
        )
        awards = svc.list_awards("V15")
        contracts = svc.list_contracts("V15")
        self.assertEqual(len(awards), 1)
        self.assertEqual(awards[0]["实际定标人"], "甲")
        self.assertEqual(awards[0]["采购范围"], "主舞台花艺、迎宾区布置、餐桌花饰")
        self.assertEqual(len(contracts), 1)
        self.assertEqual(contracts[0]["实际定标人"], "甲")
        self.assertEqual(contracts[0]["签约方"], "花艺供应商甲")
        self.assertEqual(contracts[0]["合同金额"], 88000.0)
        # 标段唯一生效定标仍指向甲的受理号
        self.assertEqual(svc.get_section("V15")["生效定标受理号"], no_a)


class HttpApiTest(unittest.TestCase):
    """通过 FastAPI 路由验证 ok=False 回执与固定路径不被通用资源路由抢占。"""

    @classmethod
    def setUpClass(cls) -> None:
        from starlette.testclient import TestClient

        app = FastAPI()
        app.include_router(procurement_router)
        cls.client = TestClient(app)

    def setUp(self) -> None:
        reset_state()

    def test_board_and_masked_quote_endpoint(self) -> None:
        resp = self.client.get("/api/procurement/board")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["ok"])
        resp = self.client.get("/api/procurement/sections/V15/quotes", params={"operator": "丙"})
        data = resp.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["data"][0]["报价金额"], "无权限查看报价金额")

    def test_full_flow_rejected_unauthorized_signing(self) -> None:
        # 甲受理 A
        r = self.client.post(
            "/api/procurement/sections/V15/award-applications",
            json={"operator": "甲", "quote_no": "A"},
        )
        no_a = r.json()["data"]["受理号"]
        # 未生效就签约 -> ok=False
        r = self.client.post(
            f"/api/procurement/award-applications/{no_a}/sign-contract",
            json={"operator": "甲", "supplier_name": "花艺供应商甲", "amount": 88000},
        )
        self.assertFalse(r.json()["ok"])
        # 任命乙（不收回），甲办结生效
        self.client.post(
            "/api/procurement/sections/V15/appoint-acting",
            json={"appointer": "负责人", "acting_person": "乙", "revoke_pending": False},
        )
        r = self.client.post(
            f"/api/procurement/award-applications/{no_a}/confirm",
            json={"operator": "甲"},
        )
        self.assertTrue(r.json()["ok"], r.json())
        # 乙凭凭证发起正确供应商签约
        r = self.client.post(
            f"/api/procurement/award-applications/{no_a}/sign-contract",
            json={"operator": "乙", "supplier_name": "花艺供应商甲", "amount": 88000},
        )
        body = r.json()
        self.assertTrue(body["ok"], body)
        self.assertEqual(body["data"]["实际定标人"], "甲")
        self.assertEqual(body["data"]["签约发起人"], "乙")
        # 越权：错供应商
        r = self.client.post(
            f"/api/procurement/award-applications/{no_a}/sign-contract",
            json={"operator": "乙", "supplier_name": "花艺供应商乙", "amount": 92500},
        )
        self.assertFalse(r.json()["ok"])

    def test_revoke_takeover_flow_over_http(self) -> None:
        r = self.client.post(
            "/api/procurement/sections/V15/award-applications",
            json={"operator": "甲", "quote_no": "A"},
        )
        no_a = r.json()["data"]["受理号"]
        r = self.client.post(
            "/api/procurement/sections/V15/appoint-acting",
            json={"appointer": "负责人", "acting_person": "乙", "revoke_pending": True},
        )
        self.assertEqual(r.json()["data"]["收回的受理号"], [no_a])
        r = self.client.post(
            f"/api/procurement/award-applications/{no_a}/confirm",
            json={"operator": "甲"},
        )
        self.assertFalse(r.json()["ok"])
        r = self.client.post(
            "/api/procurement/sections/V15/award-applications",
            json={"operator": "乙", "quote_no": "B"},
        )
        no_b = r.json()["data"]["受理号"]
        r = self.client.post(
            f"/api/procurement/award-applications/{no_b}/confirm",
            json={"operator": "乙"},
        )
        self.assertTrue(r.json()["ok"])
        r = self.client.post(
            f"/api/procurement/award-applications/{no_b}/sign-contract",
            json={"operator": "乙", "supplier_name": "花艺供应商乙", "amount": 92500},
        )
        self.assertTrue(r.json()["ok"], r.json())
        contracts = self.client.get("/api/procurement/sections/V15/contracts").json()["data"]
        self.assertEqual(len(contracts), 1)
        self.assertEqual(contracts[0]["实际定标人"], "乙")
        self.assertEqual(contracts[0]["合同金额"], 92500.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
