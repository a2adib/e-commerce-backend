from typing import Optional
from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime

class StoreSettingsUpdate(BaseModel):
    brand_name: str
    logo_url: Optional[str] = None
    delivery_charge: Optional[float] = Field(default=None, ge=0)

class StoreSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    public_id: str
    brand_name: str
    logo_url: Optional[str] = None
    delivery_charge: float = 50.0
    updated_at: datetime
