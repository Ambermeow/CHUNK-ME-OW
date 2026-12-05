"""Pydantic v2 严格校验所有入参（§8）。"""
from datetime import date, datetime
import datetime as _dt

from pydantic import BaseModel, ConfigDict, EmailStr, Field

MAX_IMPORT_WORDS = 500
MAX_SUBMIT_RESULTS = 200


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=4096)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class SettingsIn(BaseModel):
    llm_model: str | None = Field(default=None, max_length=128)
    api_key: str | None = Field(default=None, min_length=8, max_length=512)


class SettingsOut(BaseModel):
    llm_model: str | None
    api_key_masked: str | None


class WordlistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)


class WordlistUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    new_words_per_day: int | None = Field(default=None, ge=1, le=100)


class WordlistOut(BaseModel):
    id: int
    name: str
    kind: str
    new_words_per_day: int
    total: int
    mastered: int
    unstarted: int
    created_on: date
    # 模板词库（kind="template"）专用展示字段
    today_done: bool = False
    streak: int = 0
    section_count: int = 0


class PresetOut(BaseModel):
    id: int
    name: str
    total: int


class TodayItem(BaseModel):
    i: int
    audio_url: str
    correct: str
    cn: str
    ex: str
    example_cn: str = ""
    example_audio: str = ""


class TodayOut(BaseModel):
    date: date
    items: list[TodayItem]
    has_local_draft_hint: bool
    submitted_summary: dict | None = None


class SubmitResult(BaseModel):
    word: str = Field(min_length=1, max_length=255)
    attempts: int = Field(ge=0, le=1000)
    errors: list[str] = Field(default_factory=list, max_length=30)
    one_shot: bool = False

    model_config = ConfigDict(extra="ignore")


class SubmitIn(BaseModel):
    date: date
    wordlist_id: int | None = None
    results: list[SubmitResult] = Field(min_length=1, max_length=MAX_SUBMIT_RESULTS)
    started_at: datetime | None = None
    duration_sec: int | None = Field(default=None, ge=0, le=86400)


class SubmitOut(BaseModel):
    date: date
    total: int
    one_shot: int
    retry: int


class DashboardOut(BaseModel):
    total: int
    started: int
    mastered: int
    cycling: int
    daily: int
    unstarted: int
    est_days: int
    new_words_per_day: int
    next_review_count: int


class WordOut(BaseModel):
    id: int
    word: str
    cn: str
    added_on: date
    status: str
    valid: bool = True


class WordValidIn(BaseModel):
    valid: bool


class AdminWordlistOut(BaseModel):
    id: int
    name: str
    kind: str
    owner: str
    total: int
    created_on: date


class AdminWordOut(BaseModel):
    id: int
    word: str
    cn: str
    ex: str
    example_cn: str
    valid_flag: bool
    added_on: date


class AdminWordUpdate(BaseModel):
    word: str | None = Field(default=None, min_length=1, max_length=255)
    cn: str | None = Field(default=None, max_length=512)
    ex: str | None = Field(default=None, max_length=1024)
    example_cn: str | None = Field(default=None, max_length=1024)
    valid_flag: bool | None = None


class HistoryPoint(BaseModel):
    date: date
    status: str | None


class NextOut(BaseModel):
    date: date
    count: int
    items: list[dict]


class ImportWord(BaseModel):
    word: str = Field(min_length=1, max_length=255)
    cn: str = Field(default="", max_length=512)
    ex: str = Field(default="", max_length=1024)


class ImportIn(BaseModel):
    wordlist_id: int | None = None
    words: list[ImportWord] = Field(min_length=1, max_length=MAX_IMPORT_WORDS)


class ImportOut(BaseModel):
    inserted: int
    total: int
    audio_ok: bool
    audio_failed: list[str]
    skipped: list[str]


# ---- 模板背诵（每日固定全量复习，不走艾宾浩斯）----

class TemplateSentenceItem(BaseModel):
    word_id: int
    sentence: str
    cue: str          # 中文段落指示词（框架提示，非翻译）
    audio_url: str


class TemplateSectionOut(BaseModel):
    name: str
    audio_url: str = ""   # 整篇音频
    items: list[TemplateSentenceItem]


