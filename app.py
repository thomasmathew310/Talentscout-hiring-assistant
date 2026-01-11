import os
import json
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st
from dotenv import load_dotenv
from groq import Groq

from utils import (
    valid_email,
    valid_phone,
    parse_experience,
    contains_exit_keyword,
    normalize_tech_stack,
    coerce_json,
    build_submission,
    anonymize_submission,
)

# ---------------- Load env ----------------
load_dotenv()

# ---------------- Streamlit Config ----------------
st.set_page_config(page_title="TalentScout Hiring Assistant", page_icon="🤖", layout="centered")
st.title("🤖 TalentScout Hiring Assistant")
st.caption("Initial screening bot — collects candidate info + asks tech questions (Groq).")

# ---------------- Groq Config ----------------
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")

SAVE_REPORTS = os.getenv("SAVE_REPORTS", "false").lower() == "true"
REPORTS_DIR = Path(os.getenv("REPORTS_DIR", "reports"))

if not GROQ_API_KEY:
    st.error("Missing GROQ_API_KEY. Add it to your .env file and restart Streamlit.")
    st.stop()

client = Groq(api_key=GROQ_API_KEY)

# ---------------- Conversation Constants ----------------
FIELDS = [
    ("full_name", "What’s your **full name**?"),
    ("email", "What’s your **email address**?"),
    ("phone", "What’s your **phone number**?"),
    ("experience_years", "How many **years of experience** do you have? (e.g., 0, 1.5, 3)"),
    ("desired_positions", "What **position(s)** are you applying for? (e.g., Data Engineer, ML Intern)"),
    ("location", "What’s your **current location** (city/country)?"),
    ("tech_stack", "List your **tech stack** (languages, frameworks, DBs, tools). Example: MERN, AWS, Docker, Java"),
]

SYSTEM_QUESTIONS = (
    "You are TalentScout’s Hiring Assistant.\n"
    "Purpose: initial candidate screening ONLY.\n"
    "You must not deviate from hiring screening.\n\n"
    "TASK: Generate EXACTLY 5 technical screening questions TOTAL (not per technology).\n"
    "Prioritize the most important 3–4 technologies mentioned.\n"
    "Match difficulty to experience:\n"
    "- 0–1 years: easy/medium\n"
    "- 2–4 years: medium\n"
    "- 5+ years: medium/hard\n"
    "Keep questions practical and interview-appropriate.\n\n"
    "Return ONLY valid JSON matching this schema:\n"
    "{\n"
    '  "questions": [\n'
    '    {"tech": "string", "difficulty": "easy|medium|hard", "question": "string"}\n'
    "  ]\n"
    "}\n"
    "No extra text. JSON only."
)

# ---------------- Session State Init ----------------
def ss_init():
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "phase" not in st.session_state:
        st.session_state.phase = "GREETING"
    if "ended" not in st.session_state:
        st.session_state.ended = False
    if "candidate" not in st.session_state:
        st.session_state.candidate = {
            "full_name": None,
            "email": None,
            "phone": None,
            "experience_years": None,
            "desired_positions": None,
            "location": None,
            "tech_stack": None,           # raw
            "tech_stack_normalized": None # normalized display string
        }
    if "field_index" not in st.session_state:
        st.session_state.field_index = 0
    if "questions" not in st.session_state:
        st.session_state.questions = []
    if "q_index" not in st.session_state:
        st.session_state.q_index = 0
    if "answers" not in st.session_state:
        st.session_state.answers = []
    if "submission" not in st.session_state:
        st.session_state.submission = None


ss_init()

# ---------------- Sidebar ----------------
with st.sidebar:
    st.header("Controls")

    if st.button("🧹 Clear chat"):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()

    st.divider()
    st.subheader("Captured Profile")
    for k, v in st.session_state.candidate.items():
        st.write(f"**{k}**: {v if v else '—'}")

    st.divider()
    st.subheader("Interview Progress")
    if st.session_state.questions:
        done = min(st.session_state.q_index, len(st.session_state.questions))
        st.write(f"**{done}/{len(st.session_state.questions)}** questions")
    else:
        st.write("—")

