from pydantic import BaseModel
import requests
from fastapi.middleware.cors import CORSMiddleware 
from fastapi import UploadFile, File
import PyPDF2
import io
import sqlite3
from fastapi import FastAPI, UploadFile, File, Form
from fastapi import Body
from PyPDF2 import PdfReader
import fitz  

def extract_text_from_pdf(file):
    text = ""

    pdf = fitz.open(stream=file.read(), filetype="pdf")

    for page in pdf:
        text += page.get_text()

    return text

conn = sqlite3.connect("dersler.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS dersler (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ad TEXT,
    icerik TEXT
)
""")
conn.commit()
cursor.execute("""
CREATE TABLE IF NOT EXISTS pdfler (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ders_id INTEGER,
    dosya_adi TEXT,
    icerik TEXT
)
""")

conn.commit()
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE,
    password TEXT
)
""")
conn.commit()
cursor.execute("""
CREATE TABLE IF NOT EXISTS dersler (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ad TEXT,
    user TEXT
)
""")
cursor.execute("""
CREATE TABLE IF NOT EXISTS flashcards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pdf_id INTEGER,
    soru TEXT,
    cevap TEXT
)
""")
conn.commit()
cursor.execute("""
CREATE TABLE IF NOT EXISTS summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pdf_id INTEGER,
    summary TEXT
)
""")
conn.commit()
cursor.execute("""
CREATE TABLE IF NOT EXISTS quizler (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pdf_id INTEGER,
    questions TEXT
)
""")
conn.commit()
cursor.execute("""
CREATE TABLE IF NOT EXISTS scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pdf_id INTEGER,
    user TEXT,
    score INTEGER
)
""")
conn.commit()

app = FastAPI() # pymupdf

def extract_text_from_pdf(file):
    text = ""

    pdf = fitz.open(stream=file.read(), filetype="pdf")

    for page in pdf:
        text += page.get_text()

    return text
# ✅ CORS'u BURAYA koy
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # geliştirme için
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

OLLAMA_URL = "http://localhost:11434/api/generate"

class TextRequest(BaseModel):
    text: str


def ask_llama(prompt: str):
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": "llama3",
            "prompt": prompt,
            "stream": False
        }
    )
    return response.json()["response"]


# 🔹 Özet endpoint
@app.post("/summarize")
def summarize(req: TextRequest):
    prompt = f"""
Aşağıdaki metni Türkçe olarak özetle.

- Maddeler halinde yaz
- Kısa ve net olsun
- Gereksiz detay ekleme

⚠️ Sadece sonuç ver.
⚠️ "Kurallar", "Özet" gibi başlıklar yazma.

Metin:
{req.text}
"""
    return {"result": ask_llama(prompt)}


# 🔹 Flashcard endpoint
@app.post("/flashcards")
def flashcards(req: TextRequest):
    prompt = f"""
Convert this text into flashcards.
Format:
Q: ...
A: ...

Text:
{req.text}
"""
    return {"result": ask_llama(prompt)}


# 🔹 Soru üretme endpoint
@app.post("/questions")
def questions(req: TextRequest):
    prompt = f"""
Create 5 exam questions from this text.
Make them clear and useful.

Text:
{req.text}
"""
    return {"result": ask_llama(prompt)}
@app.post("/exam")
def exam(req: TextRequest):
    prompt = f"""
Aşağıdaki metne göre vize / sınav soruları oluştur.

- Türkçe olsun
- Açık ve anlaşılır olsun
- 5 soru üret

Metin:
{req.text}
"""
    return {"result": ask_llama(prompt)}
@app.post("/upload-pdf")
async def upload_pdf(
    file: UploadFile = File(...),
    ders_id: int = Form(...)
    
):
    contents = await file.read()

    pdf = fitz.open(stream=contents, filetype="pdf")

    text = ""
    for page in pdf:
        text += page.get_text()

    print("PDF TEXT LENGTH:", len(text))

    cursor.execute(
        "INSERT INTO pdfler (ders_id, dosya_adi, icerik) VALUES (?, ?, ?)",
        (ders_id, file.filename, text)
    )
    conn.commit()

    return {"message": "PDF eklendi"}
@app.get("/dersler")
def get_dersler():
    cursor.execute("SELECT id, ad FROM dersler")
    dersler = cursor.fetchall()

    return [{"id": d[0], "ad": d[1]} for d in dersler]
