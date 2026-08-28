from pydantic import BaseModel


class SourceOut(BaseModel):
    id: str
    package_name: str
    display_name: str
    name: str
    lang: str
    icon_url: str | None = None
    home_url: str | None = None
    is_nsfw: bool = False
