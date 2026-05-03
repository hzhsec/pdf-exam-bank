from pathlib import Path
import shutil
import sys
from typing import Dict, List, Optional
import base64
import hashlib
import hmac
import json
import random
import re
import sqlite3
import time
import urllib.error
import urllib.request

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
PARSER_DIR = PROJECT_ROOT / "parser"
if str(PARSER_DIR) not in sys.path:
    sys.path.insert(0, str(PARSER_DIR))

from runtime_config import (  # noqa: E402
    CONFIG_PATH,
    ensure_runtime_config,
    get_default_pdf_path,
    read_runtime_config,
    write_runtime_config,
)
from pdf_parser import PDFQuestionParser  # noqa: E402


app = FastAPI(title="题库 API", description="在线刷题系统后端服务")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "question_bank.db"
DATA_DIR = BASE_DIR.parent / "data"
IMAGES_DIR = BASE_DIR.parent / "images"
UPLOADS_DIR = BASE_DIR.parent / "uploads"
DATA_DIR.mkdir(parents=True, exist_ok=True)
IMAGES_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
APP_CONFIG = ensure_runtime_config(interactive=False)
AUTH_USERNAME = APP_CONFIG["username"]
AUTH_PASSWORD = APP_CONFIG["password"]
TOKEN_TTL_SECONDS = 86400 * 30
AUTH_SECRET = hashlib.sha256(f"{AUTH_USERNAME}:{AUTH_PASSWORD}:question-bank".encode("utf-8")).digest()

app.mount("/images", StaticFiles(directory=str(IMAGES_DIR)), name="images")


class UserAnswer(BaseModel):
    question_id: int
    selected_option: str


class LoginRequest(BaseModel):
    username: str
    password: str


class ProgressUpdate(BaseModel):
    question_id: int
    practice_mode: str = "normal"
    random_seed: Optional[int] = None


class AIConfigUpdate(BaseModel):
    provider: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model_name: Optional[str] = None
    enabled: bool = True


class AIAnalysisRequest(BaseModel):
    provider: Optional[str] = None
    force_refresh: bool = False


class AIConfigTestRequest(BaseModel):
    provider: Optional[str] = None
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model_name: Optional[str] = None
    enabled: bool = True


class QuestionResponse(BaseModel):
    id: int
    question: str
    options: Dict[str, str]
    images: List[str]
    has_answered: bool = False
    user_answer: Optional[str] = None
    correct_answer: Optional[str] = None
    is_correct: Optional[bool] = None


def reload_runtime_auth() -> Dict[str, str]:
    """重新加载账号密码配置。"""
    global APP_CONFIG, AUTH_USERNAME, AUTH_PASSWORD, AUTH_SECRET

    APP_CONFIG = ensure_runtime_config(interactive=False)
    AUTH_USERNAME = APP_CONFIG["username"]
    AUTH_PASSWORD = APP_CONFIG["password"]
    AUTH_SECRET = hashlib.sha256(
        f"{AUTH_USERNAME}:{AUTH_PASSWORD}:question-bank".encode("utf-8")
    ).digest()
    return APP_CONFIG


def clear_learning_state():
    """切换题库后清空旧学习记录，避免题号错位。"""
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute("DELETE FROM user_answers")
    cursor.execute("DELETE FROM wrong_answers")
    cursor.execute("DELETE FROM learning_progress")
    cursor.execute("DELETE FROM ai_analysis_cache")
    cursor.execute("DELETE FROM ai_analysis_cache_shared")
    connection.commit()
    connection.close()


def clear_generated_images():
    """清空旧图片，避免切换题库后残留无关图片。"""
    if IMAGES_DIR.exists():
        shutil.rmtree(IMAGES_DIR, ignore_errors=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)


def clear_uploaded_pdfs():
    """清空旧上传 PDF，避免题库来源混乱。"""
    if UPLOADS_DIR.exists():
        shutil.rmtree(UPLOADS_DIR, ignore_errors=True)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


