"""密封采购接口契约：所有写操作都要带办理人，由服务层核验实际资格。"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AppointPayload(BaseModel):
    appointer: str = Field(..., description="签发任命的负责人")
    acting_person: str = Field(..., description="代班采购人姓名")
    revoke_pending: bool = Field(
        default=False, description="任命时是否收回原当班人尚未生效的已受理申请"
    )
    remark: str | None = None


class AwardApplicationPayload(BaseModel):
    operator: str
    quote_no: str


class AwardConfirmPayload(BaseModel):
    operator: str


class SignContractPayload(BaseModel):
    operator: str
    supplier_name: str
    amount: float


class ProcurementResult(BaseModel):
    ok: bool
    message: str
    data: Any | None = None
