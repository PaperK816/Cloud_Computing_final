<script setup>
import { ref, computed, onMounted } from 'vue'
import axios from 'axios'

const TICKET_BASE = 'http://localhost:8001'
const ANALYTICS_BASE = 'http://localhost:8002'

const ticketApiOk = ref(false)
const analyticsApiOk = ref(false)
const statusMessage = ref('')
const isError = ref(false)

const tickets = ref([])
const overview = ref({
  total_tickets: 0,
  status_breakdown: {
    PENDING: 0,
    IN_PROGRESS: 0,
    RESOLVED: 0,
    REJECTED: 0
  },
  ai_analyzed_tickets: 0,
  total_notifications: 0
})
const breakdown = ref({
  by_category: {},
  by_priority: {}
})
const notifications = ref([])
const loading = ref(false)

const statusFilter = ref('')
const requesterFilter = ref('')

const form = ref({
  title: '',
  category: 'general',
  priority: 'medium',
  description: '',
  requester: '学生用户'
})

const categoryBars = computed(() => {
  const entries = Object.entries(breakdown.value?.by_category || {})
  const max = Math.max(1, ...entries.map(([, v]) => Number(v) || 0))
  return entries.map(([label, count]) => ({
    label,
    count: Number(count) || 0,
    percent: Math.round(((Number(count) || 0) / max) * 100)
  }))
})

const priorityBars = computed(() => {
  const order = ['urgent', 'high', 'medium', 'low']
  const raw = breakdown.value?.by_priority || {}
  const keys = Array.from(new Set([...order.filter((k) => k in raw), ...Object.keys(raw)]))
  const max = Math.max(1, ...keys.map((k) => Number(raw[k]) || 0))
  return keys.map((label) => ({
    label,
    count: Number(raw[label]) || 0,
    percent: Math.round(((Number(raw[label]) || 0) / max) * 100)
  }))
})

function notify(msg, error = false) {
  statusMessage.value = msg
  isError.value = error
}

async function fetchTickets() {
  try {
    const params = {}
    if (statusFilter.value) params.status = statusFilter.value
    if (requesterFilter.value.trim()) params.requester = requesterFilter.value.trim()

    const res = await axios.get(`${TICKET_BASE}/api/tickets`, { params })
    tickets.value = res.data?.items || []
    ticketApiOk.value = true
  } catch (err) {
    ticketApiOk.value = false
    notify(`拉取工单失败：${err.response?.data?.detail || err.message}`, true)
  }
}

async function fetchAnalytics() {
  try {
    const [ovRes, brRes, notifRes] = await Promise.all([
      axios.get(`${ANALYTICS_BASE}/api/analytics/overview`),
      axios.get(`${ANALYTICS_BASE}/api/analytics/breakdown`),
      axios.get(`${ANALYTICS_BASE}/api/analytics/recent-notifications`, { params: { limit: 10 } })
    ])

    overview.value = {
      ...overview.value,
      ...(ovRes.data || {}),
      status_breakdown: {
        ...overview.value.status_breakdown,
        ...(ovRes.data?.status_breakdown || {})
      }
    }
    breakdown.value = brRes.data || { by_category: {}, by_priority: {} }
    notifications.value = notifRes.data?.items || []
    analyticsApiOk.value = true
  } catch (err) {
    analyticsApiOk.value = false
    notify(`拉取统计数据失败：${err.response?.data?.detail || err.message}`, true)
  }
}

async function refreshAll() {
  loading.value = true
  await Promise.all([fetchTickets(), fetchAnalytics()])
  loading.value = false
}

async function createTicket() {
  if (!form.value.title.trim() || !form.value.description.trim() || !form.value.requester.trim()) {
    notify('请填写工单标题、提交人和详细描述', true)
    return
  }
  try {
    const res = await axios.post(`${TICKET_BASE}/api/tickets`, {
      title: form.value.title.trim(),
      category: form.value.category.trim() || 'general',
      priority: form.value.priority,
      description: form.value.description.trim(),
      requester: form.value.requester.trim()
    })
    form.value.title = ''
    form.value.description = ''
    notify(`工单 ${res.data?.ticket_no || ''} 创建成功，等待后台异步处理建议与统计更新`)
    await refreshAll()
    setTimeout(() => {
      refreshAll()
    }, 1500)
  } catch (err) {
    notify(`创建工单失败：${err.response?.data?.detail || err.message}`, true)
  }
}