@app.post("/generate-from-lesson")
def generate_from_lesson(ders_id: int, tip: str):
    cursor.execute("SELECT icerik FROM dersler WHERE id=?", (ders_id,))
    text = cursor.fetchone()[0]

    if tip == "questions":
        prompt = f"Sınav soruları üret:\n{text}"
    elif tip == "flashcards":
        prompt = f"Flashcard üret:\n{text}"

    return {"result": ask_llama(prompt)}
@app.post("/add-lesson")
def add_lesson(data: dict):
    ad = data["ad"]
    user = data["user"]

    cursor.execute(
        "INSERT INTO dersler (ad, user) VALUES (?, ?)",
        (ad, user)
    )
    conn.commit()

    return {"message": "ok"}
@app.get("/dersler/{username}")
def get_lessons(username: str):
    cur = conn.cursor()

    rows = cur.execute(
        "SELECT * FROM dersler WHERE user=?",
        (username,)
    ).fetchall()

    return [
        {"id": r[0], "ad": r[1]}
        for r in rows
    ]
@app.get("/pdfler/{ders_id}")
def get_pdfs(ders_id: int):
    rows = cursor.execute(
        "SELECT id, dosya_adi, icerik FROM pdfler WHERE ders_id = ?",
        (ders_id,)
    ).fetchall()

    return [
        {"id": r[0], "ad": r[1], "icerik": r[2]}  # 🔥 EKLENDİ
        for r in rows
    ]
def register(data: dict):
    username = data["username"]
    password = data["password"]

    try:
        cursor.execute(
            "INSERT INTO users (username, password) VALUES (?, ?)",
            (username, password)
        )
        conn.commit()
        return {"message": "Kayıt başarılı"}
    except:
        return {"message": "Kullanıcı zaten var"}
    
@app.post("/login")
def login(data: dict):
    username = data["username"]
    password = data["password"]

    user = cursor.execute(
        "SELECT * FROM users WHERE username=? AND password=?",
        (username, password)
    ).fetchone()

    if user:
        return {"message": "Giriş başarılı"}
    else:
        return {"message": "Hatalı giriş"}
from fastapi import Body

@app.post("/generate-cards")
def generate_cards(data: dict = Body(...)):
    text = data.get("text")
    pdf_id = data.get("pdf_id")

    if not text:
        return {"error": "text boş"}

    # 🔥 kısa kes (LLM için)
    text = text[:2000]

    prompt = f"""
Metne göre 5 flashcard oluştur:Pdfe göre konuyla ilgili soru oluştur.

Q: ...
A: ...

{text}
"""

    result = ask_llama(prompt)

    import re
    pattern = r"Q:\s*(.*?)\s*A:\s*(.*?)(?=Q:|$)"
    matches = re.findall(pattern, result, re.DOTALL)

    cards = []

    for q, a in matches:
        cursor.execute(
            "INSERT INTO flashcards (pdf_id, soru, cevap) VALUES (?, ?, ?)",
            (pdf_id, q.strip(), a.strip())
        )
        cards.append({
            "soru": q.strip(),
            "cevap": a.strip()
        })

    conn.commit()

    return {"cards": cards}
@app.get("/flashcards/{pdf_id}")
def get_flashcards(pdf_id: int):
    rows = cursor.execute(
        "SELECT soru, cevap FROM flashcards WHERE pdf_id=?",
        (pdf_id,)
    ).fetchall()

    return [
        {"soru": r[0], "cevap": r[1]}
        for r in rows
    ]
@app.get("/delete-pdfs")
def delete_pdfs():
    cursor.execute("DELETE FROM pdfler")
    conn.commit()
    return {"message": "silindi"}
@app.get("/fix-users")
def fix_users():
    cursor.execute("UPDATE dersler SET user = 'selenzaif'")
    conn.commit()
    return {"message": "düzeltildi"}
@app.post("/generate-summary")
def generate_summary(data: dict = Body(...)):
    text = data.get("text")
    pdf_id = data.get("pdf_id")

    if not text:
        return {"error": "text boş"}

    text = text[:2000]

    prompt = f"""
Metni analiz et ve en önemli noktaları madde madde yaz:

{text}
"""

    result = ask_llama(prompt)

    if not result:
        return {"error": "özet üretilemedi"}

    # 🔥 DB’ye kaydet
    cursor.execute(
        "INSERT INTO summaries (pdf_id, summary) VALUES (?, ?)",
        (pdf_id, result)
    )
    conn.commit()

    return {"summary": result}
