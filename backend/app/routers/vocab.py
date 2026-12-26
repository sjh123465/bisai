"""自定义词书路由 — 上传、列表、读取、删除（按用户隔离，需登录）。"""
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.core.security import get_current_user
from app.services.vocab_service import (
    MAX_FILE_BYTES,
    VocabError,
    VocabNotFoundError,
    VocabValidationError,
    get_vocab_service,
)

router = APIRouter(prefix="/api/vocab", tags=["背单词"])


@router.get("/books")
async def list_vocab_books(user: dict = Depends(get_current_user)):
    return {"books": get_vocab_service().list_books(user["username"])}


@router.post("/books")
async def upload_vocab_book(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    """导入自定义词书（.json / .csv / .txt，≤2MB、≤20000 词）。"""
    try:
        raw = await file.read(MAX_FILE_BYTES + 1)
        meta = get_vocab_service().create_book(user["username"], file.filename or "book.txt", raw)
    except (VocabValidationError, VocabError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"book": meta}


@router.get("/books/{book_id}")
async def get_vocab_book(book_id: str, user: dict = Depends(get_current_user)):
    try:
        return get_vocab_service().get_book(user["username"], book_id)
    except VocabNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/books/{book_id}")
async def delete_vocab_book(book_id: str, user: dict = Depends(get_current_user)):
    try:
        get_vocab_service().delete_book(user["username"], book_id)
    except VocabNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True}
