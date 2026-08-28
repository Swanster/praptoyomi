from pydantic import BaseModel


class ProgressIn(BaseModel):
    source_id: str
    manga_id: int
    chapter_id: int
    page: int
    total: int
