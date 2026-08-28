from pydantic import BaseModel


class ChapterPagesOut(BaseModel):
    chapter_id: int
    manga_id: int
    source_id: str
    page_count: int
    pages: list[str]  # app-owned /api/chapter/{id}/page/{i} URLs
