import json
import os
import hashlib
import secrets
import shutil
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

from langchain_openai import ChatOpenAI
from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

# =================================================================
# ANDROID BACKEND — Completely separate from the Web App backend
# All API calls from the Android app go HERE, not to Backend/main.py
# =================================================================

# ── Load API Key from .env ────────────────────────────────────────
load_dotenv()  # reads AndroidBackend/.env
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()

if not OPENROUTER_API_KEY:
    raise ValueError(
        "\n\n❌  OPENROUTER_API_KEY is missing!\n"
        "  Create a file called .env inside AndroidBackend/ and add:\n"
        "  OPENROUTER_API_KEY=your_key_here\n"
        "  Get a free key at https://openrouter.ai/keys\n"
    )

print(f"✅  Android backend started — AI model: deepseek/deepseek-chat")

# ── FastAPI App ───────────────────────────────────────────────────
app = FastAPI(
    title="Interview AI — Android Backend",
    description="Separate API server exclusively for the Android app.",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── LLM (DeepSeek via OpenRouter) ────────────────────────────────
llm = ChatOpenAI(
    model="deepseek/deepseek-chat",
    openai_api_key=OPENROUTER_API_KEY,
    openai_api_base="https://openrouter.ai/api/v1",
    temperature=0.7,
    max_tokens=1024,
)

# ── Embeddings (local, no API key needed) ────────────────────────
embeddings = HuggingFaceEmbeddings(
    model_name="sentence-transformers/all-MiniLM-L6-v2"
)

FAISS_INDEX_PATH = "faiss_index"
USERS_FILE       = Path("users.json")
HISTORY_FILE     = Path("history.json")
DATA_DIR         = Path("data")
DATA_DIR.mkdir(exist_ok=True)

def get_faiss_db():
    if not os.path.exists(FAISS_INDEX_PATH):
        return None
    return FAISS.load_local(
        FAISS_INDEX_PATH, embeddings,
        allow_dangerous_deserialization=True
    )

# =================================================================
# ── AUTH ──────────────────────────────────────────────────────────
# =================================================================

class RegisterRequest(BaseModel):
    email:    str
    password: str
    name:     str = "User"

class LoginRequest(BaseModel):
    email:    str
    password: str

def load_users() -> dict:
    if USERS_FILE.exists():
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_users(users: dict):
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=4)


@app.post("/auth/register", tags=["Auth"])
def register(req: RegisterRequest):
    """Register a new user. Stores credentials securely in users.json."""
    users = load_users()
    if req.email in users:
        return {"error": "Email already registered"}
    salt   = secrets.token_hex(16)
    hashed = hashlib.sha256((req.password + salt).encode()).hexdigest()
    users[req.email] = {
        "email":         req.email,
        "name":          req.name,
        "password_hash": hashed,
        "salt":          salt,
        "created_at":    str(datetime.now())
    }
    save_users(users)
    token = secrets.token_hex(32)
    return {"token": token, "email": req.email, "name": req.name}


@app.post("/auth/login", tags=["Auth"])
def login(req: LoginRequest):
    """Login with email + password. Returns an auth token."""
    users = load_users()
    if req.email not in users:
        return {"error": "Invalid email or password"}
    user   = users[req.email]
    hashed = hashlib.sha256((req.password + user["salt"]).encode()).hexdigest()
    if hashed != user["password_hash"]:
        return {"error": "Invalid email or password"}
    token = secrets.token_hex(32)
    return {"token": token, "email": req.email, "name": user["name"]}


# =================================================================
# ── HISTORY ───────────────────────────────────────────────────────
# =================================================================

@app.get("/history", tags=["History"])
def get_history():
    """Return all past interview Q&A records."""
    if HISTORY_FILE.exists():
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def save_to_history(question: str, answer: str, feedback: str, domain: str = ""):
    data = {
        "question":  question,
        "answer":    answer,
        "feedback":  feedback,
        "domain":    domain,
        "timestamp": str(datetime.now())
    }
    history = json.load(open(HISTORY_FILE)) if HISTORY_FILE.exists() else []
    history.insert(0, data)  # newest first
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=4)


# =================================================================
# ── QUESTION GENERATION ───────────────────────────────────────────
# =================================================================

class QuestionRequest(BaseModel):
    domain: str


@app.post("/generate-question", tags=["Interview"])
def generate_question(req: QuestionRequest):
    """Generate 5 AI interview questions for the selected domain."""
    prompt = f"""
You are a professional interview coach.

Generate exactly 5 interview questions for a {req.domain} job interview.
Make the questions realistic, specific, and thought-provoking.

Return ONLY the 5 questions — one per line. No numbering, no preamble.
"""
    try:
        response = llm.invoke(prompt)
        questions = [q.strip() for q in response.content.strip().split("\n") if q.strip()]
        return {"questions": questions}
    except Exception as e:
        return {"error": str(e)}


# =================================================================
# ── ANSWER EVALUATION ─────────────────────────────────────────────
# =================================================================

class EvaluationRequest(BaseModel):
    question: str
    answer:   str
    domain:   str = ""

