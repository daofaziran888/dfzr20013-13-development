"""密封采购路由：开标看板、密封报价只读、代班交接、定标与签约。

路径统一放在 /api/procurement 前缀下，避开通用资源路由 /api/{module} 的动态匹配。
路由层不做业务判断，全部规则由 ProcurementService 执行，违规返回 ok=False。
"""
from __future__ import annotations

from fastapi import APIRouter, Query

from app.procurement.schemas import (
    AppointPayload,
    AwardApplicationPayload,
    AwardConfirmPayload,
    ProcurementResult,
    SignContractPayload,
)
from app.procurement.service import ProcurementError, procurement_service

router = APIRouter(prefix="/api/procurement", tags=["密封采购定标"])


def _fail(message: str) -> ProcurementResult:
    return ProcurementResult(ok=False, message=message, data=None)


@router.get("/board", response_model=ProcurementResult)
def board() -> ProcurementResult:
    return ProcurementResult(ok=True, message="开标看板", data=procurement_service.section_board())


@router.get("/personnel", response_model=ProcurementResult)
def personnel() -> ProcurementResult:
    return ProcurementResult(ok=True, message="采购人员名册", data=procurement_service.list_personnel())


@router.get("/sections/{section_no}/quotes", response_model=ProcurementResult)
def quotes(section_no: str, operator: str = Query(...)) -> ProcurementResult:
    try:
        data = procurement_service.list_quotes(section_no, operator)
    except ProcurementError as exc:
        return _fail(str(exc))
    return ProcurementResult(ok=True, message="报价页（密封期只读，金额按资格遮蔽）", data=data)


@router.get("/sections/{section_no}/duty", response_model=ProcurementResult)
def duty(section_no: str) -> ProcurementResult:
    return ProcurementResult(
        ok=True, message="当班/代班任命记录", data=procurement_service.list_duty(section_no)
    )


@router.get("/sections/{section_no}/applications", response_model=ProcurementResult)
def applications(section_no: str) -> ProcurementResult:
    return ProcurementResult(
        ok=True, message="定标申请与受理号", data=procurement_service.list_applications(section_no)
    )


@router.get("/sections/{section_no}/awards", response_model=ProcurementResult)
def awards(section_no: str) -> ProcurementResult:
    return ProcurementResult(
        ok=True, message="生效定标与授权凭证", data=procurement_service.list_awards(section_no)
    )


@router.get("/sections/{section_no}/contracts", response_model=ProcurementResult)
def contracts(section_no: str) -> ProcurementResult:
    return ProcurementResult(
        ok=True, message="历史签约（含实际定标人与采购范围）",
        data=procurement_service.list_contracts(section_no),
    )


@router.post("/sections/{section_no}/appoint-acting", response_model=ProcurementResult)
def appoint_acting(section_no: str, payload: AppointPayload) -> ProcurementResult:
    try:
        data = procurement_service.appoint_acting(
            section_no=section_no,
            appointer=payload.appointer,
            acting_person=payload.acting_person,
            revoke_pending=payload.revoke_pending,
            remark=payload.remark or "",
        )
    except ProcurementError as exc:
        return _fail(str(exc))
    return ProcurementResult(ok=True, message="代班任命已生效", data=data)


@router.post("/sections/{section_no}/award-applications", response_model=ProcurementResult)
def submit_application(section_no: str, payload: AwardApplicationPayload) -> ProcurementResult:
    try:
        data = procurement_service.submit_award_application(
            section_no=section_no, operator=payload.operator, quote_no=payload.quote_no
        )
    except ProcurementError as exc:
        return _fail(str(exc))
    return ProcurementResult(ok=True, message="定标申请已受理，受理号已发放", data=data)


@router.post("/award-applications/{acceptance_no}/confirm", response_model=ProcurementResult)
def confirm_award(acceptance_no: str, payload: AwardConfirmPayload) -> ProcurementResult:
    try:
        data = procurement_service.confirm_award(
            acceptance_no=acceptance_no, operator=payload.operator
        )
    except ProcurementError as exc:
        return _fail(str(exc))
    return ProcurementResult(ok=True, message="定标已生效，授权凭证已生成", data=data)


@router.post("/award-applications/{acceptance_no}/sign-contract", response_model=ProcurementResult)
def sign_contract(acceptance_no: str, payload: SignContractPayload) -> ProcurementResult:
    try:
        data = procurement_service.sign_contract(
            acceptance_no=acceptance_no,
            operator=payload.operator,
            supplier_name=payload.supplier_name,
            amount=payload.amount,
        )
    except ProcurementError as exc:
        return _fail(str(exc))
    return ProcurementResult(ok=True, message="合同已凭定标授权凭证签署", data=data)
