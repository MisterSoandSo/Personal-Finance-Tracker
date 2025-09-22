# Personal Finance Tracker

### Backend: FastAPI

> Transactions endpoints

> Categories endpoints 

> Receipts endpoint (upload + link to transaction)

> Backup endpoint (zip + download)

### Frontend:

> Simple HTML + JS.

> Plotly.js for charts (embed JSON from backend).

> Side panel (HTMX modal or Bootstrap offcanvas) for Project mode.

### Storage:

> SQLite

> `receipts/` folder for images/pdf.

> `backups/` folder for zips.

### Deployment:

> Dockerize with FastAPI + Uvicorn.

> Mount `/data` volume to persist DB + files.