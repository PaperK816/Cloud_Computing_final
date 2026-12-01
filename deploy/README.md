# Kubernetes 云原生部署指南

本目录提供通用事务工单系统的 Kubernetes（K8s）编排清单，将本地 `docker-compose.yml` 架构平滑映射至 K8s 集群环境中运行。

## 1. 资源清单说明 (`k8s-all-in-one.yaml`)

- **Namespace (`cloud-ticket`)**：隔离本系统的所有工作负载与配置资源。
- **ConfigMap (`ticket-config`)**：统一管理数据库连接串（`MONGO_URI`）、消息队列地址（`RABBITMQ_URL`）与内部服务发现地址。
- **有状态中间件**：
  - `mongo`：配置 `PersistentVolumeClaim (mongo-pvc)` 实现工单与通知数据持久化。
  - `rabbitmq`：提供 AMQP 内部通信端口 `5672`，并通过 `NodePort 31672` 暴露管理控制台。
- **无状态微服务与前端**：
  - `ticket-service`（`replicas: 2`，`NodePort 30801`）：核心工单 CRUD 与状态流转接口，支持多副本水平扩展。
  - `worker-service`（`replicas: 2`）：并发消费 RabbitMQ 事件，异步生成规则/智能处理建议并回写。
  - `analytics-service`（`replicas: 1`，`NodePort 30802`）：工单聚合统计与通知查询服务。
  - `frontend`（`replicas: 1`，`NodePort 30080`）：Nginx 托管的 Vue 3 静态前端。

## 2. 部署步骤（基于 Docker Desktop K8s / Minikube / 云集群）

1. **确保业务镜像已构建或推送至镜像仓库**（本地 Docker Compose 构建后已生成 `final-ticket-service:latest`、`final-worker-service:latest`、`final-analytics-service:latest`、`final-frontend:latest`）。
2. **执行部署**：
   ```bash
   kubectl apply -f deploy/k8s-all-in-one.yaml
   ```
3. **检查 Pod 与 Service 状态**：
   ```bash
   kubectl get pods -n cloud-ticket
   kubectl get svc -n cloud-ticket
   ```
4. **访问地址（NodePort 方式）**：
   - 前端界面：`http://localhost:30080`
   - 工单接口文档：`http://localhost:30801/docs`
   - 统计接口文档：`http://localhost:30802/docs`
   - RabbitMQ 管理后台：`http://localhost:31672`

## 3. 清理资源

```bash
kubectl delete -f deploy/k8s-all-in-one.yaml
```