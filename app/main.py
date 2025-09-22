from fastapi import FastAPI, UploadFile, File, Form, Request
from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import pandas as pd
import shutil, zipfile, sqlite3
from pathlib import Path
from datetime import datetime
import json, os

# --- Paths ---
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
RECEIPT_DIR = DATA_DIR / "receipts"
BACKUP_DIR = DATA_DIR / "backups"
CATEGORY_FILE = DATA_DIR / "categories.json"
DB_PATH = DATA_DIR / "finance.db"

for d in [DATA_DIR, RECEIPT_DIR, BACKUP_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# --- App ---
app = FastAPI(title="Finance Tracker")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


# --- Category Manager ---
class FinanceManager:
    def __init__(self, category_file=CATEGORY_FILE):
        self.category_file = category_file
        self.categories = {"Uncategorized": []}
        self.load_categories()

    def load_categories(self):
        if self.category_file.exists():
            with open(self.category_file, "r") as f:
                self.categories = json.load(f)

    def save_categories(self):
        with open(self.category_file, "w") as f:
            json.dump(self.categories, f)

    def add_category(self, name: str):
        if name not in self.categories:
            self.categories[name] = []
            self.save_categories()

    def add_keyword(self, category: str, keyword: str):
        keyword = keyword.strip()
        if keyword and keyword not in self.categories.get(category, []):
            self.categories.setdefault(category, []).append(keyword)
            self.save_categories()

    def categorize_transactions(self, df: pd.DataFrame):
        df["Category"] = "Uncategorized"
        for category, keywords in self.categories.items():
            if not keywords:
                continue
            for keyword in keywords:
                mask = df["Details"].str.lower().str.contains(keyword.lower(), na=False)
                df.loc[mask, "Category"] = category
        return df


fm = FinanceManager()


# --- DB Init ---
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            details TEXT,
            amount REAL,
            debit_credit TEXT,
            project_id TEXT,
            category TEXT,
            created_at TEXT
        )
    """)
    conn.commit()
    conn.close()

init_db()


# ----------------------------
# ROUTES
# ----------------------------

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


# --- Upload CSV Transactions ---
@app.post("/upload_file")
async def upload_file(file: UploadFile = File(...)):
    ext = Path(file.filename).suffix.lower()
    
    if ext == ".csv":
        # process as CSV
        df = pd.read_csv(file.file)
        df.columns = [col.strip() for col in df.columns]
        df["Amount"] = (
            df["Amount"].astype(str).str.replace(",", "", regex=False).astype(float)
        )
        df["Date"] = pd.to_datetime(df["Date"], format="%d %b %Y", errors="coerce")
        df = fm.categorize_transactions(df)

        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        for _, row in df.iterrows():
            cur.execute(
                "INSERT INTO transactions (details, amount, debit_credit, category, created_at) VALUES (?, ?, ?, ?, ?)",
                (
                    row["Details"],
                    row["Amount"],
                    row.get("Debit/Credit", ""),
                    row["Category"],
                    row["Date"].isoformat(),
                ),
            )
        conn.commit()
        conn.close()

    elif ext in [".jpg", ".jpeg", ".png"]:
        # save image receipt
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_path = RECEIPT_DIR / f"{timestamp}_{file.filename}"
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

    elif ext == ".pdf":
        # save pdf receipt
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_path = RECEIPT_DIR / f"{timestamp}_{file.filename}"
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

    else:
        return {"error": "Unsupported file type"}

    return RedirectResponse("/", status_code=303)



# --- Add single expense (project mode) ---
@app.post("/add_expense")
async def add_expense(
    details: str = Form(...),
    amount: float = Form(...),
    debit_credit: str = Form("Debit"),
    project_id: str = Form(None),
    category: str = Form("Uncategorized"),
):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO transactions
           (details, amount, debit_credit, project_id, category, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (details, amount, debit_credit, project_id, category, datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()
    return RedirectResponse("/", status_code=303)


# --- Receipt capture ---

@app.post("/upload_receipt")
async def upload_receipt(file: UploadFile = File(...)):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_path = RECEIPT_DIR / f"{timestamp}_{file.filename}"
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    return RedirectResponse("/", status_code=303)


# --- Backup (DB + receipts) ---
@app.get("/backup")
async def backup_records():
    zip_name = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    zip_path = BACKUP_DIR / zip_name

    with zipfile.ZipFile(zip_path, "w") as zipf:
        if DB_PATH.exists():
            zipf.write(DB_PATH, arcname="finance.db")
        for receipt in RECEIPT_DIR.glob("*"):
            zipf.write(receipt, arcname=f"receipts/{receipt.name}")

    return FileResponse(zip_path, filename=zip_name, media_type="application/zip")


# --- API: Transactions ---
@app.get("/api/transactions")
async def get_transactions(limit: int = 10):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        SELECT id, details, amount, debit_credit, project_id, category, created_at
        FROM transactions
        ORDER BY created_at DESC
        LIMIT ?
    """, (limit,))
    rows = cur.fetchall()
    conn.close()
    return [
        {
            "id": r[0],
            "details": r[1],
            "amount": r[2],
            "debit_credit": r[3],
            "project_id": r[4],
            "category": r[5],
            "created_at": r[6]
        }
        for r in rows
    ]


# --- API: Categories ---
@app.get("/api/categories")
async def get_categories():
    return {"categories": list(fm.categories.keys())}


# --- API: Update Category ---
@app.post("/api/update_category")
async def update_category(id: int = Form(...), category: str = Form(...)):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("UPDATE transactions SET category = ? WHERE id = ?", (category, id))
    conn.commit()
    conn.close()

    fm.add_category(category)  # learn new category if user typed it manually

    return {"status": "ok", "id": id, "category": category}

@app.post("/api/add_category")
async def add_category(name: str = Form(...)):
    fm.add_category(name)
    return {"status": "ok", "category": name}