def ensure_runtime_directories():
    """确保运行期目录存在。"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


def save_default_pdf_to_config(pdf_path: Path):
    """将当前题库写回 conf.txt。"""
    runtime_config = read_runtime_config()
    resolved = pdf_path.resolve()
    try:
        runtime_config["default_pdf"] = str(resolved.relative_to(PROJECT_ROOT))
    except ValueError:
        runtime_config["default_pdf"] = str(resolved)
    write_runtime_config(runtime_config)


def parse_pdf_to_database(pdf_path: Path) -> Dict[str, int]:
    """解析 PDF 并导入数据库。"""
    ensure_runtime_directories()
    clear_generated_images()

    parser = PDFQuestionParser(
        pdf_path=str(pdf_path),
        output_dir=str(DATA_DIR),
        image_dir=str(IMAGES_DIR),
    )
    parser.parse()
    parser.save_to_json()

    clear_learning_state()
    imported_count = load_questions_from_json()
    save_default_pdf_to_config(pdf_path)

    stats = parser.get_statistics()
    stats["imported_count"] = imported_count
    return stats


def save_uploaded_pdf(upload_file: UploadFile) -> Path:
    """保存用户上传的 PDF 文件。"""
    original_name = Path(upload_file.filename or "uploaded.pdf").name
    if not original_name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="只支持上传 PDF 文件")

    clear_uploaded_pdfs()
    target_path = UPLOADS_DIR / original_name
    try:
        with target_path.open("wb") as output_file:
            shutil.copyfileobj(upload_file.file, output_file)
    finally:
        upload_file.file.close()
    return target_path


def build_auth_token(username: str) -> str:
    expires_at = int(time.time()) + TOKEN_TTL_SECONDS
    payload = f"{username}:{expires_at}"
    signature = hmac.new(AUTH_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    token = f"{payload}:{signature}"
    return base64.urlsafe_b64encode(token.encode("utf-8")).decode("utf-8")


def verify_auth_token(token: str) -> bool:
    if not token:
        return False
    try:
        decoded = base64.urlsafe_b64decode(token.encode("utf-8")).decode("utf-8")
        username, expires_at, signature = decoded.rsplit(":", 2)
        expected_payload = f"{username}:{expires_at}"
        expected_signature = hmac.new(
            AUTH_SECRET,
            expected_payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(signature, expected_signature):
            return False
        if username != AUTH_USERNAME:
            return False
        return int(expires_at) >= int(time.time())
    except (ValueError, TypeError, base64.binascii.Error):
        return False


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    # 登录接口和静态资源保持开放，其余接口统一校验登录态
    public_paths = {"/", "/auth/login", "/docs", "/openapi.json", "/redoc"}
    request_path = request.url.path
    if request_path in public_paths:
        return await call_next(request)

    authorization = request.headers.get("Authorization", "")
    scheme, _, token = authorization.partition(" ")
    bearer_token = token.strip() if scheme.lower() == "bearer" else ""
    query_token = request.query_params.get("token", "").strip()
    auth_token = bearer_token or query_token
    if not verify_auth_token(auth_token):
        return JSONResponse(
            status_code=401,
            content={"detail": "未登录或登录已失效，请重新登录"},
        )

    return await call_next(request)


def get_db_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def get_provider_defaults(provider: str) -> Dict[str, str]:
    providers = {
        "deepseek": {
            "provider": "deepseek",
            "base_url": "https://api.deepseek.com/v1/chat/completions",
            "model_name": "deepseek-chat",
        },
        "minimax": {
            "provider": "minimax",
            "base_url": "https://api.minimaxi.com/v1/chat/completions",
            "model_name": "MiniMax-M2.1",
        },
        "custom": {
            "provider": "custom",
            "base_url": "",
            "model_name": "",
        },
    }
    normalized = (provider or "").lower()
    if normalized not in providers:
        raise HTTPException(status_code=400, detail="不支持的 AI 提供商")
    return providers[normalized]


def mask_api_key(api_key: Optional[str]) -> Optional[str]:
    if not api_key:
        return None
    if len(api_key) <= 8:
        return "*" * len(api_key)
    return f"{api_key[:4]}{'*' * (len(api_key) - 8)}{api_key[-4:]}"


def init_database():
    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY,
            question TEXT NOT NULL,
            options TEXT NOT NULL,
            images TEXT,
            answer TEXT,
            analysis TEXT
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS user_answers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question_id INTEGER NOT NULL,
            selected_option TEXT NOT NULL,
            is_correct BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (question_id) REFERENCES questions(id)
        )
        """
    )
    cursor.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_user_answers_question_id
        ON user_answers(question_id)
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS wrong_answers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question_id INTEGER NOT NULL,
            selected_option TEXT NOT NULL,
            correct_option TEXT,
            wrong_count INTEGER DEFAULT 1,
            consecutive_correct INTEGER DEFAULT 0,
            last_wrong_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (question_id) REFERENCES questions(id)
        )
        """
    )
    cursor.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_wrong_answers_question_id
        ON wrong_answers(question_id)
        """
    )

    try:
        cursor.execute("SELECT consecutive_correct FROM wrong_answers LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("ALTER TABLE wrong_answers ADD COLUMN consecutive_correct INTEGER DEFAULT 0")

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS learning_progress (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            question_id INTEGER NOT NULL DEFAULT 1,
            practice_mode TEXT NOT NULL DEFAULT 'normal',
            random_seed INTEGER,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS ai_settings (
            provider TEXT PRIMARY KEY,
            api_key TEXT,
            base_url TEXT,
            model_name TEXT,
            enabled BOOLEAN DEFAULT TRUE,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS ai_analysis_cache (
            question_id INTEGER NOT NULL,
            provider TEXT NOT NULL,
            model_name TEXT NOT NULL,
            analysis TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (question_id, provider, model_name)
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS ai_analysis_cache_shared (
            question_id INTEGER PRIMARY KEY,
            provider TEXT NOT NULL,
            model_name TEXT NOT NULL,
            analysis TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    connection.commit()
    connection.close()


def load_questions_from_json():
    json_path = DATA_DIR / "questions.json"
    if not json_path.exists():
        return 0

    with open(json_path, "r", encoding="utf-8") as file:
        questions = json.load(file)

    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute("DELETE FROM questions")

    imported_count = 0
    for question in questions:
        cursor.execute(
            """
            INSERT INTO questions (id, question, options, images, answer, analysis)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                question.get("id"),
                question.get("question", ""),
                json.dumps(question.get("options", {}), ensure_ascii=False),
                json.dumps(question.get("images", []), ensure_ascii=False),
                question.get("answer"),
                question.get("analysis"),
            ),
        )
        imported_count += 1

    connection.commit()
    connection.close()
    return imported_count


def get_ai_config(provider: str) -> Dict:
    defaults = get_provider_defaults(provider)
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute(
        """
        SELECT provider, api_key, base_url, model_name, enabled, updated_at
        FROM ai_settings
        WHERE provider = ?
        """,
        (defaults["provider"],),
    )
    row = cursor.fetchone()
    connection.close()

    config = {
        "provider": defaults["provider"],
        "api_key": None,
        "base_url": defaults["base_url"],
        "model_name": defaults["model_name"],
        "enabled": True,
        "updated_at": None,
    }
    if row:
        config.update(
            {
                "provider": row["provider"],
                "api_key": row["api_key"],
                "base_url": row["base_url"] or defaults["base_url"],
                "model_name": row["model_name"] or defaults["model_name"],
                "enabled": bool(row["enabled"]),
                "updated_at": row["updated_at"],
            }
        )
    return config


def serialize_ai_config(config: Dict) -> Dict:
    return {
        "provider": config["provider"],
        "base_url": config["base_url"],
        "model_name": config["model_name"],
        "enabled": bool(config["enabled"]),
        "has_api_key": bool(config.get("api_key")),
        "masked_api_key": mask_api_key(config.get("api_key")),
        "updated_at": config.get("updated_at"),
    }


def build_ai_messages(question_row: sqlite3.Row) -> List[Dict[str, str]]:
    options = json.loads(question_row["options"])
    option_lines = "\n".join(f"{key}. {value}" for key, value in options.items())
    answer = question_row["answer"] or "未知"
    base_analysis = question_row["analysis"] or "暂无题库解析"
    prompt = (
        "请用中文简明讲解下面这道单选题，并按 Markdown 输出。\n"
        "整体尽量精简，控制在 4 个短小段落内，优先讲结论和关键理由，不要长篇展开。\n"
        "要求包含以下小节：\n"
        "## 正确答案\n"
        "## 解题思路\n"
        "## 选项分析\n"
        "## 易错点提醒\n"
        "每个小节 1 到 3 句即可；选项分析只需简要说明正确项为什么对、其余项为什么不对。\n\n"
        f"题目：{question_row['question']}\n"
        f"选项：\n{option_lines}\n"
        f"标准答案：{answer}\n"
        f"题库原解析：{base_analysis}"
    )
    return [
        {
            "role": "system",
            "content": "你是一名严谨的考试辅导老师。请输出准确、清晰、偏精简的中文 Markdown 讲解，避免冗长废话。",
        },
        {"role": "user", "content": prompt},
    ]


def build_ai_test_messages() -> List[Dict[str, str]]:
    return [
        {
            "role": "system",
            "content": "你是接口连通性测试助手。",
        },
        {
            "role": "user",
            "content": "请只回复：连接成功",
        },
    ]


def call_ai_analysis(config: Dict, messages: List[Dict[str, str]]) -> str:
    if not config.get("enabled"):
        raise HTTPException(status_code=400, detail="当前 AI 提供商未启用")
    if not config.get("api_key"):
        raise HTTPException(status_code=400, detail="请先配置 API Key")
    if not config.get("base_url"):
        raise HTTPException(status_code=400, detail="请先配置 Base URL")
    if not config.get("model_name"):
        raise HTTPException(status_code=400, detail="请先配置模型名称")

    payload = {
        "model": config["model_name"],
        "messages": messages,
        "temperature": 0.3,
        "stream": False,
    }
    request = urllib.request.Request(
        config["base_url"],
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config['api_key']}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            response_data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        raise HTTPException(status_code=502, detail=f"AI 接口调用失败: {detail or exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise HTTPException(status_code=502, detail=f"AI 网络请求失败: {exc.reason}") from exc

    try:
        content = response_data["choices"][0]["message"]["content"].strip()
        return re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL | re.IGNORECASE).strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="AI 返回格式无法识别") from exc


def get_cached_ai_analysis(question_id: int, provider: str, model_name: str) -> Optional[Dict]:
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute(
        """
        SELECT analysis, updated_at, provider, model_name
        FROM ai_analysis_cache_shared
        WHERE question_id = ?
        """,
        (question_id,),
    )
    row = cursor.fetchone()
    connection.close()
    if not row:
        return None
    return {
        "analysis": row["analysis"],
        "updated_at": row["updated_at"],
        "provider": row["provider"],
        "model_name": row["model_name"],
    }


def save_cached_ai_analysis(question_id: int, provider: str, model_name: str, analysis: str):
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute(
        """
        INSERT INTO ai_analysis_cache_shared (question_id, provider, model_name, analysis, updated_at)
        VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(question_id) DO UPDATE SET
            provider = excluded.provider,
            model_name = excluded.model_name,
            analysis = excluded.analysis,
            updated_at = CURRENT_TIMESTAMP
        """,
        (question_id, provider, model_name, analysis),
    )
    connection.commit()
    connection.close()


def normalize_question_row(row: sqlite3.Row) -> QuestionResponse:
    return QuestionResponse(
        id=row["id"],
        question=row["question"],
        options=json.loads(row["options"]),
        images=json.loads(row["images"]) or [],
        has_answered=bool(row["selected_option"]) if "selected_option" in row.keys() else False,
        user_answer=row["selected_option"] if "selected_option" in row.keys() else None,
        correct_answer=row["answer"] if "answer" in row.keys() else None,
        is_correct=bool(row["is_correct"]) if "is_correct" in row.keys() and row["selected_option"] else None,
    )


@app.on_event("startup")
async def startup_event():
    init_database()
    reload_runtime_auth()
    ensure_runtime_directories()
    if (DATA_DIR / "questions.json").exists():
        load_questions_from_json()
    else:
        default_pdf = get_default_pdf_path(APP_CONFIG, allow_auto_scan=False)
        if default_pdf and default_pdf.exists():
            try:
                parse_pdf_to_database(default_pdf)
            except Exception as exc:
                print(f"初始化题库失败：{exc}")


@app.get("/")
async def root():
    return {
        "message": "题库 API 服务运行中",
        "endpoints": {
            "GET /questions": "获取题目列表",
            "GET /questions/{id}": "获取单题详情",
            "POST /submit": "提交答案",
            "GET /wrong": "获取错题本",
            "GET /stats": "获取学习统计",
            "GET /progress": "读取学习进度",
            "PUT /progress": "保存学习进度",
            "DELETE /progress": "清除学习进度",
            "GET /ai/configs": "读取 AI 配置",
            "PUT /ai/configs/{provider}": "保存 AI 配置",
            "POST /questions/{id}/ai-analysis": "生成 AI 解析",
            "GET /pdfs": "读取当前题库状态",
            "POST /pdfs/upload": "上传并解析 PDF",
            "POST /import": "重新导入题库",
            "DELETE /reset": "清除做题记录",
        },
    }


@app.post("/auth/login")
async def login(payload: LoginRequest):
    if payload.username != AUTH_USERNAME or payload.password != AUTH_PASSWORD:
        raise HTTPException(status_code=401, detail="账号或密码错误")

    return {
        "success": True,
        "token": build_auth_token(payload.username),
        "username": payload.username,
        "expires_in": TOKEN_TTL_SECONDS,
    }


@app.get("/pdfs")
async def list_pdfs():
    current_pdf = get_default_pdf_path(read_runtime_config(), allow_auto_scan=False)
    current_path = str(current_pdf) if current_pdf else None
    return {
        "current_pdf": current_path,
        "current_name": current_pdf.name if current_pdf else None,
        "config_path": str(CONFIG_PATH),
        "has_questions": (DATA_DIR / "questions.json").exists(),
    }


@app.post("/pdfs/upload")
async def upload_pdf_library(file: UploadFile = File(...)):
    candidate = save_uploaded_pdf(file)
    stats = parse_pdf_to_database(candidate)
    return {
        "success": True,
        "pdf_name": candidate.name,
        "pdf_path": str(candidate),
        "imported_count": stats["imported_count"],
        "total_questions": stats["total_questions"],
        "with_images": stats["with_images"],
        "with_all_options": stats["with_all_options"],
    }


@app.get("/questions", response_model=List[QuestionResponse])
async def get_questions(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=5000),
    mode: str = Query("normal"),
    seed: Optional[int] = Query(None),
):
    connection = get_db_connection()
    cursor = connection.cursor()
    offset = (page - 1) * page_size

    if mode == "wrong":
        cursor.execute(
            """
            SELECT q.id, q.question, q.options, q.images, q.answer,
                   ua.selected_option, ua.is_correct
            FROM questions q
            INNER JOIN wrong_answers w ON q.id = w.question_id
            LEFT JOIN user_answers ua ON ua.question_id = q.id
            ORDER BY w.wrong_count DESC, w.last_wrong_at DESC, q.id ASC
            LIMIT ? OFFSET ?
            """,
            (page_size, offset),
        )
        rows = cursor.fetchall()
        connection.close()
        return [normalize_question_row(row) for row in rows]

    if mode in {"random", "exam"}:
        cursor.execute(
            """
            SELECT q.id, q.question, q.options, q.images, q.answer,
                   ua.selected_option, ua.is_correct
            FROM questions q
            LEFT JOIN user_answers ua ON ua.question_id = q.id
            ORDER BY q.id
            """
        )
        rows = [dict(row) for row in cursor.fetchall()]
        connection.close()

        randomizer = random.Random(int(seed) if seed else None)
        randomizer.shuffle(rows)
        if mode == "exam":
            rows = rows[:100]
        sliced_rows = rows[offset : offset + page_size]
        return [
            QuestionResponse(
                id=row["id"],
                question=row["question"],
                options=json.loads(row["options"]),
                images=json.loads(row["images"]) or [],
                has_answered=bool(row["selected_option"]),
                user_answer=row["selected_option"],
                correct_answer=row["answer"],
                is_correct=bool(row["is_correct"]) if row["selected_option"] else None,
            )
            for row in sliced_rows
        ]

    cursor.execute(
        """
        SELECT q.id, q.question, q.options, q.images, q.answer,
               ua.selected_option, ua.is_correct
        FROM questions q
        LEFT JOIN user_answers ua ON ua.question_id = q.id
        ORDER BY q.id
        LIMIT ? OFFSET ?
        """,
        (page_size, offset),
    )
    rows = cursor.fetchall()
    connection.close()
    return [normalize_question_row(row) for row in rows]


@app.get("/questions/{question_id}")
async def get_question(question_id: int):
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute(
        """
        SELECT q.id, q.question, q.options, q.images, q.answer, q.analysis,
               ua.selected_option, ua.is_correct
        FROM questions q
        LEFT JOIN user_answers ua ON ua.question_id = q.id
        WHERE q.id = ?
        """,
        (question_id,),
    )
    row = cursor.fetchone()
    connection.close()

    if not row:
        raise HTTPException(status_code=404, detail="题目不存在")

    return {
        "id": row["id"],
        "question": row["question"],
        "options": json.loads(row["options"]),
        "images": json.loads(row["images"]) or [],
        "analysis": row["analysis"],
        "has_answered": bool(row["selected_option"]),
        "user_answer": row["selected_option"],
        "is_correct": bool(row["is_correct"]) if row["selected_option"] else None,
        "correct_answer": row["answer"],
    }


@app.post("/submit")
async def submit_answer(answer: UserAnswer):
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT answer, analysis FROM questions WHERE id = ?", (answer.question_id,))
    row = cursor.fetchone()
    if not row:
        connection.close()
        raise HTTPException(status_code=404, detail="题目不存在")

    correct_answer = row["answer"]
    selected_option = answer.selected_option.upper()
    is_correct = bool(correct_answer and correct_answer.upper() == selected_option)

    cursor.execute(
        """
        INSERT INTO user_answers (question_id, selected_option, is_correct, created_at)
        VALUES (?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(question_id) DO UPDATE SET
            selected_option = excluded.selected_option,
            is_correct = excluded.is_correct,
            created_at = CURRENT_TIMESTAMP
        """,
        (answer.question_id, selected_option, is_correct),
    )

    if is_correct:
        cursor.execute(
            "SELECT consecutive_correct FROM wrong_answers WHERE question_id = ?",
            (answer.question_id,)
        )
        wrong_row = cursor.fetchone()

        if wrong_row:
            consecutive_correct = wrong_row["consecutive_correct"] + 1
            required_correct = 1 if wrong_row["consecutive_correct"] == 0 else 2

            if consecutive_correct >= required_correct:
                cursor.execute("DELETE FROM wrong_answers WHERE question_id = ?", (answer.question_id,))
            else:
                cursor.execute(
                    "UPDATE wrong_answers SET consecutive_correct = ? WHERE question_id = ?",
                    (consecutive_correct, answer.question_id)
                )
    else:
        cursor.execute(
            """
            INSERT INTO wrong_answers (
                question_id, selected_option, correct_option, wrong_count, consecutive_correct, last_wrong_at
            )
            VALUES (?, ?, ?, 1, 0, CURRENT_TIMESTAMP)
            ON CONFLICT(question_id) DO UPDATE SET
                selected_option = excluded.selected_option,
                correct_option = excluded.correct_option,
                wrong_count = wrong_answers.wrong_count + 1,
                consecutive_correct = 0,
                last_wrong_at = CURRENT_TIMESTAMP
            """,
            (answer.question_id, selected_option, correct_answer),
        )

    connection.commit()
    connection.close()

    return {
        "success": True,
        "is_correct": is_correct,
        "correct_answer": correct_answer,
        "analysis": row["analysis"],
    }


@app.get("/wrong")
async def get_wrong_answers(limit: int = Query(50, ge=1, le=200)):
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute(
        """
        SELECT w.question_id, w.selected_option, w.correct_option, w.wrong_count, w.last_wrong_at,
               q.question, q.options, q.images, q.analysis
        FROM wrong_answers w
        JOIN questions q ON q.id = w.question_id
        ORDER BY w.wrong_count DESC, w.last_wrong_at DESC
        LIMIT ?
        """,
        (limit,),
    )
    rows = cursor.fetchall()
    connection.close()

    return [
        {
            "question_id": row["question_id"],
            "question": row["question"],
            "options": json.loads(row["options"]),
            "images": json.loads(row["images"]) or [],
            "analysis": row["analysis"],
            "user_selected": row["selected_option"],
            "correct_answer": row["correct_option"],
            "wrong_count": row["wrong_count"],
            "last_wrong_at": row["last_wrong_at"],
        }
        for row in rows
    ]


@app.get("/stats")
async def get_statistics():
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT COUNT(*) FROM questions")
    total_questions = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(DISTINCT question_id) FROM user_answers")
    answered = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM user_answers WHERE is_correct = TRUE")
    correct = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM wrong_answers")
    wrong_count = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(DISTINCT question_id) FROM wrong_answers")
    total_wrong = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM user_answers WHERE DATE(created_at) = DATE('now')")
    today_count = cursor.fetchone()[0]
    connection.close()

    accuracy = round((correct / answered * 100), 2) if answered else 0
    return {
        "total_questions": total_questions,
        "answered": answered,
        "correct": correct,
        "wrong_count": wrong_count,
        "total_wrong": total_wrong,
        "accuracy": accuracy,
        "today_count": today_count,
    }


@app.get("/answer-statuses")
async def get_answer_statuses():
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute(
        """
        SELECT q.id, ua.selected_option, ua.is_correct
        FROM questions q
        LEFT JOIN user_answers ua ON ua.question_id = q.id
        ORDER BY q.id
        """
    )
    rows = cursor.fetchall()
    connection.close()
    return {
        str(row["id"]): {
            "has_answered": bool(row["selected_option"]),
            "user_answer": row["selected_option"],
            "is_correct": bool(row["is_correct"]) if row["selected_option"] else None,
        }
        for row in rows
    }


@app.get("/progress")
async def get_progress():
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute(
        """
        SELECT question_id, practice_mode, random_seed, updated_at
        FROM learning_progress
        WHERE id = 1
        """
    )
    row = cursor.fetchone()
    connection.close()
    if not row:
        return {
            "question_id": 1,
            "practice_mode": "normal",
            "random_seed": None,
            "updated_at": None,
        }
    return dict(row)


@app.put("/progress")
async def save_progress(progress: ProgressUpdate):
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute(
        """
        INSERT INTO learning_progress (id, question_id, practice_mode, random_seed, updated_at)
        VALUES (1, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(id) DO UPDATE SET
            question_id = excluded.question_id,
            practice_mode = excluded.practice_mode,
            random_seed = excluded.random_seed,
            updated_at = CURRENT_TIMESTAMP
        """,
        (progress.question_id, progress.practice_mode, progress.random_seed),
    )
    connection.commit()
    connection.close()
    return {"success": True}


@app.delete("/progress")
async def clear_progress():
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute("DELETE FROM learning_progress")
    connection.commit()
    connection.close()
    return {"success": True, "message": "学习进度已清除"}


@app.get("/ai/configs")
async def list_ai_configs():
    return {
        provider: serialize_ai_config(get_ai_config(provider))
        for provider in ("deepseek", "minimax", "custom")
    }


@app.put("/ai/configs/{provider}")
async def save_ai_config(provider: str, payload: AIConfigUpdate):
    defaults = get_provider_defaults(provider)
    connection = get_db_connection()
    cursor = connection.cursor()

    current = get_ai_config(provider)
    api_key = current.get("api_key") if payload.api_key in (None, "") else payload.api_key
    base_url = (current.get("base_url") or defaults["base_url"]) if payload.base_url in (None, "") else payload.base_url
    model_name = (current.get("model_name") or defaults["model_name"]) if payload.model_name in (None, "") else payload.model_name

    cursor.execute(
        """
        INSERT INTO ai_settings (provider, api_key, base_url, model_name, enabled, updated_at)
        VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(provider) DO UPDATE SET
            api_key = excluded.api_key,
            base_url = excluded.base_url,
            model_name = excluded.model_name,
            enabled = excluded.enabled,
            updated_at = CURRENT_TIMESTAMP
        """,
        (defaults["provider"], api_key, base_url, model_name, payload.enabled),
    )
    connection.commit()
    connection.close()

    return serialize_ai_config(get_ai_config(provider))


@app.post("/ai/configs/{provider}/test")
async def test_ai_config(provider: str, payload: AIConfigTestRequest):
    defaults = get_provider_defaults(provider)
    current = get_ai_config(provider)
    test_config = {
        "provider": defaults["provider"],
        "api_key": current.get("api_key") if payload.api_key in (None, "") else payload.api_key,
        "base_url": (current.get("base_url") or defaults["base_url"]) if payload.base_url in (None, "") else payload.base_url,
        "model_name": (current.get("model_name") or defaults["model_name"]) if payload.model_name in (None, "") else payload.model_name,
        "enabled": payload.enabled,
    }
    result = call_ai_analysis(test_config, build_ai_test_messages())
    return {
        "success": True,
        "provider": provider,
        "model_name": test_config["model_name"],
        "message": result or "连接成功",
    }


@app.post("/questions/{question_id}/ai-analysis")
async def generate_ai_analysis(question_id: int, payload: AIAnalysisRequest):
    provider = payload.provider or "deepseek"
    config = get_ai_config(provider)

    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute(
        """
        SELECT id, question, options, answer, analysis
        FROM questions
        WHERE id = ?
        """,
        (question_id,),
    )
    row = cursor.fetchone()
    connection.close()

    if not row:
        raise HTTPException(status_code=404, detail="题目不存在")

    if not payload.force_refresh:
        cached = get_cached_ai_analysis(question_id, provider, config["model_name"])
        if cached:
            return {
                "provider": provider,
                "model_name": cached["model_name"],
                "analysis": cached["analysis"],
                "cached": True,
                "updated_at": cached["updated_at"],
                "cached_provider": cached["provider"],
            }

    analysis = call_ai_analysis(config, build_ai_messages(row))
    save_cached_ai_analysis(question_id, provider, config["model_name"], analysis)
    cached = get_cached_ai_analysis(question_id, provider, config["model_name"])
    return {
        "provider": provider,
        "model_name": config["model_name"],
        "analysis": analysis,
        "cached": False,
        "updated_at": cached["updated_at"] if cached else None,
    }


@app.post("/import")
async def import_questions():
    imported_count = load_questions_from_json()
    return {"success": True, "imported_count": imported_count}


@app.delete("/reset")
async def reset_progress():
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute("DELETE FROM user_answers")
    cursor.execute("DELETE FROM wrong_answers")
    cursor.execute("DELETE FROM learning_progress")
    cursor.execute("DELETE FROM ai_analysis_cache")
    cursor.execute("DELETE FROM ai_analysis_cache_shared")
    connection.commit()
    connection.close()
    return {"success": True, "message": "做题记录已清空"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