# ---------------- Helpers ----------------
def add_message(role: str, content: str):
    st.session_state.messages.append({"role": role, "content": content})

def ask_current_field():
    _, question = FIELDS[st.session_state.field_index]
    add_message("assistant", question)

def fallback_questions(candidate: Dict[str, Any]) -> List[Dict[str, str]]:
    # Very safe fallback (always 5)
    stack = (candidate.get("tech_stack_normalized") or candidate.get("tech_stack") or "").lower()
    role = candidate.get("desired_positions") or "the role"

    qs: List[Dict[str, str]] = []
    if "java" in stack:
        qs.append({"tech": "Java", "difficulty": "medium", "question": "Explain HashMap vs ConcurrentHashMap. When would you use each?"})
    if "spring" in stack:
        qs.append({"tech": "Spring Boot", "difficulty": "medium", "question": "What is Dependency Injection and how does Spring Boot use it?"})
    if "sql" in stack or "mysql" in stack or "postgres" in stack:
        qs.append({"tech": "SQL", "difficulty": "medium", "question": "INNER JOIN vs LEFT JOIN — what’s the difference and a real use case for each?"})
    if "python" in stack:
        qs.append({"tech": "Python", "difficulty": "medium", "question": "What are generators and why would you use them?"})

    general = [
        {"tech": "APIs", "difficulty": "easy", "question": f"For {role}, describe a REST endpoint design (request, response, status codes)."},
        {"tech": "Debugging", "difficulty": "easy", "question": "Tell me about a bug you fixed. How did you find the root cause?"},
        {"tech": "Performance", "difficulty": "medium", "question": "An API is slow — what steps do you take to diagnose and improve it?"},
        {"tech": "Testing", "difficulty": "easy", "question": "What kinds of tests do you write for services and why?"},
        {"tech": "Systems", "difficulty": "medium", "question": "Explain caching and one situation where caching can cause problems."},
    ]
    for q in general:
        if len(qs) >= 5:
            break
        qs.append(q)

    return qs[:5]

