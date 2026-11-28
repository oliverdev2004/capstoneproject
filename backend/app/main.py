from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, auth, donors, hospitals, matching, patients, requests
from app.config import get_settings

app = FastAPI(title="Blood Donor Management & Matching System")

# Allow the frontend to call the API from another origin (Docker, Render).
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    max_age=600,  # browsers may reuse a preflight answer for 10 minutes
)

app.include_router(admin.router)
app.include_router(auth.router)
app.include_router(donors.router)
app.include_router(hospitals.router)
app.include_router(patients.router)
app.include_router(requests.router)
app.include_router(matching.router)


@app.get("/health")
def health():
    return {"status": "ok"}