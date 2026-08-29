from pydantic import BaseModel


class LibraryEntryOut(BaseModel):
    source_id: str
    manga_id: int
    added_at: str
    title: str | None = None
    thumbnailUrl: str | None = None
