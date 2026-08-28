from pydantic import BaseModel


class SettingOut(BaseModel):
    key: str
    value: str


class SettingIn(BaseModel):
    value: str
