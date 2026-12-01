import random
from locust import HttpUser, task, between


class TicketSystemUser(HttpUser):
    wait_time = between(0.5, 1.5)
    host = "http://localhost:8001"

    @task(5)
    def list_tickets(self):
        with self.client.get("/api/tickets", name="GET /api/tickets (工单列表)", catch_response=True) as resp:
            if resp.status_code != 200:
                resp.failure(f"HTTP {resp.status_code}")

    @task(3)
    def get_analytics_overview(self):
        with self.client.get(
            "http://localhost:8002/api/analytics/overview",
            name="GET /api/analytics/overview (统计概览)",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"HTTP {resp.status_code}")

    @task(2)
    def create_ticket(self):
        idx = random.randint(1000, 9999)
        categories = ["it", "facility", "academic", "general"]
        priorities = ["low", "medium", "high", "urgent"]
        payload = {
            "title": f"压测事务工单-{idx}",
            "category": random.choice(categories),
            "priority": random.choice(priorities),
            "description": f"性能压力测试自动生成的事务工单编号 {idx}，用于验证高并发写入与 RabbitMQ 异步解耦吞吐量。",
            "requester": f"压测用户{idx % 20}",
        }
        with self.client.post(
            "/api/tickets",
            json=payload,
            name="POST /api/tickets (创建工单+MQ投递)",
            catch_response=True,
        ) as resp:
            if resp.status_code not in (200, 201):
                resp.failure(f"HTTP {resp.status_code}")