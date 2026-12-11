from ninja import Schema


class ExternalEnrollIn(Schema):
    email: str
    name: str = ''
    phone: str = ''
    course_ids: list[int] = []


class ExternalEnrollOut(Schema):
    detail: str
    user_created: bool
    enrolled_course_ids: list[int]
    skipped_course_ids: list[int]


class OpenWAConfigIn(Schema):
    base_url: str = ''
    session_id: str = ''
    api_key: str = ''
    is_active: bool = False


class OpenWAConfigOut(Schema):
    base_url: str
    session_id: str
    api_key: str
    is_active: bool


class OpenWATestOut(Schema):
    ok: bool
    status: str
    phone: str = ''


class PandaConfigIn(Schema):
    base_url: str = 'https://api-v2.pandavideo.com.br'
    api_key: str = ''
    is_active: bool = False


class PandaConfigOut(Schema):
    base_url: str
    api_key: str
    is_active: bool
