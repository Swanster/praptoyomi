from pydantic import BaseModel, Field


class SettingOut(BaseModel):
    key: str
    value: str


class SettingIn(BaseModel):
    value: str = Field(max_length=256)
