from pydantic import BaseModel


class CatalogSourceOut(BaseModel):
    id: str
    package_name: str
    name: str
    language: str
    content_warning: str


class SyncResultOut(BaseModel):
    synced: int
