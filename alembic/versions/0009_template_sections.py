"""template_sections: 模板词库分节（1 section = 1 套完整模板）

- 新建 template_sections（wordlist_id + name 唯一）
- words 增加 section_id；唯一约束改为 (user_id, wordlist_id, section_id, word)，
  模板句允许跨 section 重复；普通词 section_id=NULL
- SQLite 用原生 DDL 重建 words（与 0003 同模式）

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-02
"""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"

    op.create_table(
        "template_sections",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("wordlist_id", sa.Integer(),
                  sa.ForeignKey("wordlists.id"), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("audio", sa.String(64), nullable=True),
        sa.UniqueConstraint("wordlist_id", "name"),
    )
    op.create_index("ix_template_sections_wordlist_id",
                    "template_sections", ["wordlist_id"])

    if is_sqlite:
        op.execute("PRAGMA legacy_alter_table = ON")
        op.execute("""
            CREATE TABLE words_new (
                id INTEGER NOT NULL PRIMARY KEY,
                user_id INTEGER REFERENCES users(id),
                wordlist_id INTEGER NOT NULL REFERENCES wordlists(id),
                section_id INTEGER REFERENCES template_sections(id),
                word VARCHAR(255) NOT NULL,
                cn VARCHAR(512),
                ex VARCHAR(1024),
                valid_flag BOOLEAN DEFAULT '1' NOT NULL,
                example_cn VARCHAR(1024),
                example_audio VARCHAR(64),
                note VARCHAR(1024),
                added_on DATE NOT NULL,
                audio VARCHAR(64),
                UNIQUE (user_id, wordlist_id, section_id, word)
            )
        """)
        op.execute(
            "INSERT INTO words_new "
            "(id, user_id, wordlist_id, section_id, word, cn, ex, valid_flag, "
            " example_cn, example_audio, note, added_on, audio) "
            "SELECT id, user_id, wordlist_id, NULL, word, cn, ex, valid_flag, "
            " example_cn, example_audio, note, added_on, audio FROM words"
        )
        op.execute("DROP TABLE words")
        op.execute("ALTER TABLE words_new RENAME TO words")
        op.create_index("ix_words_user_id", "words", ["user_id"])
        op.create_index("ix_words_wordlist_id", "words", ["wordlist_id"])
        op.execute("PRAGMA legacy_alter_table = OFF")
    else:
        op.add_column("words", sa.Column("section_id", sa.Integer(), nullable=True))
        op.create_foreign_key("words_section_id_fkey", "words",
                              "template_sections", ["section_id"], ["id"])
        op.drop_constraint("words_user_id_wordlist_id_word_key", "words")
        op.create_unique_constraint("words_user_id_wordlist_id_section_id_word_key",
                                    "words", ["user_id", "wordlist_id",
                                              "section_id", "word"])


def downgrade() -> None:
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"

    if is_sqlite:
        op.execute("PRAGMA legacy_alter_table = ON")
        op.execute("""
            CREATE TABLE words_old (
                id INTEGER NOT NULL PRIMARY KEY,
                user_id INTEGER REFERENCES users(id),
                wordlist_id INTEGER NOT NULL REFERENCES wordlists(id),
                word VARCHAR(255) NOT NULL,
                cn VARCHAR(512),
                ex VARCHAR(1024),
                valid_flag BOOLEAN DEFAULT '1' NOT NULL,
                example_cn VARCHAR(1024),
                example_audio VARCHAR(64),
                note VARCHAR(1024),
                added_on DATE NOT NULL,
                audio VARCHAR(64),
                UNIQUE (user_id, wordlist_id, word)
            )
        """)
        op.execute(
            "INSERT INTO words_old "
            "(id, user_id, wordlist_id, word, cn, ex, valid_flag, "
            " example_cn, example_audio, note, added_on, audio) "
            "SELECT id, user_id, wordlist_id, word, cn, ex, valid_flag, "
            " example_cn, example_audio, note, added_on, audio FROM words"
        )
        op.execute("DROP TABLE words")
        op.execute("ALTER TABLE words_old RENAME TO words")
        op.create_index("ix_words_user_id", "words", ["user_id"])
        op.create_index("ix_words_wordlist_id", "words", ["wordlist_id"])
        op.execute("PRAGMA legacy_alter_table = OFF")
    else:
        op.drop_constraint("words_user_id_wordlist_id_section_id_word_key", "words")
        op.create_unique_constraint("words_user_id_wordlist_id_word_key",
                                    "words", ["user_id", "wordlist_id", "word"])
        op.drop_constraint("words_section_id_fkey", "words")
        op.drop_column("words", "section_id")

    op.drop_index("ix_template_sections_wordlist_id", "template_sections")
    op.drop_table("template_sections")
