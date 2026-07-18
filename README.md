# Android Backend — Interview AI

A **completely separate** FastAPI server that only the Android app uses.
The web app (`Backend/`) is **NOT touched or used** by the Android app.

---

## 📁 Folder Structure

```
Project Interview Ai/
├── Backend/              ← Web App backend (DO NOT MODIFY)
│   └── main.py
├── AndroidBackend/       ← Android App backend (THIS FOLDER)
│   ├── .env              ← 🔑 Your API key goes here (PRIVATE)
│   ├── .env.example      ← Template (safe to share)
│   ├── .gitignore        ← Hides .env from git
│   ├── main.py           ← FastAPI server for Android
│   └── requirements.txt
└── AndroidApp/           ← Android Kotlin app
```

---

## Step 1 — Add Your API Key

Open the file `AndroidBackend/.env` and paste your key:

```env
OPENROUTER_API_KEY=sk-or-v1-xxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

> Get a **free** key at 👉 https://openrouter.ai/keys
> The `.env` file is listed in `.gitignore` — it will **never be committed to git**.

---

## Step 2 — Install Dependencies

Open a PowerShell terminal in the `AndroidBackend/` folder:

```powershell
cd "Project Interview Ai\AndroidBackend"

# Create a virtual environment (recommended)
python -m venv venv
.\venv\Scripts\activate

# Install all packages
pip install -r requirements.txt
```

---

## Step 3 — Start the Android Backend

```powershell
uvicorn main:app --reload --host 0.0.0.0 --port 8001
```

> ⚠️ Uses **port 8001** (not 8000) so it doesn't conflict with the web app backend.

You will see:
```
✅  Android backend started — AI model: deepseek/deepseek-chat
INFO:     Uvicorn running on http://0.0.0.0:8001
```

---

## Step 4 — Configure the Android App

Go to the Android app → **Profile → Settings → Backend URL** and set:

| Device | URL to enter |
|---|---|
| Emulator | `http://10.0.2.2:8001` |
| Physical device | `http://YOUR_PC_IP:8001` |

Find your PC IP: open PowerShell → run `ipconfig` → look for **IPv4 Address**.

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/auth/register` | Create a new account |
| `POST` | `/auth/login` | Login, get token |
| `GET`  | `/history` | Get all interview history |
| `POST` | `/generate-question` | AI-generated questions |
| `POST` | `/evaluate-answer` | Evaluate single answer |
| `POST` | `/evaluate-answers` | Evaluate all answers at once |
| `POST` | `/upload-document` | Upload PDF for RAG |
| `POST` | `/ask-pdf` | Ask question from your document |
| `POST` | `/generate-question-from-doc` | Questions derived from document |
| `GET`  | `/` | Health check |

You can test all endpoints at: **http://localhost:8001/docs**

---

## Security — How the API Key is Hidden

```
AndroidBackend/
   .env           ← YOUR KEY IS HERE (hidden from git by .gitignore)
   .gitignore     ← lists ".env" so git never sees it
   .env.example   ← safe template without the real key
```

The key **never leaves your PC** — the Android app only calls your local server,
and the server uses the key internally to talk to OpenRouter's AI API.
