# 云原生通用事务工单系统

云计算技术课程期末大作业项目，采用 Web 前端与云原生后端架构，实现事务工单的提交、状态流转、异步事件处理与可视化统计分析。

## 项目结构

- `frontend/`：Web 前端（Vue 3 + Vite + Element Plus + ECharts）
- `services/ticket-service/`：工单核心服务（Python FastAPI）
- `services/worker-service/`：异步任务与智能体/规则处理服务（Python）
- `services/analytics-service/`：统计分析与可视化数据服务（Python FastAPI）
- `deploy/`：容器化与云原生部署配置（Docker / Kubernetes）
- `loadtest/`：性能测试脚本与测试数据（Locust / JMeter）
- `docs/`：设计文档、性能测试报告与演示素材

## 核心技术栈

- **前端**：Vue 3、Vite、Element Plus、ECharts
- **后端**：Python、FastAPI
- **数据库与消息队列**：MongoDB、RabbitMQ
- **云原生与测试**：Docker / Kubernetes、Locust / JMeter

## 开发进度

- [x] 初始化本地目录结构与 `.gitignore`[cite: 2, 3]
- [ ] 完成 Git 仓库初始化与首次推送
- [ ] 设计 MongoDB 数据模型与服务接口契约
- [ ] 开发各微服务与 Web 前端
- [ ] 完成容器化/云端部署、性能测试、设计文档与演示视频