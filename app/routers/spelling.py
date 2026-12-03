"""美式→英式拼写映射表：供前端判词与提示使用（静态数据，无需鉴权）。"""
from fastapi import APIRouter

from ..services.spelling import US_TO_UK

router = APIRouter(tags=["spelling"])


@router.get("/spelling/map")
def spelling_map():
    return {"map": US_TO_UK}
