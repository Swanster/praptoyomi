from pydantic import BaseModel


class ChapterOut(BaseModel):
    id: int
    name: str
    chapter_number: float
    upload_date: str | None = None
    page_count: int
    is_read: bool = False
    last_page_read: int = 0
    scanlator: str | None = None
    url: str = ""
    source_order: int = 0


class MangaOut(BaseModel):
    id: int
    title: str
    thumbnail_url: str | None = None
    source_id: str
    description: str | None = None
    author: str | None = None
    artist: str | None = None
    status: str | None = None
    genre: list[str] = []
    in_library: bool = False
