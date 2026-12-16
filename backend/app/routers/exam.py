"""出题与批改路由"""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from typing import List, Optional
from app.core.llm_config import LLMConfig, require_llm_config
from app.core.ratelimit import RateLimiter, client_ip
from app.core.security import get_optional_user
from app.knowledge.majors import normalize_major_id
from app.services.exam_service import get_exam
from app.services.grading_service import get_grade

router = APIRouter(prefix="/api/exam", tags=["出题批改"])

# 判题接口对游客开放（会真的执行提交代码），单独限流，避免被当成压测/挖矿入口。
# 单 IP 每分钟 10 次：正常练习足够，脚本刷则立即被挡住。
GRADE_RATE_LIMIT_PER_MIN = 10
_grade_limiter = RateLimiter(GRADE_RATE_LIMIT_PER_MIN)


def _checked_major(value: Optional[str]) -> Optional[str]:
    """校验专业 ID；未传返回 None，未知专业直接 400，避免静默回退到计算机。"""
    if value is None or not str(value).strip():
        return None
    major_id = normalize_major_id(value)
    if not major_id:
        raise HTTPException(status_code=400, detail=f"未知专业: {value}")
    return major_id


class GenerateRequest(BaseModel):
    concept: str
    qtype: str = "any"  # choice / judge / code / any
    difficulty: str = "medium"  # easy / medium / hard
    # 知识点所属专业知识库；缺省为计算机科学
    major: Optional[str] = None
    # 最近用过的切入角度（浏览器本地维护的轻量指纹），用于连续出题时轮换
    avoid_variants: Optional[List[str]] = None


class PaperRequest(BaseModel):
    concepts: Optional[List[str]] = None
    # 与 concepts 按下标对齐的专业 ID；缺省为计算机科学
    majors: Optional[List[str]] = None
    count: int = 5
    qtypes: Optional[List[str]] = None


class GradeRequest(BaseModel):
    # 个人练习是浏览器本地数据，判题时把题目快照（含 grading_plan）随请求发来；
    # 班级作业则由服务端从快照读取，不经过这个接口。
    question: dict
    answer: Optional[str] = Field(None, max_length=20000)
    code: Optional[str] = Field(None, max_length=20000)


@router.post("/generate")
async def generate_question(req: GenerateRequest, config: LLMConfig = Depends(require_llm_config)):
    exam = get_exam(config)
    return await exam.generate_question(
        req.concept, req.qtype, req.difficulty,
        avoid_variants=req.avoid_variants, major=_checked_major(req.major),
    )


@router.post("/paper")
async def generate_paper(req: PaperRequest, config: LLMConfig = Depends(require_llm_config)):
    """生成一份试卷（多道题，自动从所选专业知识图谱选知识点）"""
    exam = get_exam(config)
    majors = [_checked_major(m) for m in req.majors] if req.majors else None
    return await exam.generate_paper(req.concepts, req.count, req.qtypes, majors=majors)


@router.post("/grade")
async def grade_code(
    req: GradeRequest,
    request: Request,
    user: Optional[dict] = Depends(get_optional_user),
):
    """按题目快照中的判题方案做确定性判分，不调用 LLM、不需要 Key。"""
    if not req.question:
        raise HTTPException(status_code=400, detail="缺少题目快照 question")
    # 游客按 IP 限流；已登录用户有账号约束，不再重复计数
    if not user:
        ok, _remaining = _grade_limiter.check(f"ip:{client_ip(request)}")
        if not ok:
            raise HTTPException(
                status_code=429,
                detail=f"判题请求过于频繁，请稍后再试（每分钟 {GRADE_RATE_LIMIT_PER_MIN} 次）",
                headers={"Retry-After": "60"},
            )
    grade = get_grade()
    try:
        return grade.grade(req.question, answer=req.answer or "", code=req.code or "")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"判题失败: {e}") from e
