# TalentScout Hiring Assistant 🤖 (AI/ML Intern Assignment)

An intelligent Hiring Assistant chatbot for **TalentScout** (fictional recruitment agency) that performs **initial candidate screening** through a clean Streamlit chat UI. It collects candidate details, normalizes the declared tech stack, generates **stack-specific technical screening questions** using an LLM (Groq), captures candidate responses, and produces an **anonymized screening report** for recruiter review.

This project is designed to demonstrate:
- Prompt engineering for **purpose-locked** conversations
- Context-aware screening flow with a **state machine**
- Safe handling of candidate PII (privacy-first)
- Robustness via validation + fallbacks (works even with unexpected input)

---

## ✨ Key Capabilities

### 1) Candidate Intake (Structured)
Collects:
- Full Name  
- Email Address (validated)
- Phone Number (validated)
- Years of Experience (validated numeric)
- Desired Position(s)
- Current Location
- Tech Stack (raw + normalized)

### 2) Tech Stack Normalization (Better Questions)
Tech stacks are normalized to improve question relevance:
- Expands common abbreviations like **MERN → MongoDB, Express, React, Node.js**
- Canonicalizes aliases (e.g., Postgres → PostgreSQL, Node → Node.js)

### 3) Technical Question Generation (LLM + Guardrails)
- Generates **exactly 5** screening questions total (not per tech) to keep the interview concise
- Tailors questions based on:
  - Declared tech stack
  - Desired role
  - Years of experience
- Uses **JSON-only output contract** to reduce hallucinations and parsing issues

### 4) Context & Conversation Flow (State Machine)
The bot maintains context across turns and follows a strict, recruiter-friendly flow:
**Greeting → Info Gathering → Confirm/Edit → Technical Q&A → Wrap-up**

### 5) Fallback + Reliability (Demo Never Dies)
If the LLM returns invalid JSON or fails:
- The app automatically switches to a curated **fallback question bank**
- Conversation continues smoothly with no crash

### 6) Privacy-First Reporting (Anonymized)
At the end, the app generates an anonymized JSON report that:
- Masks email & phone
- Hashes identifiers (SHA-256) for uniqueness without exposing PII
- Supports **download report.json**
- Optionally saves reports locally (disabled by default)

---

## 🧱 Tech Stack

- **Python 3.9+**
- **Streamlit** — chat UI + session state
- **Groq LLM API** — question generation (`llama-3.1-8b-instant` by default)
- **python-dotenv** — environment variable loading via `.env`
- **pytest (optional)** — unit tests for core utilities (validators + normalization)

---

## 📦 Project Structure

```txt
talentscout-chatbot/
├─ app.py                 # Streamlit UI + conversation state machine
├─ utils.py               # validation, stack normalization, anonymization, report builder
├─ requirements.txt
├─ .env.example
├─ .gitignore
├─ README.md
└─ tests/
   └─ test_utils.py       # optional unit tests
