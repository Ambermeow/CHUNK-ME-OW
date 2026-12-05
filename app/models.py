"""数据库 Schema（§4）。所有业务表带 user_id，查询强制过滤。"""
from datetime import date, datetime, timezone

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer,
                        String, Text, UniqueConstraint, false, true)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    is_admin: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UserSettings(Base):
    __tablename__ = "user_settings"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    llm_model: Mapped[str | None] = mapped_column(String(128))
    api_key_encrypted: Mapped[str | None] = mapped_column(String(512))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user: Mapped[User] = relationship()


class Wordlist(Base):
    """词库：user_id 为 NULL 表示系统预制词库（供用户复制进账户）。"""
    __tablename__ = "wordlists"
    __table_args__ = (UniqueConstraint("user_id", "name"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), default="custom", nullable=False)  # custom | system
    new_words_per_day: Mapped[int | None] = mapped_column(Integer)  # None = 用环境变量默认
    created_on: Mapped[date] = mapped_column(Date, nullable=False)


class TemplateSection(Base):
    """模板词库的分节：1 section = 1 套完整模板（如 DI 模板）。"""
    __tablename__ = "template_sections"
    __table_args__ = (UniqueConstraint("wordlist_id", "name"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    wordlist_id: Mapped[int] = mapped_column(
        ForeignKey("wordlists.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    audio: Mapped[str | None] = mapped_column(String(64))  # 整篇音频文件名


class Word(Base):
    __tablename__ = "words"
    __table_args__ = (UniqueConstraint("user_id", "wordlist_id", "section_id", "word"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)  # NULL = 预制词
    wordlist_id: Mapped[int] = mapped_column(ForeignKey("wordlists.id"), nullable=False, index=True)
    section_id: Mapped[int | None] = mapped_column(ForeignKey("template_sections.id"))  # 模板句所属分节
    word: Mapped[str] = mapped_column(String(255), nullable=False)
    cn: Mapped[str | None] = mapped_column(String(512))
    ex: Mapped[str | None] = mapped_column(String(1024))
    valid_flag: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, server_default=true())
    example_cn: Mapped[str | None] = mapped_column(String(1024))  # ex 列例句的中文释义
    example_audio: Mapped[str | None] = mapped_column(String(64))  # 例句发音音频文件名
    note: Mapped[str | None] = mapped_column(String(1024))  # 备注
    added_on: Mapped[date] = mapped_column(Date, nullable=False)
    audio: Mapped[str | None] = mapped_column(String(64))

    progress: Mapped["WordProgress | None"] = relationship(
        back_populates="word", uselist=False)


class WordProgress(Base):
    __tablename__ = "word_progress"
    __table_args__ = (UniqueConstraint("user_id", "word_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    word_id: Mapped[int] = mapped_column(ForeignKey("words.id"), nullable=False)
    started: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    started_on: Mapped[date | None] = mapped_column(Date)        # 首次开始练习日（新词上限当天差额用）
    phase: Mapped[str | None] = mapped_column(String(8))          # 'cycle' | 'daily'
    cycle_start: Mapped[date | None] = mapped_column(Date)
    last_done: Mapped[date | None] = mapped_column(Date)
    s1: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    s2: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    s4: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    s7: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    s15: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mastered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    word: Mapped[Word] = relationship(back_populates="progress")


class PracticeSession(Base):
    __tablename__ = "practice_sessions"
    __table_args__ = (UniqueConstraint("user_id", "wordlist_id", "date"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    wordlist_id: Mapped[int] = mapped_column(ForeignKey("wordlists.id"), nullable=False, index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    total: Mapped[int] = mapped_column(Integer, default=0)
    one_shot: Mapped[int] = mapped_column(Integer, default=0)
    retry: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_sec: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SessionItem(Base):
    __tablename__ = "session_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("practice_sessions.id"), index=True)
    word_id: Mapped[int] = mapped_column(ForeignKey("words.id"), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    errors: Mapped[list | None] = mapped_column(JSON)             # 当日历次错误输入
    one_shot: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status_before: Mapped[str | None] = mapped_column(String(8))
    status_after: Mapped[str | None] = mapped_column(String(8))


class ExerciseLog(Base):
    """按天体育锻炼记录（学情洞察用）。user_id + date 唯一。"""
    __tablename__ = "exercise_log"
    __table_args__ = (UniqueConstraint("user_id", "date"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    type: Mapped[str] = mapped_column(String(16), nullable=False)   # aerobic|anaerobic|mixed|none
    time_of_day: Mapped[str | None] = mapped_column(String(8))      # morning|noon|evening
    duration_min: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String(255))
    source: Mapped[str] = mapped_column(String(8), default="logged", nullable=False)  # logged|recalled
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class InsightCard(Base):
    """学情洞察自定义卡片：dimension × metric × filters，按 sort 排序。"""
    __tablename__ = "insight_cards"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(64), nullable=False)
    dimension: Mapped[str] = mapped_column(String(32), nullable=False)
    metric: Mapped[str] = mapped_column(String(32), nullable=False)
    filters: Mapped[dict | None] = mapped_column(JSON)   # {wordlist_id, start, end}
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    preset_key: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Essay(Base):
    """WE 范文：标题 + 分段正文（独立于 Word，艾宾浩斯按篇推进）。"""
    __tablename__ = "essays"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    prompt: Mapped[str | None] = mapped_column(Text)   # 对应 WE 题目（背诵 cue）
    valid_flag: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, server_default=true())
    added_on: Mapped[date] = mapped_column(Date, nullable=False)


class EssayParagraph(Base):
    __tablename__ = "essay_paragraphs"
    __table_args__ = (UniqueConstraint("essay_id", "sort"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    essay_id: Mapped[int] = mapped_column(ForeignKey("essays.id"), nullable=False, index=True)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)


class EssayProgress(Base):
    """镜像 WordProgress 的艾宾浩斯阶段（按篇）。"""
    __tablename__ = "essay_progress"
    __table_args__ = (UniqueConstraint("user_id", "essay_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    essay_id: Mapped[int] = mapped_column(ForeignKey("essays.id"), nullable=False)
    started: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    started_on: Mapped[date | None] = mapped_column(Date)
    phase: Mapped[str | None] = mapped_column(String(8))
    cycle_start: Mapped[date | None] = mapped_column(Date)
    last_done: Mapped[date | None] = mapped_column(Date)
    s1: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    s2: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    s4: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    s7: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    s15: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mastered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class EssaySession(Base):
    __tablename__ = "essay_sessions"
    __table_args__ = (UniqueConstraint("user_id", "date"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    total: Mapped[int] = mapped_column(Integer, default=0)
    one_shot: Mapped[int] = mapped_column(Integer, default=0)
    retry: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_sec: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EssaySessionItem(Base):
    __tablename__ = "essay_session_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("essay_sessions.id"), index=True)
    essay_id: Mapped[int] = mapped_column(ForeignKey("essays.id"), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    one_shot: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    status_before: Mapped[str | None] = mapped_column(String(8))
    status_after: Mapped[str | None] = mapped_column(String(8))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_sec: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[dict | None] = mapped_column(JSON)   # 逐段 ops/acc/标记
