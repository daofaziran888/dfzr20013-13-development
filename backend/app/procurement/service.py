"""密封采购领域服务：开标、代班定标交接、定标授权凭证与签约核验。

角色与权限
- 普通采购（无定标资格）：密封期/开标后都只能看标段与供应商交件时间，看不到报价金额。
- 当班采购人/生效代班采购人：开标后可看报价金额并发起定标；定标权来自当班委托或代班任命。
- 负责人：只负责签发/收回代班任命，本身不参与定标。

定标申请生命周期
- 受理（已受理，拿到受理号）→ 定标确认（生效，生成定标授权凭证）→ 也可被任命收回而失效。
- 一个标段同时只允许一笔有效（已受理/已生效）申请，保证最终只有一个生效定标。
"""
from __future__ import annotations

from typing import Any
from uuid import uuid4

from app.procurement.clock import clock
from app.store import store

# 采购域使用的内存表
T_PERSONNEL = "proc_personnel"
T_SECTIONS = "proc_sections"
T_QUOTES = "proc_quotes"
T_DUTY = "proc_duty"
T_APPLICATIONS = "proc_award_applications"
T_AWARDS = "proc_awards"
T_CONTRACTS = "proc_contracts"

# 报价金额属于密封信息；普通采购任何时刻都不可见，有资格者开标后才可见。
AMOUNT_FIELDS = ("报价金额", "单价明细")
# 普通采购只能查看标段与供应商交件时间（保留供应商名称以标识交件主体）。
PUBLIC_QUOTE_FIELDS = ("报价编号", "供应商名称", "交件时间", "密封状态")


class ProcurementError(Exception):
    """业务规则被违反时抛出，路由层转成 ok=False 的回执。"""


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def _now_iso() -> str:
    return clock.now().isoformat()


