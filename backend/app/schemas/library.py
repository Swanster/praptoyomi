from pydantic import BaseModel


class LibraryEntryOut(BaseModel):
    source_id: str
    manga_id: int
    added_at: str