class MultiEvaluationRequest(BaseModel):
    qa_list: list   # [{"question": ..., "answer": ...}]
    domain:  str = ""


@app.post("/evaluate-answer", tags=["Interview"])
def evaluate_answer(req: EvaluationRequest):
    """Evaluate a single interview answer with AI feedback."""
    prompt = f"""
You are a strict but fair interview evaluator.

Interview Question:
{req.question}

Candidate Answer:
{req.answer}

Provide a concise professional evaluation including:
- Score: X/10
- Strengths: (2-3 bullet points)
- Areas for Improvement: (2-3 bullet points)
- Suggested Answer Improvement: (1-2 sentences)
"""
    try:
        response = llm.invoke(prompt)
        feedback = response.content if hasattr(response, "content") else str(response)
        save_to_history(req.question, req.answer, feedback, req.domain)
        return {"feedback": feedback}
    except Exception as e:
        return {"error": str(e)}


@app.post("/evaluate-answers", tags=["Interview"])
def evaluate_answers(req: MultiEvaluationRequest):
    """Evaluate multiple interview answers in one call."""
    feedbacks = []
    try:
        for item in req.qa_list:
            q = item.get("question", "")
            a = item.get("answer", "")
            prompt = f"""
You are a strict but fair interview evaluator.

Interview Question:
{q}

Candidate Answer:
{a}

Provide a concise evaluation including:
- Score: X/10
- Strengths: (2-3 bullets)
- Areas for Improvement: (2-3 bullets)
"""
            response = llm.invoke(prompt)
            feedback = response.content if hasattr(response, "content") else str(response)
            feedbacks.append(feedback)
            save_to_history(q, a, feedback, req.domain)
        return {"feedbacks": feedbacks}
    except Exception as e:
        return {"error": str(e)}


# =================================================================
# ── RAG — DOCUMENT UPLOAD & Q&A ──────────────────────────────────
# =================================================================

@app.post("/upload-document", tags=["RAG"])
async def upload_document(file: UploadFile = File(...)):
    """Upload a PDF and index it into FAISS for Q&A."""
    file_path = DATA_DIR / file.filename
    try:
        with open(file_path, "wb") as buf:
            shutil.copyfileobj(file.file, buf)
        loader   = PyPDFLoader(str(file_path))
        docs_raw = loader.load()
        splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
        chunks   = splitter.split_documents(docs_raw)
        db = get_faiss_db()
        if db is None:
            new_db = FAISS.from_documents(chunks, embeddings)
            new_db.save_local(FAISS_INDEX_PATH)
        else:
            db.add_documents(chunks)
            db.save_local(FAISS_INDEX_PATH)
        return {"message": f"✅ '{file.filename}' uploaded and indexed successfully ({len(chunks)} chunks)"}
    except Exception as e:
        return {"error": str(e)}


class ChatRequest(BaseModel):
    question: str


@app.post("/ask-pdf", tags=["RAG"])
def ask_pdf(req: ChatRequest):
    """Ask a question answered from the uploaded document."""
    db = get_faiss_db()
    if db is None:
        return {"answer": "No document indexed yet. Please upload a PDF first.", "sources": []}
    try:
        docs    = db.similarity_search(req.question, k=3)
        context = "\n".join(d.page_content for d in docs)
        sources = list({f"Page {d.metadata.get('page', '?')}" for d in docs})
        prompt  = f"""
You are a knowledgeable assistant.
Answer ONLY from the provided document context.

Context:
{context}

Question:
{req.question}
"""
        response = llm.invoke(prompt)
        answer   = response.content if hasattr(response, "content") else str(response)
        return {"answer": answer, "sources": sources}
    except Exception as e:
        return {"error": str(e)}


@app.post("/generate-question-from-doc", tags=["RAG"])
def generate_question_from_doc(req: QuestionRequest):
    """Generate interview questions derived from the uploaded document."""
    db = get_faiss_db()
    if db is None:
        return {"questions": [], "error": "No document indexed. Upload a PDF first."}
    try:
        docs    = db.similarity_search(f"interview questions about {req.domain}", k=5)
        context = "\n".join(d.page_content for d in docs)
        prompt  = f"""
Based on the document content below, create 5 professional interview questions for a {req.domain} role.

Document Content:
{context}

Return ONLY the 5 questions, one per line. No numbering.
"""
        response  = llm.invoke(prompt)
        questions = [q.strip() for q in response.content.strip().split("\n") if q.strip()]
        return {"questions": questions}
    except Exception as e:
        return {"error": str(e)}


# =================================================================
# ── HEALTH CHECK ─────────────────────────────────────────────────
# =================================================================

@app.get("/", tags=["Health"])
def root():
    return {
        "service": "Interview AI — Android Backend",
        "status":  "running",
        "ai_model": "deepseek/deepseek-chat via OpenRouter",
        "endpoints": [
            "POST /auth/register",
            "POST /auth/login",
            "GET  /history",
            "POST /generate-question",
            "POST /evaluate-answer",
            "POST /evaluate-answers",
            "POST /upload-document",
            "POST /ask-pdf",
            "POST /generate-question-from-doc",
        ]
    }