class ProcurementService:
    # ------------------------------------------------------------------ 基础查询
    def list_personnel(self) -> list[dict[str, Any]]:
        return list(store.rows(T_PERSONNEL))

    def list_sections(self) -> list[dict[str, Any]]:
        return list(store.rows(T_SECTIONS))

    def get_section(self, section_no: str) -> dict[str, Any] | None:
        return next(
            (row for row in store.rows(T_SECTIONS) if row["标段编号"] == section_no),
            None,
        )

    def _person(self, name: str) -> dict[str, Any] | None:
        return next(
            (row for row in store.rows(T_PERSONNEL) if row["姓名"] == name),
            None,
        )

    def _quote(self, section_no: str, quote_no: str) -> dict[str, Any] | None:
        return next(
            (
                row
                for row in store.rows(T_QUOTES)
                if row["标段编号"] == section_no and row["报价编号"] == quote_no
            ),
            None,
        )

    # ------------------------------------------------------------- 开标时刻与可见性
    def is_opened(self, section: dict[str, Any]) -> bool:
        return clock.is_at_or_after(section["开标时刻"])

    def _sync_section_status(self, section: dict[str, Any]) -> None:
        opened = self.is_opened(section)
        section["状态"] = "已开标" if opened else "密封中"
        for quote in store.rows(T_QUOTES):
            if quote["标段编号"] == section["标段编号"]:
                quote["密封状态"] = "已开标" if opened else "密封中"

    def _can_view_amounts(self, operator: str, section: dict[str, Any]) -> bool:
        """开标时刻 + 实际定标资格，两者同时满足才看得到报价金额。"""
        if not self.is_opened(section):
            return False
        person = self._person(operator)
        if person is None or not person.get("具备定标资格"):
            return False
        return self._active_duty(section["标段编号"], operator) is not None

    def list_quotes(self, section_no: str, operator: str) -> list[dict[str, Any]]:
        """报价页：密封期只读；普通采购只能看到标段与交件时间，金额被遮蔽。"""
        section = self.get_section(section_no)
        if section is None:
            raise ProcurementError(f"标段 {section_no} 不存在")
        self._sync_section_status(section)
        reveal = self._can_view_amounts(operator, section)
        visible: list[dict[str, Any]] = []
        for quote in store.rows(T_QUOTES):
            if quote["标段编号"] != section_no:
                continue
            if reveal:
                visible.append(dict(quote))
                continue
            masked = {field: quote.get(field) for field in PUBLIC_QUOTE_FIELDS}
            masked["id"] = quote["id"]
            masked["标段编号"] = quote["标段编号"]
            for field in AMOUNT_FIELDS:
                masked[field] = "密封中·开标前不可见" if not self.is_opened(section) else "无权限查看报价金额"
            visible.append(masked)
        return visible

    # ------------------------------------------------------------- 当班/代班任命
    def _active_duty(self, section_no: str, person_name: str) -> dict[str, Any] | None:
        return next(
            (
                row
                for row in store.rows(T_DUTY)
                if row["标段编号"] == section_no
                and row["被授权人"] == person_name
                and row["状态"] == "生效"
            ),
            None,
        )

    def _current_duty(self, section_no: str) -> dict[str, Any] | None:
        return next(
            (
                row
                for row in store.rows(T_DUTY)
                if row["标段编号"] == section_no and row["状态"] == "生效"
            ),
            None,
        )

    def list_duty(self, section_no: str | None = None) -> list[dict[str, Any]]:
        rows = store.rows(T_DUTY)
        if section_no:
            rows = [row for row in rows if row["标段编号"] == section_no]
        return list(rows)

    def appoint_acting(
        self,
        *,
        section_no: str,
        appointer: str,
        acting_person: str,
        revoke_pending: bool,
        remark: str = "",
    ) -> dict[str, Any]:
        """负责人签发代班任命。

        revoke_pending=True 时，任命同时收回原当班人名下尚未生效的已受理定标申请，
        由同样获授权的接班人接管；False 时允许原当班人仅完成这笔已受理事务。
        """
        appointer_row = self._person(appointer)
        if appointer_row is None or appointer_row["角色"] != "负责人":
            raise ProcurementError("只有负责人能签发代班任命")
        acting_row = self._person(acting_person)
        if acting_row is None:
            raise ProcurementError(f"人员 {acting_person} 不存在")
        if not acting_row.get("具备定标资格"):
            raise ProcurementError(f"{acting_person} 不具备定标资格，不能被任命为代班采购人")

        tables = [T_DUTY, T_APPLICATIONS, T_SECTIONS, T_QUOTES, T_AWARDS, T_CONTRACTS, T_PERSONNEL]
        with store.edit_many(tables) as _:
            section = self.get_section(section_no)
            if section is None:
                raise ProcurementError(f"标段 {section_no} 不存在")
            if not self.is_opened(section):
                raise ProcurementError("标段尚未开标，不能进行定标交接")
            current = self._current_duty(section_no)
            if current is not None and current["被授权人"] == acting_person:
                raise ProcurementError(f"{acting_person} 已是该标段当前生效采购人，无需重复任命")

            duty_rows = store.rows(T_DUTY)
            if current is not None:
                current["状态"] = "已交接"
            appointment = {
                "id": _next_id(duty_rows),
                "任命编号": f"DUTY-{section_no}-ACT-{_next_id(duty_rows):03d}",
                "标段编号": section_no,
                "被授权人": acting_person,
                "授权来源": "代班任命",
                "任命时间": _now_iso(),
                "状态": "生效",
                "移交人": current["被授权人"] if current else None,
                "是否代班": True,
                "备注": remark,
            }
            duty_rows.append(appointment)

            revoked: list[str] = []
            if revoke_pending:
                for application in store.rows(T_APPLICATIONS):
                    if (
                        application["标段编号"] == section_no
                        and application["状态"] == "已受理"
                    ):
                        application["状态"] = "已收回"
                        application["收回时间"] = _now_iso()
                        application["收回依据"] = appointment["任命编号"]
                        revoked.append(application["受理号"])
            result = {
                "任命": appointment,
                "收回的受理号": revoked,
                "当前生效采购人": acting_person,
            }
            return result

    # ------------------------------------------------------------- 定标申请（受理号）
    def list_applications(self, section_no: str | None = None) -> list[dict[str, Any]]:
        rows = store.rows(T_APPLICATIONS)
        if section_no:
            rows = [row for row in rows if row["标段编号"] == section_no]
        return list(rows)

    def _open_application(self, section_no: str) -> dict[str, Any] | None:
        """有效办理中的申请：已受理或已生效。"""
        return next(
            (
                row
                for row in store.rows(T_APPLICATIONS)
                if row["标段编号"] == section_no and row["状态"] in ("已受理", "已生效")
            ),
            None,
        )

    def submit_award_application(
        self,
        *,
        section_no: str,
        operator: str,
        quote_no: str,
    ) -> dict[str, Any]:
        """发起定标申请：开标后由当前有资格的采购人办理，先受理并发放受理号。"""
        tables = [T_APPLICATIONS, T_SECTIONS, T_QUOTES, T_DUTY, T_PERSONNEL, T_AWARDS, T_CONTRACTS]
        with store.edit_many(tables) as _:
            section = self.get_section(section_no)
            if section is None:
                raise ProcurementError(f"标段 {section_no} 不存在")
            if not self.is_opened(section):
                raise ProcurementError("未到开标时刻，不能取得报价金额，定标申请不予受理")
            person = self._person(operator)
            if person is None or not person.get("具备定标资格"):
                raise ProcurementError(f"{operator} 不具备定标资格，定标申请不予受理")
            duty = self._active_duty(section_no, operator)
            if duty is None:
                raise ProcurementError(f"{operator} 未持有该标段生效的当班委托或代班任命，定标申请不予受理")
            quote = self._quote(section_no, quote_no)
            if quote is None:
                raise ProcurementError(f"标段 {section_no} 不存在报价 {quote_no}")
            if self._open_application(section_no) is not None:
                raise ProcurementError("该标段已有一笔办理中的定标申请，不能重复受理")

            rows = store.rows(T_APPLICATIONS)
            application = {
                "id": _next_id(rows),
                "受理号": f"AWD-{section_no}-{_next_id(rows):04d}",
                "标段编号": section_no,
                "报价编号": quote_no,
                "供应商名称": quote["供应商名称"],
                "报价金额": quote["报价金额"],
                "采购范围": section["采购范围"],
                "申请人": operator,
                "授权依据": duty["任命编号"],
                "受理时间": _now_iso(),
                "状态": "已受理",
                "生效时间": None,
                "收回时间": None,
                "收回依据": None,
            }
            rows.append(application)
            return application

    def confirm_award(self, *, acceptance_no: str, operator: str) -> dict[str, Any]:
        """定标确认：实际有资格的当前采购人让已受理申请生效，生成定标授权凭证。"""
        tables = [T_APPLICATIONS, T_AWARDS, T_SECTIONS, T_DUTY, T_PERSONNEL, T_QUOTES, T_CONTRACTS]
        with store.edit_many(tables) as _:
            application = next(
                (row for row in store.rows(T_APPLICATIONS) if row["受理号"] == acceptance_no),
                None,
            )
            if application is None:
                raise ProcurementError(f"受理号 {acceptance_no} 不存在")
            if application["状态"] != "已受理":
                raise ProcurementError(
                    f"受理号 {acceptance_no} 当前状态为{application['状态']}，不能定标确认"
                )
            section = self.get_section(application["标段编号"])
            assert section is not None
            if section.get("生效定标受理号"):
                raise ProcurementError("该标段已有生效定标，不能再次定标")
            person = self._person(operator)
            if person is None or not person.get("具备定标资格"):
                raise ProcurementError(f"{operator} 不具备定标资格，定标必须由实际有资格的人确认")
            duty = self._active_duty(section["标段编号"], operator)
            # 交接但未收回时，原当班人仅被允许办结本人这笔已受理事务；
            # 新的生效代班人同样可办理，二者冲突时先确认者生效，后者被唯一性挡下。
            grandfathered = (
                duty is None
                and application["申请人"] == operator
                and application["状态"] == "已受理"
            )
            if duty is None and not grandfathered:
                raise ProcurementError(f"{operator} 当前没有该标段的生效授权，不能确认定标")

            application["状态"] = "已生效"
            application["生效时间"] = _now_iso()
            section["生效定标受理号"] = acceptance_no
            section["状态"] = "已定标"

            awards = store.rows(T_AWARDS)
            credential = {
                "id": _next_id(awards),
                "定标授权凭证号": f"CERT-{section['标段编号']}-{uuid4().hex[:8].upper()}",
                "受理号": acceptance_no,
                "标段编号": section["标段编号"],
                "采购范围": section["采购范围"],
                "报价编号": application["报价编号"],
                "供应商名称": application["供应商名称"],
                "标段金额": application["报价金额"],
                "实际定标人": operator,
                "授权任命编号": duty["任命编号"] if duty else application["授权依据"],
                "定标时间": _now_iso(),
                "授权状态": "有效",
            }
            awards.append(credential)
            return credential

    def list_awards(self, section_no: str | None = None) -> list[dict[str, Any]]:
        rows = store.rows(T_AWARDS)
        if section_no:
            rows = [row for row in rows if row["标段编号"] == section_no]
        return list(rows)

    def _credential_for(self, acceptance_no: str) -> dict[str, Any] | None:
        return next(
            (
                row
                for row in store.rows(T_AWARDS)
                if row["受理号"] == acceptance_no and row["授权状态"] == "有效"
            ),
            None,
        )

    # ------------------------------------------------------------- 合同签署（凭证核验）
    def sign_contract(
        self,
        *,
        acceptance_no: str,
        operator: str,
        supplier_name: str,
        amount: float | int,
    ) -> dict[str, Any]:
        """凭定标授权凭证发起签约：核验供应商、报价范围、授权状态与定标唯一性。"""
        tables = [T_CONTRACTS, T_AWARDS, T_APPLICATIONS, T_SECTIONS, T_QUOTES, T_DUTY, T_PERSONNEL]
        with store.edit_many(tables) as _:
            application = next(
                (row for row in store.rows(T_APPLICATIONS) if row["受理号"] == acceptance_no),
                None,
            )
            if application is None:
                raise ProcurementError(f"受理号 {acceptance_no} 不存在，签约申请拒绝")
            credential = self._credential_for(acceptance_no)
            if credential is None:
                raise ProcurementError(
                    f"受理号 {acceptance_no} 未取得有效定标授权凭证，原定标不能单开合同"
                )
            section = self.get_section(credential["标段编号"])
            assert section is not None
            if section.get("生效定标受理号") != acceptance_no:
                raise ProcurementError("该受理号不是标段当前生效定标，越权签约申请拒绝")
            # 一个标段只能有一个生效定标、一份合同
            existing = next(
                (
                    row
                    for row in store.rows(T_CONTRACTS)
                    if row["标段编号"] == section["标段编号"] and row["状态"] == "已签署"
                ),
                None,
            )
            if existing is not None:
                raise ProcurementError("该标段已凭生效定标签署合同，不能重复签约")
            if supplier_name != credential["供应商名称"]:
                raise ProcurementError(
                    f"签约供应商 {supplier_name} 与定标凭证记载的 {credential['供应商名称']} 不一致"
                )
            if float(amount) != float(credential["标段金额"]):
                raise ProcurementError(
                    f"签约金额 {amount} 超出/不符定标报价范围 {credential['标段金额']}"
                )
            person = self._person(operator)
            if person is None or not person.get("具备定标资格"):
                raise ProcurementError(f"{operator} 未取得定标资格，不能发起签约")
            if self._active_duty(section["标段编号"], operator) is None:
                raise ProcurementError(f"{operator} 当前无该标段生效授权，签约申请拒绝")

            contracts = store.rows(T_CONTRACTS)
            contract = {
                "id": _next_id(contracts),
                "合同编号": f"PROC-CONT-{section['标段编号']}-{_next_id(contracts):03d}",
                "标段编号": section["标段编号"],
                "受理号": acceptance_no,
                "定标授权凭证号": credential["定标授权凭证号"],
                "签约方": supplier_name,
                "服务内容": credential["采购范围"],
                "合同金额": float(amount),
                "实际定标人": credential["实际定标人"],
                "签约发起人": operator,
                "报价编号": credential["报价编号"],
                "签署日期": _now_iso(),
                "状态": "已签署",
            }
            contracts.append(contract)
            return contract

    def list_contracts(self, section_no: str | None = None) -> list[dict[str, Any]]:
        rows = store.rows(T_CONTRACTS)
        if section_no:
            rows = [row for row in rows if row["标段编号"] == section_no]
        return list(rows)

    # ------------------------------------------------------------- 综合视图
    def section_board(self) -> list[dict[str, Any]]:
        """开标看板：标段状态、当前采购人、受理申请与生效定标，供前端与核验使用。"""
        board: list[dict[str, Any]] = []
        for section in store.rows(T_SECTIONS):
            self._sync_section_status(section)
            current = self._current_duty(section["标段编号"])
            open_app = self._open_application(section["标段编号"])
            board.append(
                {
                    "标段编号": section["标段编号"],
                    "标段名称": section["标段名称"],
                    "采购范围": section["采购范围"],
                    "开标时刻": section["开标时刻"],
                    "状态": section["状态"],
                    "当前生效采购人": current["被授权人"] if current else None,
                    "当前任命编号": current["任命编号"] if current else None,
                    "办理中受理号": open_app["受理号"] if open_app else None,
                    "生效定标受理号": section.get("生效定标受理号"),
                    "当前时间": _now_iso(),
                }
            )
        return board


procurement_service = ProcurementService()