def generate_questions_with_groq(candidate: Dict[str, Any]) -> List[Dict[str, str]]:
    desired_positions = candidate.get("desired_positions") or ""
    exp_years = candidate.get("experience_years") or 0
    tech_stack = candidate.get("tech_stack_normalized") or candidate.get("tech_stack") or ""

    if not tech_stack.strip():
        return fallback_questions(candidate)

    user_prompt = (
        "Candidate info:\n"
        f"- Desired position(s): {desired_positions}\n"
        f"- Years of experience: {exp_years}\n"
        f"- Tech stack: {tech_stack}\n\n"
        "Return ONLY JSON."
    )

    try:
        resp = client.chat.completions.create(
            model=GROQ_MODEL,
            temperature=0.2,
            messages=[
                {"role": "system", "content": SYSTEM_QUESTIONS},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
        )

        raw = resp.choices[0].message.content or ""
        data = coerce_json(raw)
        questions = data.get("questions", [])

        if not isinstance(questions, list) or len(questions) < 3:
            return fallback_questions(candidate)

        cleaned: List[Dict[str, str]] = []
        for q in questions:
            if not isinstance(q, dict):
                continue
            tech = str(q.get("tech", "")).strip() or "General"
            diff = str(q.get("difficulty", "medium")).strip().lower()
            if diff not in {"easy", "medium", "hard"}:
                diff = "medium"
            question_text = str(q.get("question", "")).strip()
            if not question_text:
                continue
            cleaned.append({"tech": tech, "difficulty": diff, "question": question_text})

        if len(cleaned) < 3:
            return fallback_questions(candidate)

        return cleaned[:5]

    except Exception:
        return fallback_questions(candidate)

def ask_current_question():
    q = st.session_state.questions[st.session_state.q_index]
    add_message(
        "assistant",
        f"**Question {st.session_state.q_index + 1}/{len(st.session_state.questions)}** "
        f"(**{q['tech']}** — *{q['difficulty']}*)\n\n{q['question']}"
    )

def finalize_and_offer_report():
    submission = build_submission(
        candidate=st.session_state.candidate,
        questions=st.session_state.questions,
        answers=st.session_state.answers,
    )
    st.session_state.submission = submission

    anon = anonymize_submission(submission)
    report_json = json.dumps(anon, indent=2)

    add_message(
        "assistant",
        "✅ Done! Thanks — I’ve recorded your responses.\n\n"
        "Next steps: our recruiter will review your details + answers and reach out if you’re shortlisted.\n"
        "Type **exit** anytime to end the chat."
    )

    # Save anonymized report to disk (optional)
    if SAVE_REPORTS:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        file_path = REPORTS_DIR / f"{anon['report_id']}.json"
        file_path.write_text(report_json, encoding="utf-8")

# ---------------- Greeting ----------------
if st.session_state.phase == "GREETING" and len(st.session_state.messages) == 0:
    add_message(
        "assistant",
        "Hey! I’m TalentScout’s Hiring Assistant 🤝\n\n"
        "I’ll collect a few details and then ask technical questions based on your tech stack.\n"
        "You can type **exit/quit/bye/stop/end** anytime to end."
    )
    st.session_state.phase = "INFO_GATHERING"
    ask_current_field()

# ---------------- Render Chat ----------------
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# ---------------- Input ----------------
user_text = st.chat_input("Type your message...")

if user_text and not st.session_state.ended:
    add_message("user", user_text)
    txt = user_text.strip()

    # Global exit keyword (works even inside sentence)
    if contains_exit_keyword(txt):
        st.session_state.ended = True
        add_message(
            "assistant",
            "Got it — ending the conversation ✅\n\n"
            "Thanks for your time! Our team will review your details and follow up with next steps."
        )
        st.rerun()

    # -------- INFO GATHERING --------
    if st.session_state.phase == "INFO_GATHERING":
        field_key, _ = FIELDS[st.session_state.field_index]

        # Validation
        if field_key == "email" and not valid_email(txt):
            add_message("assistant", "That email looks invalid 😅 Please re-enter it (example: name@gmail.com).")
            st.rerun()

        if field_key == "phone" and not valid_phone(txt):
            add_message("assistant", "That phone number looks invalid. Please enter at least **10 digits**.")
            st.rerun()

        if field_key == "experience_years":
            val = parse_experience(txt)
            if val is None:
                add_message("assistant", "Experience should be a number like **0**, **1.5**, **3** 🙂")
                st.rerun()
            st.session_state.candidate[field_key] = val
        else:
            st.session_state.candidate[field_key] = txt

        # If tech_stack, normalize right away
        if field_key == "tech_stack":
            norm = normalize_tech_stack(txt)
            st.session_state.candidate["tech_stack_normalized"] = norm["display"]

        st.session_state.field_index += 1

        if st.session_state.field_index < len(FIELDS):
            ask_current_field()
        else:
            st.session_state.phase = "CONFIRM"
            c = st.session_state.candidate
            add_message(
                "assistant",
                "✅ Cool — here’s what I captured:\n\n"
                f"- **Full Name:** {c['full_name']}\n"
                f"- **Email:** {c['email']}\n"
                f"- **Phone:** {c['phone']}\n"
                f"- **Experience (years):** {c['experience_years']}\n"
                f"- **Desired Position(s):** {c['desired_positions']}\n"
                f"- **Location:** {c['location']}\n"
                f"- **Tech Stack (raw):** {c['tech_stack']}\n"
                f"- **Tech Stack (normalized):** {c['tech_stack_normalized']}\n\n"
                "If anything is wrong, edit like: `email: newmail@gmail.com`\n"
                "Otherwise type **confirm**."
            )

    # -------- CONFIRM / EDIT --------
    elif st.session_state.phase == "CONFIRM":
        if txt.lower() == "confirm":
            # Require tech stack non-empty (optional but sensible)
            if not (st.session_state.candidate.get("tech_stack") or "").strip():
                add_message("assistant", "Please provide your **tech stack** first (example: Python, Django, PostgreSQL).")
                st.session_state.phase = "INFO_GATHERING"
                st.session_state.field_index = [k for k, _ in FIELDS].index("tech_stack")
                ask_current_field()
                st.rerun()

            st.session_state.phase = "TECH_QUESTIONS"
            with st.spinner("Generating technical questions from your tech stack..."):
                st.session_state.questions = generate_questions_with_groq(st.session_state.candidate)

            st.session_state.q_index = 0
            st.session_state.answers = []

            add_message("assistant", "Alright — quick technical screening time ✅ Answer briefly but clearly.")
            ask_current_question()
        else:
            # Edit format: key: value
            if ":" not in txt:
                add_message("assistant", "Type **confirm** or edit like `phone: 9876543210`")
                st.rerun()

            key, val = [x.strip() for x in txt.split(":", 1)]
            if key not in st.session_state.candidate:
                add_message(
                    "assistant",
                    "I don’t recognize that field. Try one of:\n"
                    + ", ".join(st.session_state.candidate.keys())
                )
                st.rerun()

            # Apply validations on edits too
            if key == "email" and not valid_email(val):
                add_message("assistant", "That email still looks invalid — try again 🙂")
                st.rerun()

            if key == "phone" and not valid_phone(val):
                add_message("assistant", "That phone number still looks invalid — try again 🙂")
                st.rerun()

            if key == "experience_years":
                v = parse_experience(val)
                if v is None:
                    add_message("assistant", "Experience must be a number like 2 or 1.5")
                    st.rerun()
                st.session_state.candidate[key] = v
            else:
                st.session_state.candidate[key] = val

            # If tech stack edited, renormalize
            if key == "tech_stack":
                norm = normalize_tech_stack(val)
                st.session_state.candidate["tech_stack_normalized"] = norm["display"]

            add_message("assistant", f"Updated **{key}** ✅ Now type **confirm** to continue.")

    # -------- TECH QUESTIONS LOOP --------
    elif st.session_state.phase == "TECH_QUESTIONS":
        # Store answer
        if st.session_state.q_index < len(st.session_state.questions):
            current_q = st.session_state.questions[st.session_state.q_index]
            st.session_state.answers.append({"question": current_q, "answer": txt})

        st.session_state.q_index += 1

        if st.session_state.q_index < len(st.session_state.questions):
            ask_current_question()
        else:
            st.session_state.phase = "WRAP_UP"
            finalize_and_offer_report()

    # -------- WRAP UP --------
    elif st.session_state.phase == "WRAP_UP":
        add_message("assistant", "We’re all set ✅ Type **exit** to close the chat.")

    st.rerun()

elif st.session_state.ended:
    st.info("Conversation ended. Use **Clear chat** in the sidebar to restart.")

# ---------------- Download report UI (only after wrap-up) ----------------
if st.session_state.phase == "WRAP_UP" and st.session_state.submission:
    st.divider()
    st.subheader("📄 Download Screening Report (Anonymized)")

    anon = anonymize_submission(st.session_state.submission)
    report_json = json.dumps(anon, indent=2)

    st.download_button(
        label="⬇️ Download report.json",
        data=report_json,
        file_name=f"talentscout_report_{anon['report_id']}.json",
        mime="application/json",
    )

    if SAVE_REPORTS:
        st.success(f"Report also saved locally in: {REPORTS_DIR.resolve()}")
