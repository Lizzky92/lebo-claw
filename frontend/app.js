const taskForm = document.getElementById('taskForm');
const taskInput = document.getElementById('taskInput');
const sendButton = document.getElementById('sendButton');
const statusBox = document.getElementById('statusBox');
const timeline = document.getElementById('timeline');
const agentDot = document.getElementById('agentDot');
const agentStatus = document.getElementById('agentStatus');

let mobileSocket = null;
let agentOnline = false;

function appendTimeline(message, kind = 'info') {
  const item = document.createElement('li');
  item.className = `timeline-item ${kind}`;

  const time = document.createElement('time');
  time.textContent = new Date().toLocaleTimeString();

  const text = document.createElement('span');
  text.textContent = message;

  item.appendChild(time);
  item.appendChild(text);
  timeline.prepend(item);
}

function setAgentStatus(status, agentId) {
  agentOnline = status === 'online';
  agentDot.className = `status-dot ${agentOnline ? 'online' : 'offline'}`;
  agentStatus.textContent = agentOnline
    ? `Windows Agent 已连接${agentId ? `：${agentId}` : ''}`
    : 'Windows Agent 未连接';
}

function connectMobileSocket() {
  const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const wsUrl = `${wsProtocol}//${window.location.host}/ws/mobile`;

  mobileSocket = new WebSocket(wsUrl);

  mobileSocket.addEventListener('open', () => {
    appendTimeline('手机端已连接后端状态通道');
  });

  mobileSocket.addEventListener('message', (event) => {
    const message = JSON.parse(event.data);

    if (message.type === 'agent_status') {
      setAgentStatus(message.status, message.agent_id);
      appendTimeline(
        message.status === 'online' ? 'Windows Agent 已上线' : 'Windows Agent 已离线',
        message.status === 'online' ? 'success' : 'warning',
      );
      return;
    }

    if (message.type === 'step_update') {
      statusBox.textContent = `正在执行：${message.message}`;
      appendTimeline(message.message, 'info');
      return;
    }

    if (message.type === 'task_complete') {
      statusBox.textContent = message.status === 'success' ? '任务完成' : '任务失败';
      appendTimeline(message.message, message.status === 'success' ? 'success' : 'failed');
      return;
    }

    if (message.type === 'circuit_breaker') {
      statusBox.textContent = '任务已触发熔断，等待人工确认';
      appendTimeline(message.reason || '任务已触发熔断', 'warning');
    }
  });

  mobileSocket.addEventListener('close', () => {
    appendTimeline('状态通道已断开，正在重连', 'warning');
    window.setTimeout(connectMobileSocket, 1500);
  });

  mobileSocket.addEventListener('error', () => {
    statusBox.textContent = '状态通道连接异常';
  });
}

taskForm.addEventListener('submit', async (event) => {
  event.preventDefault();

  const userInput = taskInput.value.trim();
  if (!userInput) {
    statusBox.textContent = '请输入任务指令';
    return;
  }

  sendButton.disabled = true;
  statusBox.textContent = '正在创建任务';

  try {
    const response = await fetch('/api/task', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ user_input: userInput }),
    });

    const body = await response.json();
    if (!response.ok) {
      const message = body.detail?.message || body.message || '任务创建失败';
      statusBox.textContent =
        response.status === 503 ? 'Windows Agent 未连接，请先启动 Agent' : message;
      appendTimeline(statusBox.textContent, 'warning');
      return;
    }

    statusBox.textContent = '任务已创建，等待 Windows Agent 执行';
    appendTimeline(body.message || '任务已创建，已下发给 Windows Agent', 'success');
    taskInput.value = '';
  } catch (error) {
    statusBox.textContent = '无法连接后端，请确认服务已启动';
    appendTimeline(statusBox.textContent, 'failed');
  } finally {
    sendButton.disabled = false;
  }
});

setAgentStatus('offline');
connectMobileSocket();
