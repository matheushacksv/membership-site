from datetime import datetime

from ninja import Schema


class WebAppOut(Schema):
    id: int
    slug: str
    name: str
    course_id: int | None
    course_name: str | None
    is_active: bool
    file_count: int
    total_size: int
    uploaded_at: datetime | None
    users_count: int


class WebAppUpdateIn(Schema):
    name: str | None = None
    course_id: int | None = None
    clear_course: bool = False  # course_id=None é ambíguo (não mexer x tirar o curso)
    is_active: bool | None = None


class WebAppFileOut(Schema):
    path: str
    size: int
    content_type: str