class TemplateTodayOut(BaseModel):
    date: date
    sections: list[TemplateSectionOut]
    submitted_summary: dict | None = None


class TemplateSubmitResult(BaseModel):
    word_id: int
    attempts: int = Field(ge=0, le=1000)
    errors: list[str] = Field(default_factory=list, max_length=30)
    one_shot: bool = False

    model_config = ConfigDict(extra="ignore")


class TemplateSubmitIn(BaseModel):
    date: date
    wordlist_id: int
    results: list[TemplateSubmitResult] = Field(
        min_length=1, max_length=MAX_SUBMIT_RESULTS)
    started_at: datetime | None = None
    duration_sec: int | None = Field(default=None, ge=0, le=86400)


class TemplateSubmitOut(BaseModel):
    date: date
    total: int
    one_shot: int
    retry: int


# ---- 按天锻炼记录（学情洞察数据源）----

class ExerciseIn(BaseModel):
    date: date
    type: str = Field(pattern="^(aerobic|anaerobic|mixed|none)$")
    time_of_day: str | None = Field(default=None, pattern="^(morning|noon|evening)$")
    duration_min: int | None = Field(default=None, ge=0, le=1440)
    note: str | None = Field(default=None, max_length=255)
    source: str = Field(default="logged", pattern="^(logged|recalled)$")


class ExerciseOut(BaseModel):
    date: date
    type: str
    time_of_day: str | None
    duration_min: int | None
    note: str | None
    source: str


class ExerciseBatchIn(BaseModel):
    items: list[ExerciseIn] = Field(min_length=1, max_length=400)


# ---- 学情洞察自定义卡片 ----

class InsightCardIn(BaseModel):
    title: str = Field(min_length=1, max_length=64)
    dimension: str = Field(min_length=1, max_length=32)
    metric: str = Field(min_length=1, max_length=32)
    filters: dict | None = None
    preset_key: str | None = Field(default=None, max_length=32)


class InsightCardOut(BaseModel):
    id: int
    title: str
    dimension: str
    metric: str
    filters: dict | None
    sort: int
    preset_key: str | None


class InsightReorderIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)


# ---- WE 范文背诵 ----

class EssayIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    prompt: str | None = Field(default=None, max_length=2000)
    paragraphs: list[str] = Field(min_length=2, max_length=12)

    model_config = ConfigDict(extra="ignore")


class EssayOut(BaseModel):
    id: int
    title: str
    prompt: str | None
    added_on: date
    status: str
    paragraphs: int


class EssayDetailOut(BaseModel):
    id: int
    title: str
    prompt: str | None
    added_on: date
    status: str
    paragraphs: list[str]


class EssayUpdateIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    prompt: str | None = Field(default=None, max_length=2000)
    paragraphs: list[str] = Field(min_length=2, max_length=12)

    model_config = ConfigDict(extra="ignore")


class EssayGradeIn(BaseModel):
    essay_id: int
    user_text: str = Field(default="", max_length=20000)
    paragraph_texts: list[str] | None = Field(default=None, max_length=12)
    paragraph_index: int | None = Field(default=None, ge=0, le=11)

    model_config = ConfigDict(extra="ignore")


class EssaySubmitResult(BaseModel):
    essay_id: int
    user_text: str = Field(default="", max_length=20000)
    paragraph_texts: list[str] | None = Field(default=None, max_length=12)
    attempts: int = Field(default=1, ge=0, le=1000)
    started_at: datetime | None = None
    duration_sec: int | None = Field(default=None, ge=0, le=86400)

    model_config = ConfigDict(extra="ignore")


class EssaySubmitIn(BaseModel):
    date: _dt.date | None = None
    results: list[EssaySubmitResult] = Field(min_length=1, max_length=50)
    started_at: datetime | None = None
    duration_sec: int | None = Field(default=None, ge=0, le=86400)


class EssayCommitIn(BaseModel):
    """单篇过关即落库：默写文本 + 本篇计时。"""
    user_text: str = Field(default="", max_length=20000)
    paragraph_texts: list[str] | None = Field(default=None, max_length=12)
    attempts: int = Field(default=1, ge=0, le=1000)
    started_at: datetime | None = None
    duration_sec: int | None = Field(default=None, ge=0, le=86400)

    model_config = ConfigDict(extra="ignore")
