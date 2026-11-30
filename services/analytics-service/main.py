from datetime import datetime, timezone
import os
from typing import Optional
from dotenv import load_dotenv
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pymongo import MongoClient

load_dotenv()

APP_PORT = int(os.getenv("APP_PORT", "8002"))
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "cloud_ticket_db")

app = FastAPI(title="Analytics Service", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

mongo_client = MongoClient(MONGO_URI)
db = mongo_client[MONGO_DB_NAME]
tickets_col = db["tickets"]
notifications_col = db["notifications"]


def count_by_field(field_name: str) -> dict:
    pipeline = [
        {"$group": {"_id": f"${field_name}", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    result = {}
    for row in tickets_col.aggregate(pipeline):
        key = row["_id"] if row["_id"] is not None else "unknown"
        result[str(key)] = row["count"]
    return result


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "analytics-service"}


@app.get("/api/analytics/overview")
def get_overview():
    total_tickets = tickets_col.count_documents({})
    status_counts = count_by_field("status")
    ai_analyzed_count = tickets_col.count_documents({"ai_suggestion": {"$ne": None}})
    total_notifications = notifications_col.count_documents({})

    return {
        "total_tickets": total_tickets,
        "status_breakdown": {
            "PENDING": status_counts.get("PENDING", 0),
            "IN_PROGRESS": status_counts.get("IN_PROGRESS", 0),
            "RESOLVED": status_counts.get("RESOLVED", 0),
            "REJECTED": status_counts.get("REJECTED", 0),
        },
        "ai_analyzed_tickets": ai_analyzed_count,
        "total_notifications": total_notifications,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/analytics/breakdown")
def get_breakdown():
    return {
        "by_category": count_by_field("category"),
        "by_priority": count_by_field("priority"),
        "by_status": count_by_field("status"),
    }


@app.get("/api/analytics/recent-notifications")
def get_recent_notifications(limit: int = Query(default=10, ge=1, le=50)):
    docs = list(notifications_col.find().sort("created_at", -1).limit(limit))
    items = []
    for d in docs:
        d = dict(d)
        d["id"] = str(d.pop("_id"))
        items.append(d)
    return {"total": len(items), "items": items}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=APP_PORT, reload=True)