async function changeStatus(ticket, nextStatus) {
  let remarkText = `状态变更为 ${nextStatus}`
  if (nextStatus === 'REJECTED') {
    const input = window.prompt(`请输入驳回工单 ${ticket.ticket_no} 的原因（可留空使用默认说明）：`, '信息不完整或不符合受理条件')
    if (input === null) return
    if (input.trim()) remarkText = input.trim()
  }

  try {
    await axios.patch(`${TICKET_BASE}/api/tickets/${ticket.ticket_no}/status`, {
      status: nextStatus,
      operator: '前端控制台',
      remark: remarkText
    })
    notify(`工单 ${ticket.ticket_no} 状态已更新为 ${nextStatus}`)
    await refreshAll()
  } catch (err) {
    notify(`更新状态失败：${err.response?.data?.detail || err.message}`, true)
  }
}

function statusTagClass(status) {
  if (status === 'RESOLVED') return 'tag-resolved'
  if (status === 'IN_PROGRESS') return 'tag-progress'
  if (status === 'REJECTED') return 'tag-rejected'
  return 'tag-pending'
}

onMounted(() => {
  refreshAll()
})
</script>

<template>
  <div class="page">
    <header class="topbar card">
      <div>
        <h1>通用事务工单与智能统计台</h1>
        <p class="subtitle">对接 /api/tickets (8001) 与 /api/analytics/* (8002)</p>
      </div>
      <div class="status-group">
        <span class="status-pill">
          <span class="dot" :class="{ online: ticketApiOk }"></span>
          工单服务 8001：{{ ticketApiOk ? '已连接' : '未连接' }}
        </span>
        <span class="status-pill">
          <span class="dot" :class="{ online: analyticsApiOk }"></span>
          统计服务 8002：{{ analyticsApiOk ? '已连接' : '未连接' }}
        </span>
        <button class="btn btn-primary" :disabled="loading" @click="refreshAll">
          {{ loading ? '刷新中...' : '刷新数据' }}
        </button>
      </div>
    </header>

    <div v-if="statusMessage" class="banner" :class="{ 'banner-error': isError }">
      {{ statusMessage }}
    </div>

    <section class="stats-grid">
      <div class="card stat-card">
        <div class="stat-label">工单总数</div>
        <div class="stat-value">{{ overview.total_tickets ?? 0 }}</div>
      </div>
      <div class="card stat-card">
        <div class="stat-label">待处理 (PENDING)</div>
        <div class="stat-value">{{ overview.status_breakdown?.PENDING ?? 0 }}</div>
      </div>
      <div class="card stat-card">
        <div class="stat-label">处理中 (IN_PROGRESS)</div>
        <div class="stat-value">{{ overview.status_breakdown?.IN_PROGRESS ?? 0 }}</div>
      </div>
      <div class="card stat-card">
        <div class="stat-label">已完成 (RESOLVED)</div>
        <div class="stat-value">{{ overview.status_breakdown?.RESOLVED ?? 0 }}</div>
      </div>
      <div class="card stat-card">
        <div class="stat-label">已驳回 (REJECTED)</div>
        <div class="stat-value text-danger">{{ overview.status_breakdown?.REJECTED ?? 0 }}</div>
      </div>
    </section>

    <section class="viz-grid">
      <div class="card">
        <div class="panel-header">
          <h2>工单分类分布</h2>
          <span class="muted">按 category 聚合</span>
        </div>
        <div v-if="categoryBars.length === 0" class="empty-box">暂无分类统计数据</div>
        <div v-else class="bar-list">
          <div v-for="bar in categoryBars" :key="bar.label" class="bar-row">
            <div class="bar-info">
              <span class="bar-label">{{ bar.label }}</span>
              <span class="bar-count">{{ bar.count }} 单</span>
            </div>
            <div class="bar-track">
              <div class="bar-fill bar-fill-blue" :style="{ width: bar.percent + '%' }"></div>
            </div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="panel-header">
          <h2>工单优先级分布</h2>
          <span class="muted">按 priority 聚合</span>
        </div>
        <div v-if="priorityBars.length === 0" class="empty-box">暂无优先级统计数据</div>
        <div v-else class="bar-list">
          <div v-for="bar in priorityBars" :key="bar.label" class="bar-row">
            <div class="bar-info">
              <span class="bar-label">{{ bar.label }}</span>
              <span class="bar-count">{{ bar.count }} 单</span>
            </div>
            <div class="bar-track">
              <div class="bar-fill bar-fill-amber" :style="{ width: bar.percent + '%' }"></div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <main class="main-grid">
      <section class="card form-panel">
        <h2>新建事务工单</h2>
        <form class="ticket-form" @submit.prevent="createTicket">
          <label>
            <span>工单标题 *</span>
            <input v-model="form.title" type="text" placeholder="例如：教室投影仪无法连接" />
          </label>
          <label>
            <span>提交人 (requester) *</span>
            <input v-model="form.requester" type="text" placeholder="例如：张三" />
          </label>
          <div class="row-2">
            <label>
              <span>分类</span>
              <input v-model="form.category" type="text" placeholder="general / it / campus" />
            </label>
            <label>
              <span>优先级</span>
              <select v-model="form.priority">
                <option value="low">low（低）</option>
                <option value="medium">medium（中）</option>
                <option value="high">high（高）</option>
                <option value="urgent">urgent（紧急）</option>
              </select>
            </label>
          </div>
          <label>
            <span>详细描述 *</span>
            <textarea
              v-model="form.description"
              rows="4"
              placeholder="填写具体问题与位置信息..."
            ></textarea>
          </label>
          <button type="submit" class="btn btn-primary full-width">提交工单</button>
        </form>
      </section>

      <section class="card list-panel">
        <div class="panel-header">
          <h2>工单列表</h2>
          <div class="filter-bar">
            <select v-model="statusFilter" @change="fetchTickets">
              <option value="">全部状态</option>
              <option value="PENDING">PENDING</option>
              <option value="IN_PROGRESS">IN_PROGRESS</option>
              <option value="RESOLVED">RESOLVED</option>
              <option value="REJECTED">REJECTED</option>
            </select>
            <input
              v-model="requesterFilter"
              type="text"
              placeholder="按提交人筛选"
              @keyup.enter="fetchTickets"
            />
            <button class="btn btn-ghost" @click="fetchTickets">筛选</button>
          </div>
        </div>

        <div v-if="tickets.length === 0" class="empty-box">
          暂无工单数据，可以在左侧创建第一条工单测试联调。
        </div>

        <div v-else class="ticket-list">
          <article v-for="item in tickets" :key="item.ticket_no || item.id" class="ticket-item">
            <div class="ticket-top">
              <div>
                <div class="ticket-no">{{ item.ticket_no }}</div>
                <h3 class="ticket-title">{{ item.title }}</h3>
                <div class="ticket-meta">
                  <span class="tag">提交人：{{ item.requester }}</span>
                  <span class="tag">分类：{{ item.category }}</span>
                  <span class="tag tag-warn">优先级：{{ item.priority }}</span>
                  <span class="tag" :class="statusTagClass(item.status)">状态：{{ item.status }}</span>
                </div>
              </div>
              <div class="actions">
                <button class="btn btn-ghost" @click="changeStatus(item, 'IN_PROGRESS')">处理中</button>
                <button class="btn btn-success" @click="changeStatus(item, 'RESOLVED')">已完成</button>
                <button class="btn btn-danger" @click="changeStatus(item, 'REJECTED')">驳回</button>
              </div>
            </div>
            <p class="ticket-desc">{{ item.description }}</p>
            <div v-if="item.ai_suggestion?.suggestion_note" class="suggestion-box">
              <strong>处理建议（{{ item.ai_suggestion.source || 'worker' }}）：</strong>
              {{ item.ai_suggestion.suggestion_note }}
            </div>
          </article>
        </div>
      </section>
    </main>

    <section class="card notif-panel">
      <div class="panel-header">
        <h2>最近通知（最多 10 条）</h2>
        <span class="muted">已生成建议工单：{{ overview.ai_analyzed_tickets ?? 0 }}</span>
      </div>
      <div v-if="notifications.length === 0" class="empty-box">
        暂无通知记录。
      </div>
      <ul v-else class="notif-list">
        <li v-for="n in notifications" :key="n.id" class="notif-item">
          <span>{{ n.message || n.title || JSON.stringify(n) }}</span>
          <small class="muted">{{ n.created_at || '' }}</small>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.page {
  max-width: 1220px;
  margin: 0 auto;
  padding: 24px 16px 48px;
  color: #1e293b;
  background-color: #f8fafc;
  min-height: 100vh;
}

.card {
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  padding: 20px;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
}

.topbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}

h1 {
  margin: 0;
  font-size: 22px;
  color: #0f172a;
}

h2 {
  margin: 0;
  font-size: 17px;
  color: #0f172a;
}

.subtitle {
  margin: 4px 0 0;
  font-size: 13px;
  color: #475569;
}

.status-group {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-radius: 999px;
  background: #f1f5f9;
  border: 1px solid #cbd5e1;
  font-size: 13px;
  font-weight: 500;
  color: #1e293b;
}

.dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: #94a3b8;
}

.dot.online {
  background: #16a34a;
  box-shadow: 0 0 0 3px rgba(22, 163, 74, 0.18);
}

.banner {
  padding: 12px 16px;
  border-radius: 10px;
  margin-bottom: 16px;
  background: #dcfce7;
  color: #14532d;
  border: 1px solid #86efac;
  font-size: 14px;
}

.banner-error {
  background: #fee2e2;
  color: #7f1d1d;
  border-color: #fca5a5;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 18px;
}

.stat-card {
  padding: 16px 18px;
}

.stat-label {
  font-size: 13px;
  color: #475569;
}

.stat-value {
  margin-top: 6px;
  font-size: 26px;
  font-weight: 700;
  color: #0f172a;
}

.text-danger {
  color: #dc2626;
}

.viz-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
  margin-bottom: 18px;
}

.bar-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.bar-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.bar-info {
  display: flex;
  justify-content: space-between;
  font-size: 13px;
  color: #334155;
}

.bar-label {
  font-weight: 600;
}

.bar-count {
  color: #64748b;
}

.bar-track {
  height: 8px;
  border-radius: 999px;
  background: #f1f5f9;
  overflow: hidden;
}

.bar-fill {
  height: 100%;
  border-radius: 999px;
  transition: width 0.25s ease;
}

.bar-fill-blue {
  background: #2563eb;
}

.bar-fill-amber {
  background: #d97706;
}

.main-grid {
  display: grid;
  grid-template-columns: 360px 1fr;
  gap: 18px;
  align-items: start;
  margin-bottom: 18px;
}

.ticket-form {
  margin-top: 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
  font-weight: 600;
  color: #334155;
}

input,
select,
textarea {
  width: 100%;
  box-sizing: border-box;
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #0f172a;
  font-size: 13px;
  font-family: inherit;
}

.row-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.btn {
  border: 1px solid transparent;
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}

.btn-primary {
  background: #2563eb;
  color: #ffffff;
}

.btn-ghost {
  background: #f1f5f9;
  color: #1e293b;
  border-color: #cbd5e1;
}

.btn-success {
  background: #16a34a;
  color: #ffffff;
}

.btn-danger {
  background: #dc2626;
  color: #ffffff;
}

.full-width {
  width: 100%;
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}

.filter-bar {
  display: flex;
  gap: 8px;
  align-items: center;
}

.filter-bar select,
.filter-bar input {
  width: auto;
  min-width: 120px;
}

.ticket-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.ticket-item {
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 14px;
  background: #fcfcfd;
}

.ticket-no {
  font-size: 12px;
  font-weight: 700;
  color: #2563eb;
  margin-bottom: 2px;
}

.ticket-top {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
  flex-wrap: wrap;
}

.ticket-title {
  margin: 0 0 6px;
  font-size: 15px;
  color: #0f172a;
}

.ticket-meta {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.tag {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 6px;
  background: #e2e8f0;
  color: #1e293b;
}

.tag-warn {
  background: #fef3c7;
  color: #92400e;
}

.tag-pending {
  background: #e0f2fe;
  color: #075985;
}

.tag-progress {
  background: #dbeafe;
  color: #1e40af;
}

.tag-resolved {
  background: #dcfce7;
  color: #166534;
}

.tag-rejected {
  background: #fee2e2;
  color: #991b1b;
}

.actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.ticket-desc {
  margin: 10px 0 0;
  font-size: 13px;
  color: #334155;
}

.suggestion-box {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  color: #166534;
  font-size: 13px;
}

.empty-box {
  padding: 20px;
  text-align: center;
  color: #64748b;
  background: #f8fafc;
  border: 1px dashed #cbd5e1;
  border-radius: 10px;
  font-size: 13px;
}

.notif-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.notif-item {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 8px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  font-size: 13px;
}

.muted {
  color: #64748b;
  font-size: 13px;
}

@media (max-width: 900px) {
  .stats-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .viz-grid,
  .main-grid {
    grid-template-columns: 1fr;
  }
}
</style>