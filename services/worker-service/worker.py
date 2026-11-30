from datetime import datetime, timezone
import json
import os
import time
from dotenv import load_dotenv
import pika
from pymongo import MongoClient
import requests

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "cloud_ticket_db")
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
RABBITMQ_EXCHANGE = os.getenv("RABBITMQ_EXCHANGE", "ticket_events")
TICKET_SERVICE_URL = os.getenv("TICKET_SERVICE_URL", "http://localhost:8001")

mongo_client = MongoClient(MONGO_URI)
db = mongo_client[MONGO_DB_NAME]
notifications_col = db["notifications"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def generate_suggestion(payload: dict) -> dict:
    """基于工单内容生成智能分类、优先级与处理建议（规则引擎兜底）"""
    text = f"{payload.get('title', '')} {payload.get('description', '')}".lower()
    current_category = payload.get("category", "general")
    current_priority = payload.get("priority", "medium")

    if any(k in text for k in ["网", "内网", "局域网", "wifi", "电脑", "主机", "打印机", "投影", "教室", "实验室"]):
        suggested_category = "facility"
        note = "检测到网络/硬件/实验环境相关描述：建议先排查网线/交换机端口状态、IP 分配及终端驱动，必要时派发运维现场处理。"
    elif any(k in text for k in ["账号", "密码", "权限", "登录", "认证", "邮箱", "vpn"]):
        suggested_category = "account"
        note = "检测到账号/权限/认证相关描述：建议核对用户身份状态、角色权限策略及会话过期配置。"
    else:
        suggested_category = current_category or "general"
        note = "通用事务工单：建议核对事务归属部门、办理时限与补充材料要求后推进处理。"

    if any(k in text for k in ["瘫痪", "无法连接", "紧急", "宕机", "全部", "报错500", "无法访问"]):
        suggested_priority = "urgent" if current_priority != "urgent" else "urgent"
    else:
        suggested_priority = current_priority

    return {
        "suggested_category": suggested_category,
        "suggested_priority": suggested_priority,
        "suggestion_note": note,
        "source": "rule_assistant_v1",
    }


def record_notification(ticket_no: str, recipient: str, event_type: str, message: str) -> None:
    notifications_col.insert_one(
        {
            "ticket_no": ticket_no,
            "recipient": recipient,
            "event_type": event_type,
            "message": message,
            "created_at": now_iso(),
        }
    )


def handle_message(ch, method, properties, body: bytes) -> None:
    try:
        data = json.loads(body.decode("utf-8"))
        event_type = data.get("event") or method.routing_key
        ticket_no = data.get("ticket_no", "")
        print(f"[INFO] Received event '{event_type}' for ticket {ticket_no}")

        if event_type == "ticket.created":
            suggestion = generate_suggestion(data)
            resp = requests.patch(
                f"{TICKET_SERVICE_URL}/api/tickets/{ticket_no}/ai-result",
                json=suggestion,
                timeout=10,
            )
            resp.raise_for_status()

            record_notification(
                ticket_no=ticket_no,
                recipient=data.get("requester", "system"),
                event_type="ticket.created",
                message=f"工单 {ticket_no} 已受理并生成初步处理建议：{suggestion['suggestion_note']}",
            )
            print(f"[OK] Updated AI suggestion & notification for {ticket_no}")

        elif event_type == "ticket.status_changed":
            new_status = data.get("new_status", "")
            operator = data.get("operator", "system")
            remark = data.get("remark", "")
            record_notification(
                ticket_no=ticket_no,
                recipient=data.get("requester", "system"),
                event_type="ticket.status_changed",
                message=f"工单 {ticket_no} 状态变更为 {new_status}（操作人：{operator}，备注：{remark}）",
            )
            print(f"[OK] Recorded status change notification for {ticket_no}")

        ch.basic_ack(delivery_tag=method.delivery_tag)

    except Exception as exc:
        print(f"[ERROR] Failed to handle message: {exc}")
        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)


def run_worker() -> None:
    while True:
        try:
            params = pika.URLParameters(RABBITMQ_URL)
            connection = pika.BlockingConnection(params)
            channel = connection.channel()

            channel.exchange_declare(
                exchange=RABBITMQ_EXCHANGE,
                exchange_type="topic",
                durable=True,
            )
            queue_name = "ticket_worker_queue"
            channel.queue_declare(queue=queue_name, durable=True)
            channel.queue_bind(exchange=RABBITMQ_EXCHANGE, queue=queue_name, routing_key="ticket.*")
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue=queue_name, on_message_callback=handle_message)

            print("[INFO] Worker service started, waiting for RabbitMQ events...")
            channel.start_consuming()
        except Exception as exc:
            print(f"[WARN] RabbitMQ connection lost or retrying in 3s: {exc}")
            time.sleep(3)


if __name__ == "__main__":
    run_worker()