@app.get("/summary/{pdf_id}")
def get_summary(pdf_id: int):
    row = cursor.execute(
        "SELECT summary FROM summaries WHERE pdf_id=?",
        (pdf_id,)
    ).fetchone()

    if row:
        return {"summary": row[0]}
    
    return {"summary": None}
@app.delete("/pdfler/{pdf_id}")
def delete_pdf(pdf_id: int):
    cursor.execute("DELETE FROM pdfler WHERE id=?", (pdf_id,))
    cursor.execute("DELETE FROM flashcards WHERE pdf_id=?", (pdf_id,))
    cursor.execute("DELETE FROM summaries WHERE pdf_id=?", (pdf_id,))
    conn.commit()

    return {"message": "silindi"}

@app.post("/generate-quiz")
async def generate_quiz(data: dict):
    import json
    import re
    import random

    pdf_id = data.get("pdf_id")
    text = data.get("text")

    if not text:
        return {"error": "Metin yok"}

    # 🔥 DB kontrol
    cursor.execute("SELECT questions FROM quizler WHERE pdf_id=?", (pdf_id,))
    row = cursor.fetchone()

    if row:
        return {"questions": json.loads(row[0])}

    prompt = f"""
ONLY RETURN JSON.
-Sen bir Öğretmensin.
-Gönderilen pdf içeriğine göre 10 soru oluştur.
-Cevap şıkları dengeli olsun sadece A şıkkı doğru cevap olmasın.

[
  {{
    "soru": "...",
    "A": "...",
    "B": "...",
    "C": "...",
    "D": "...",
    "dogru": "A"
  }}
]

{text[:1500]}
"""

    try:
        response = requests.post(
            "http://localhost:11434/api/generate",
            json={
                "model": "llama3",
                "prompt": prompt,
                "stream": False
            },
           
        )

        result = response.json()["response"]
        print("OLLAMA OUTPUT:\n", result)

        # ✅ TEK PARSE SİSTEMİ (DOĞRU YERDE)
        questions = []

        match = re.search(r"\[.*\]", result, re.DOTALL)

        if match:
            json_text = match.group(0)

            try:
                questions = json.loads(json_text)
            except Exception as e:
                print("⚠️ JSON bozuk:", e)

        # 🔥 fallback (HER ZAMAN ÇALIŞIR)
        if len(questions) == 0:
            print("⚠️ fallback çalıştı")

            lines = result.split("\n")
            current = None

            for line in lines:
                line = line.strip()

                if "?" in line and len(line) > 10:
                    if current:
                        questions.append(current)

                    current = {
                        "soru": line,
                        "A": "",
                        "B": "",
                        "C": "",
                        "D": "",
                        "dogru": "A"
                    }

                elif current:
                    if line.startswith("A"):
                        current["A"] = line
                    elif line.startswith("B"):
                        current["B"] = line
                    elif line.startswith("C"):
                        current["C"] = line
                    elif line.startswith("D"):
                        current["D"] = line

            if current:
                questions.append(current)

        print("✅ TOPLAM SORU:", len(questions))

        if len(questions) == 0:
            return {"error": "Soru üretilemedi"}

        # 🔀 şıkları karıştır
        for q in questions:
            dogru = q["dogru"]

            options = ["A", "B", "C", "D"]
            texts = [q[o] for o in options]

            combined = list(zip(options, texts))
            random.shuffle(combined)

            new_options = {}
            for i, (old_key, text) in enumerate(combined):
                new_key = options[i]
                new_options[new_key] = text

                if old_key == dogru:
                    q["dogru"] = new_key

            q["A"] = new_options["A"]
            q["B"] = new_options["B"]
            q["C"] = new_options["C"]
            q["D"] = new_options["D"]

        cursor.execute(
            "INSERT INTO quizler (pdf_id, questions) VALUES (?, ?)",
            (pdf_id, json.dumps(questions))
        )
        conn.commit()

        return {"questions": questions}

    except Exception as e:
        print("GENEL HATA:", e)
        return {"error": "Soru üretilemedi"}