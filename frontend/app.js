const taskForm = document.getElementById('taskForm');
const taskInput = document.getElementById('taskInput');
const sendButton = document.getElementById('sendButton');
const statusBox = document.getElementById('statusBox');
const timeline = document.getElementById('timeline');
const agentDot = document.getElementById('agentDot');
const agentStatus = document.getElementById('agentStatus');

let mobileSocket = null;
let agentOnline = false;

function formatEventTime(timestamp) {
  if (!timestamp) {
    return new Date().toLocaleTimeString();
  }
  return new Date(timestamp).toLocaleTimeString();
}

function appendTimeline(message, kind = 'info', details = {}) {
  const item = document.createElement('li');
  item.className = `timeline-item ${kind}`;

  const time = document.createElement('time');
  time.textContent = formatEventTime(details.timestamp);

  const content = document.createElement('div');
  content.className = 'timeline-content';

  const text = document.createElement('span');
  const parts = [];
  if (details.skill_name) {
    parts.push(`[${details.skill_name}]`);
  }
  if (details.status) {
    parts.push(`status=${details.status}`);
  }
  parts.push(message);
  text.textContent = parts.join(' ');
  content.appendChild(text);

  if (details.errorCode) {
    const error = document.createElement('code');
    error.className = 'error-code';
    error.textContent = `error.code=${details.errorCode}`;
    content.appendChild(error);
  }

  if (details.internalCode) {
    const internal = document.createElement('code');
    internal.className = 'error-code';
    internal.textContent = `internal_code=${details.internalCode}`;
    content.appendChild(internal);
  }

  if (details.humanConfirmation) {
    content.appendChild(buildHumanConfirmationCard(details.humanConfirmation));
  }

  if (details.observation) {
    const browserSummary = buildBrowserSummary(details.observation);
    if (browserSummary) {
      content.appendChild(browserSummary);
    }

    const desktopSummary = buildDesktopSummary(details.observation);
    if (desktopSummary) {
      content.appendChild(desktopSummary);
    }

    const meetingSummary = buildMeetingSummary(details.observation);
    if (meetingSummary) {
      content.appendChild(meetingSummary);
    }

    if (details.observation.screenshot_thumbnail) {
      const image = document.createElement('img');
      image.className = 'screenshot-thumb';
      image.alt = 'Windows desktop snapshot';
      image.src = details.observation.screenshot_thumbnail;
      content.appendChild(image);
    }

    const pre = document.createElement('pre');
    pre.textContent = JSON.stringify(details.observation, null, 2);
    content.appendChild(pre);
  }

  item.appendChild(time);
  item.appendChild(content);
  timeline.prepend(item);
}

function buildHumanConfirmationCard(message) {
  const card = document.createElement('div');
  card.className = 'human-card';

  const title = document.createElement('strong');
  title.textContent = message.message || '任务需要人工确认';
  card.appendChild(title);

  const context = document.createElement('pre');
  context.textContent = JSON.stringify(
    {
      reason: message.reason,
      resume_point: message.resume_point,
      previous_safe_checkpoint: message.previous_safe_checkpoint,
      pause_context: message.pause_context || null,
      error: message.observation?.error || null,
    },
    null,
    2,
  );
  card.appendChild(context);

  if (message.observation?.screenshot_thumbnail) {
    const image = document.createElement('img');
    image.className = 'screenshot-thumb';
    image.alt = 'Windows desktop snapshot';
    image.src = message.observation.screenshot_thumbnail;
    card.appendChild(image);
  }

  const actions = document.createElement('div');
  actions.className = 'human-actions';
  (message.options || []).forEach((option) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = option.label || option.id;
    button.addEventListener('click', () => sendHumanResponse(message.task_id, option.id));
    actions.appendChild(button);
  });
  card.appendChild(actions);
  return card;
}

async function sendHumanResponse(taskId, selectedOption) {
  try {
    const response = await fetch('/api/human_response', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        task_id: taskId,
        selected_option: selectedOption,
        user_note: selectedOption === 'continue' ? '已在电脑端处理' : '用户取消任务',
      }),
    });
    const body = await response.json();
    statusBox.textContent = body.message || '人工确认已发送';
    appendTimeline(statusBox.textContent, response.ok ? 'success' : 'failed');
  } catch (error) {
    statusBox.textContent = '人工确认发送失败';
    appendTimeline(statusBox.textContent, 'failed');
  }
}

function buildBrowserSummary(observation) {
  const data = observation?.data || {};
  if (!data.snapshot_id && !data.url && !data.ref_count) {
    return null;
  }

  const summary = document.createElement('div');
  summary.className = 'browser-summary';

  const fields = [
    ['当前 URL', data.url],
    ['页面标题', data.title],
    ['snapshot_id', data.snapshot_id],
    ['ref_count', data.ref_count],
  ];

  fields.forEach(([label, value]) => {
    if (value === undefined || value === null || value === '') {
      return;
    }
    const row = document.createElement('div');
    row.textContent = `${label}: ${value}`;
    summary.appendChild(row);
  });

  if (Array.isArray(data.refs_preview) && data.refs_preview.length > 0) {
    const refs = document.createElement('ol');
    refs.className = 'refs-preview';
    data.refs_preview.slice(0, 8).forEach((ref) => {
      const item = document.createElement('li');
      item.textContent = `${ref.ref} role=${ref.role || '-'} name=${ref.name || '-'} source=${ref.source} element_type=${ref.element_type || '-'} interactable=${ref.interactable}`;
      refs.appendChild(item);
    });
    summary.appendChild(refs);
  }

  return summary;
}

