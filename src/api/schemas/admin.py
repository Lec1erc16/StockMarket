"""Administrator API schemas."""

from typing import Literal

from pydantic import BaseModel


class MarketControlIn(BaseModel):
    action: Literal["start", "pause", "resume", "step"]


class ConfigUpdate(BaseModel):
    values: dict[str, str]
