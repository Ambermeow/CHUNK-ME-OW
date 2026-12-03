"""词库导入（§5）：按词库查重写库 + 缺失音频即时生成。"""
from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from ..config import practice_today
from ..database import get_db
from ..deps import get_current_user
from ..models import User, Word
from ..schemas import ImportIn, ImportOut
from ..services import wordlists as wl_svc
from ..services.audio import backfill_example_audio, ensure_audio, lib_name
from ..services.spelling import to_british

router = APIRouter(tags=["vocab"])


@router.post("/vocab/import", response_model=ImportOut)
def import_vocab(body: ImportIn, background_tasks: BackgroundTasks,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    wl = wl_svc.resolve(db, user.id, body.wordlist_id)
    existing = {w.word for w in db.query(Word).filter(
        Word.user_id == user.id, Word.wordlist_id == wl.id).all()}
    today = practice_today()
    inserted = 0
    skipped = []
    seen = set()
    audio_failed = []
    new_words = []
    for item in body.words:
        # 入库统一英式拼写（美式→英式映射，见 services.spelling）
        word = to_british(item.word.strip())
        if not word or word in existing or word in seen:
            if word and (word in existing or word in seen):
                skipped.append(word)
            continue
        seen.add(word)
        w = Word(user_id=user.id, wordlist_id=wl.id, word=word,
                 cn=item.cn.strip(), ex=to_british(item.ex.strip()),
                 added_on=today, audio=lib_name(word))
        db.add(w)
        new_words.append(w)
        inserted += 1
    db.commit()

    for word in seen:
        if not ensure_audio(word):
            audio_failed.append(word)

    # 例句音频：导入返回后后台自动补齐，不阻塞响应（词音频仍同步生成）
    ids = [w.id for w in new_words]
    if ids:
        background_tasks.add_task(backfill_example_audio, ids)

    total = db.query(Word).filter(
        Word.user_id == user.id, Word.wordlist_id == wl.id).count()
    return ImportOut(inserted=inserted, total=total,
                     audio_ok=not audio_failed, audio_failed=audio_failed,
                     skipped=sorted(set(skipped)))