function buildDesktopSummary(observation) {
  const desktop = observation?.data?.desktop;
  if (!desktop) {
    return null;
  }

  const summary = document.createElement('div');
  summary.className = 'desktop-summary';

  const fields = [
    ['active_window_title', observation.active_window_title],
    ['window_title', desktop.window_title],
    ['snapshot_id', desktop.snapshot_id],
    ['ref_count', desktop.ref_count],
    ['backend', desktop.backend],
  ];

  fields.forEach(([label, value]) => {
    if (value === undefined || value === null || value === '') {
      return;
    }
    const row = document.createElement('div');
    row.textContent = `${label}: ${value}`;
    summary.appendChild(row);
  });

  if (Array.isArray(desktop.refs_preview) && desktop.refs_preview.length > 0) {
    const title = document.createElement('strong');
    title.textContent = 'refs_preview';
    summary.appendChild(title);

    const refs = document.createElement('ol');
    refs.className = 'refs-preview';
    desktop.refs_preview.slice(0, 8).forEach((ref) => {
      const item = document.createElement('li');
      item.textContent = `${ref.ref} ${ref.control_type || '-'} / ${ref.name || '-'} / editable=${ref.editable} / interactable=${ref.interactable}`;
      refs.appendChild(item);
    });
    summary.appendChild(refs);
  }

  if (Array.isArray(desktop.meeting_candidates) && desktop.meeting_candidates.length > 0) {
    const title = document.createElement('strong');
    title.textContent = '腾讯会议候选控件（Phase 5 仅观察）';
    summary.appendChild(title);

    const candidates = document.createElement('ol');
    candidates.className = 'refs-preview';
    desktop.meeting_candidates.slice(0, 8).forEach((candidate) => {
      const item = document.createElement('li');
      item.textContent = `${candidate.ref} / ${candidate.control_type} / ${candidate.name || '-'} / ${candidate.candidate_type} / confidence=${candidate.confidence}`;
      candidates.appendChild(item);
    });
    summary.appendChild(candidates);
  }

  if (desktop.phase_boundary) {
    const note = document.createElement('div');
    note.className = 'phase-note';
    note.textContent = desktop.phase_boundary;
    summary.appendChild(note);
  }

  return summary;
}

function buildMeetingSummary(observation) {
  const meeting = observation?.data?.meeting;
  if (!meeting) {
    return null;
  }

  const summary = document.createElement('div');
  summary.className = 'meeting-summary';
  const fields = [
    ['task_type', meeting.task_type],
    ['current_state', meeting.current_state],
    ['entered_meeting', meeting.entered_meeting],
    ['need_user_action', meeting.need_user_action],
    ['meeting_code', meeting.meeting_code_masked],
    ['warning', meeting.warning],
  ];

  fields.forEach(([label, value]) => {
    if (value === undefined || value === null || value === '') {
      return;
    }
    const row = document.createElement('div');
    row.textContent = `${label}: ${value}`;
    summary.appendChild(row);
  });

  if (meeting.warning_detail) {
    const warning = document.createElement('code');
    warning.className = 'warning-code';
    warning.textContent = `warning=${meeting.warning_detail.code}`;
    summary.appendChild(warning);
  }

  return summary;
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
      appendTimeline(message.message, 'info', {
        skill_name: message.skill_name,
        status: message.status,
        timestamp: message.timestamp,
      });
      return;
    }

    if (message.type === 'task_complete') {
      const observation = message.final_observation || {};
      const data = observation.data || {};
      const errorCode = observation.error?.code;
      const internalCode = observation.error?.internal_code;
      if (data.status_reason === 'executing_current_skill') {
        statusBox.textContent = 'Agent 正在响应本次状态查询';
      } else {
        statusBox.textContent = message.status === 'success' ? '任务完成' : '任务失败';
      }
      appendTimeline(message.message, message.status === 'success' ? 'success' : 'failed', {
        skill_name: message.skill_name,
        status: message.status,
        timestamp: observation.timestamp,
        observation,
        errorCode,
        internalCode,
      });
      return;
    }

    if (message.type === 'tool_result') {
      statusBox.textContent = message.status === 'success' ? 'Tool 调用完成' : 'Tool 调用失败';
      appendTimeline(message.message, message.status === 'success' ? 'success' : 'failed', {
        skill_name: message.tool_name,
        status: message.status,
        timestamp: message.timestamp,
        observation: {
          level: 'full',
          screenshot_thumbnail: message.observation?.screenshot_thumbnail || null,
          active_window_title: message.observation?.active_window_title || null,
          data: message.data || {},
          error: message.error || null,
          timestamp: message.timestamp,
        },
        errorCode: message.error?.code,
        internalCode: message.error?.internal_code,
      });
      return;
    }

    if (message.type === 'circuit_breaker') {
      statusBox.textContent = '任务已触发熔断，等待人工确认';
      appendTimeline(message.reason || '任务已触发熔断', 'warning', {
        humanConfirmation: {
          task_id: message.task_id,
          message: message.message,
          pause_context: message.pause_context,
          options: [
            { id: 'continue', label: '我已处理，继续执行' },
            { id: 'cancel', label: '取消任务' },
          ],
        },
      });
      return;
    }

    if (message.type === 'human_confirmation_required') {
      statusBox.textContent = message.message || '任务等待人工确认';
      appendTimeline(statusBox.textContent, 'warning', {
        skill_name: message.skill_name,
        status: 'waiting_human_confirmation',
        timestamp: message.timestamp,
        humanConfirmation: message,
        observation: message.observation,
        errorCode: message.observation?.error?.code || message.pause_context?.last_error?.code,
        internalCode: message.observation?.error?.internal_code || message.pause_context?.last_error?.internal_code,
      });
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
    if (body.skill_name) {
      appendTimeline(`后端已选择 ${body.skill_name}`, 'info', {
        skill_name: body.skill_name,
        status: 'dispatched',
      });
    }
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
