from datetime import datetime, timezone
import os
import json
from typing import Optional, Literal
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pymongo import MongoClient, ReturnDocument
import pika

load_dotenv()

APP_PORT = int(os.getenv("APP_PORT", "8001"))
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "cloud_ticket_db")
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
RABBITMQ_EXCHANGE = os.getenv("RABBITMQ_EXCHANGE", "ticket_events")

app = FastAPI(title="Ticket Service", version="0.1.0")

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
counters_col = db["counters"]

TicketStatus = Literal["PENDING", "IN_PROGRESS", "RESOLVED", "REJECTED"]
TicketPriority = Literal["low", "medium", "high", "urgent"]


class TicketCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    category: str = Field(default="general", max_length=40)
    priority: TicketPriority = Field(default="medium")
    description: str = Field(..., min_length=1, max_length=2000)
    requester: str = Field(..., min_length=1, max_length=60)


class StatusUpdate(BaseModel):
    status: TicketStatus
    operator: str = Field(..., min_length=1, max_length=60)
    assignee: Optional[str] = Field(default=None, max_length=60)
    remark: str = Field(default="", max_length=500)


class AiResultUpdate(BaseModel):
    suggested_category: Optional[str] = None
    suggested_priority: Optional[str] = None
    suggestion_note: str = Field(..., min_length=1, max_length=1000)
    source: str = Field(default="rule_fallback", max_length=50)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def generate_ticket_no() -> str:
    date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
    counter_id = f"ticket_{date_str}"
    doc = counters_col.find_one_and_update(
        {"_id": counter_id},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    seq = doc["seq"]
    return f"TK{date_str}{seq:04d}"


def publish_event(routing_key: str, payload: dict) -> None:
    """发布事件到 RabbitMQ；若消息队列暂不可用则记录提示但不阻断主流程"""
    try:
        params = pika.URLParameters(RABBITMQ_URL)
        connection = pika.BlockingConnection(params)
        channel = connection.channel()
        channel.exchange_declare(
            exchange=RABBITMQ_EXCHANGE,
            exchange_type="topic",
            durable=True,
        )
        channel.basic_publish(
            exchange=RABBITMQ_EXCHANGE,
            routing_key=routing_key,
            body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            properties=pika.BasicProperties(delivery_mode=2),
        )
        connection.close()
    except Exception as exc:
        print(f"[WARN] Failed to publish event '{routing_key}': {exc}")


def serialize_ticket(doc: dict) -> dict:
    doc = dict(doc)
    doc["id"] = str(doc.pop("_id"))
    return doc


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "ticket-service"}


@app.post("/api/tickets", status_code=201)
def create_ticket(item: TicketCreate):
    created_at = now_iso()
    ticket_no = generate_ticket_no()
    doc = {
        "ticket_no": ticket_no,
        "title": item.title.strip(),
        "category": item.category.strip(),
        "priority": item.priority,
        "description": item.description.strip(),
        "status": "PENDING",
        "requester": item.requester.strip(),
        "assignee": None,
        "ai_suggestion": None,
        "timeline": [
            {
                "action": "CREATED",
                "operator": item.requester.strip(),
                "remark": "提交事务工单",
                "created_at": created_at,
            }
        ],
        "created_at": created_at,
        "updated_at": created_at,
    }
    inserted = tickets_col.insert_one(doc)
    doc["_id"] = inserted.inserted_id

    publish_event(
        "ticket.created",
        {
            "event": "ticket.created",
            "ticket_no": ticket_no,
            "title": doc["title"],
            "category": doc["category"],
            "priority": doc["priority"],
            "description": doc["description"],
            "requester": doc["requester"],
            "created_at": created_at,
        },
    )
    return serialize_ticket(doc)


@app.get("/api/tickets")
def list_tickets(
    status: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    requester: Optional[str] = Query(default=None),
):
    query = {}
    if status:
        query["status"] = status
    if category:
        query["category"] = category
    if requester:
        query["requester"] = requester

    docs = list(tickets_col.find(query).sort("created_at", -1))
    return {"total": len(docs), "items": [serialize_ticket(d) for d in docs]}


@app.get("/api/tickets/{ticket_no}")
def get_ticket(ticket_no: str):
    doc = tickets_col.find_one({"ticket_no": ticket_no})
    if not doc:
        raise HTTPException(status_code=404, detail="工单不存在")
    return serialize_ticket(doc)


@app.patch("/api/tickets/{ticket_no}/status")
def update_ticket_status(ticket_no: str, body: StatusUpdate):
    doc = tickets_col.find_one({"ticket_no": ticket_no})
    if not doc:
        raise HTTPException(status_code=404, detail="工单不存在")

    updated_at = now_iso()
    new_assignee = body.assignee if body.assignee is not None else doc.get("assignee")
    remark_text = body.remark.strip() or f"状态变更为 {body.status}"

    event_entry = {
        "action": f"STATUS_{body.status}",
        "operator": body.operator.strip(),
        "remark": remark_text,
        "created_at": updated_at,
    }

    updated_doc = tickets_col.find_one_and_update(
        {"ticket_no": ticket_no},
        {
            "$set": {
                "status": body.status,
                "assignee": new_assignee,
                "updated_at": updated_at,
            },
            "$push": {"timeline": event_entry},
        },
        return_document=ReturnDocument.AFTER,
    )

    publish_event(
        "ticket.status_changed",
        {
            "event": "ticket.status_changed",
            "ticket_no": ticket_no,
            "title": updated_doc["title"],
            "old_status": doc["status"],
            "new_status": body.status,
            "operator": body.operator.strip(),
            "requester": updated_doc["requester"],
            "assignee": new_assignee,
            "remark": remark_text,
            "updated_at": updated_at,
        },
    )
    return serialize_ticket(updated_doc)


@app.patch("/api/tickets/{ticket_no}/ai-result")
def update_ai_result(ticket_no: str, body: AiResultUpdate):
    doc = tickets_col.find_one({"ticket_no": ticket_no})
    if not doc:
        raise HTTPException(status_code=404, detail="工单不存在")

    updated_at = now_iso()
    ai_payload = {
        "suggested_category": body.suggested_category,
        "suggested_priority": body.suggested_priority,
        "suggestion_note": body.suggestion_note,
        "source": body.source,
        "updated_at": updated_at,
    }
    timeline_entry = {
        "action": "AI_ANALYZED",
        "operator": "worker-service",
        "remark": f"智能处理建议已生成（来源：{body.source}）",
        "created_at": updated_at,
    }

    updated_doc = tickets_col.find_one_and_update(
        {"ticket_no": ticket_no},
        {
            "$set": {
                "ai_suggestion": ai_payload,
                "updated_at": updated_at,
            },
            "$push": {"timeline": timeline_entry},
        },
        return_document=ReturnDocument.AFTER,
    )
    return serialize_ticket(updated_doc)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=APP_PORT, reload=True)