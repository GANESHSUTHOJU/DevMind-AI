# DevMind AI 2.0 Quickstart Guide

## 1. Local Development Setup

### Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend
```powershell
cd frontend
npm run dev
```

Open `http://localhost:5173`.

## 2. Enabling AI Providers
Navigate to **Settings** (`/settings`) or configure `.env`:
- **Google Gemini**: Set `GEMINI_API_KEY`
- **OpenAI**: Set `OPENAI_API_KEY`
- **Anthropic Claude**: Set `ANTHROPIC_API_KEY`
- **Local Ollama**: Run Ollama on `http://localhost:11434` and select **Local Mode**.

## 3. Enabling Isolated Sandbox Execution
Start Docker Desktop and run the execution worker:
```powershell
python workers\execution_worker\server.py
```
