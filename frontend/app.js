const taskForm = document.getElementById('taskForm');
const taskInput = document.getElementById('taskInput');
const sendButton = document.getElementById('sendButton');
const statusBox = document.getElementById('statusBox');
const timeline = document.getElementById('timeline');
const agentDot = document.getElementById('agentDot');
const agentStatus = document.getElementById('agentStatus');

let mobileSocket = null;
let agentOnline = false;
let agentBusy = false;

function userVisibleText(value) {
  if (value === undefined || value === null) {
    return '';
  }
  return String(value).replace(/<meeting_code(?::\d+ digits)?>/g, '会议码已脱敏');
}

function userVisibleJson(value) {
  return userVisibleText(JSON.stringify(value, null, 2));
}

function updateSendButton() {
  sendButton.disabled = !agentOnline || agentBusy;
  sendButton.title = agentBusy ? '当前任务正在执行或等待人工确认，请先点击继续执行或取消任务。' : '';
}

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
  parts.push(userVisibleText(message));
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

  if (details.askUserInput) {
    content.appendChild(buildAskUserInputCard(details.askUserInput));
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
    pre.textContent = userVisibleJson(details.observation);
    content.appendChild(pre);
  }

  item.appendChild(time);
  item.appendChild(content);
  timeline.prepend(item);
}

function buildHumanConfirmationCard(message) {
  const isManualCompletion = message.type === 'manual_completion_required' || message.mode === 'manual_completion_required';
  const card = document.createElement('div');
  card.className = 'human-card';

  const title = document.createElement('strong');
  title.textContent = isManualCompletion ? '需要你手动完成' : '等待你在电脑端处理';
  card.appendChild(title);

  const error = message.observation?.error || message.pause_context?.last_error || null;
  const body = document.createElement('div');
  body.className = 'human-body';
  const reasonText = userVisibleText(message.message || error?.detail || '任务需要人工确认');
  const suggestionText = userVisibleText(error?.suggestion || (isManualCompletion ? '请在电脑端手动完成后点击“我已手动完成，验证结果”，或取消任务。' : '请在电脑端处理后点击“我已处理，继续执行”，或取消任务。'));
  body.textContent = isManualCompletion
    ? `${reasonText} 这不是继续自动点击的暂停点：当前界面超出 Phase 6 可控 Skill 边界，Agent 只会验证你手动完成后的结果。${suggestionText}`
    : `${reasonText} 任务仍在等待人工确认，不是失败，也不是卡住。${suggestionText}`;
  card.appendChild(body);

  const summary = document.createElement('div');
  summary.className = 'human-summary';
  summary.textContent = [
    `当前状态=${isManualCompletion ? '等待手动完成' : '等待人工确认'}`,
    `reason=${typeof message.reason === 'string' ? message.reason : JSON.stringify(message.reason || '')}`,
    `resume_point=${typeof message.resume_point === 'string' ? message.resume_point : JSON.stringify(message.resume_point || '')}`,
    message.timeout_ms ? `timeout=${Math.round(message.timeout_ms / 1000)}秒` : null,
    `error.code=${error?.code || '-'}`,
  ].filter(Boolean).join(' / ');
  card.appendChild(summary);

  const actionHint = document.createElement('div');
  actionHint.className = 'human-action-hint';
  actionHint.textContent = isManualCompletion
    ? '建议动作：请在电脑端手动完成入会，然后回到手机端点击验证结果。'
    : '建议动作：请先在电脑端完成提示中的操作，然后回到手机端继续执行。';
  card.appendChild(actionHint);

  const context = document.createElement('pre');
  context.textContent = userVisibleJson(
    {
      reason: message.reason,
      resume_point: message.resume_point,
      previous_safe_checkpoint: message.previous_safe_checkpoint,
      pause_context: message.pause_context || null,
      error,
    },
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
    const optionId = typeof option === 'string' ? option : option.id;
    button.textContent = typeof option === 'string' ? option : (option.label || option.id);
    button.addEventListener('click', () => sendHumanResponse(message.task_id, optionId, card));
    actions.appendChild(button);
  });
  card.appendChild(actions);
  return card;
}

function buildAskUserInputCard(message) {
  const schema = message.input_schema || {};
  const card = document.createElement('div');
  card.className = 'input-card';

  const title = document.createElement('strong');
  title.textContent = '需要补充信息';
  card.appendChild(title);

  const body = document.createElement('div');
  body.className = 'human-body';
  body.textContent = userVisibleText(message.message || '请补充必要信息后继续。');
  card.appendChild(body);

  const form = document.createElement('form');
  form.className = 'input-card-form';

  const label = document.createElement('label');
  label.textContent = schema.label || schema.field || '补充信息';
  form.appendChild(label);

  const input = document.createElement('input');
  input.type = schema.type === 'digits' ? 'text' : 'text';
  input.inputMode = schema.type === 'digits' ? 'numeric' : 'text';
  input.placeholder = schema.placeholder || '';
  input.minLength = schema.min_length || 0;
  input.maxLength = schema.max_length || 80;
  input.required = Boolean(schema.required);
  form.appendChild(input);

  const submit = document.createElement('button');
  submit.type = 'submit';
  submit.textContent = '提交并继续';
  form.appendChild(submit);

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (card.dataset.submitted === 'true') {
      return;
    }
    const value = input.value.trim();
    if (schema.type === 'digits' && !/^\d{4,15}$/.test(value)) {
      statusBox.textContent = '会议码必须是 4-15 位数字';
      return;
    }
    await sendUserInputProvided(message.task_id, schema.field, value, card);
  });

  card.appendChild(form);
  return card;
}

async function sendHumanResponse(taskId, selectedOption, card) {
  try {
    if (card?.dataset.submitted === 'true') {
      return;
    }
    if (card) {
      card.dataset.submitted = 'true';
    }
    if (card) {
      card.querySelectorAll('button').forEach((button) => {
        button.disabled = true;
      });
    }
    const response = await fetch('/api/human_response', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        task_id: taskId,
        selected_option: selectedOption,
        resume_policy: selectedOption === 'cancel' ? 'cancel' : 'from_resume_point',
        user_note: selectedOption === 'cancel' ? '用户取消任务' : '已在电脑端处理',
      }),
    });
    const body = await response.json();
    statusBox.textContent = userVisibleText(body.message || '人工确认已发送');
    appendTimeline(statusBox.textContent, response.ok ? 'success' : 'failed');
    if (response.ok) {
      agentBusy = true;
      updateSendButton();
      if (selectedOption === 'cancel' && card) {
        card.remove();
      }
    } else if (card) {
      card.dataset.submitted = 'false';
      card.querySelectorAll('button').forEach((button) => {
        button.disabled = false;
      });
    }
  } catch (error) {
    if (card) {
      card.dataset.submitted = 'false';
      card.querySelectorAll('button').forEach((button) => {
        button.disabled = false;
      });
    }
    statusBox.textContent = '人工确认发送失败';
    appendTimeline(statusBox.textContent, 'failed');
  }
}

async function sendUserInputProvided(taskId, field, value, card) {
  try {
    card.dataset.submitted = 'true';
    card.querySelectorAll('button, input').forEach((control) => {
      control.disabled = true;
    });
    const response = await fetch('/api/user_input_provided', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ task_id: taskId, field, value }),
    });
    const body = await response.json();
    statusBox.textContent = userVisibleText(body.message || '补充信息已提交');
    appendTimeline(statusBox.textContent, response.ok ? 'success' : 'failed', {
      errorCode: body.error?.code,
    });
    if (response.ok) {
      agentBusy = true;
      updateSendButton();
    } else {
      card.dataset.submitted = 'false';
      card.querySelectorAll('button, input').forEach((control) => {
        control.disabled = false;
      });
    }
  } catch (error) {
    card.dataset.submitted = 'false';
    card.querySelectorAll('button, input').forEach((control) => {
      control.disabled = false;
    });
    statusBox.textContent = '补充信息提交失败';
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
    row.textContent = `${label}: ${userVisibleText(value)}`;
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
    title.textContent = '腾讯会议候选控件（Probe 仅观察）';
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
    ['meeting_code', meeting.meeting_code_masked ? '会议码已脱敏' : null],
    ['warning', meeting.warning],
  ];

  fields.forEach(([label, value]) => {
    if (value === undefined || value === null || value === '') {
      return;
    }
    const row = document.createElement('div');
    row.textContent = `${label}: ${userVisibleText(value)}`;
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
  agentOnline = ['online', 'executing', 'waiting_human_confirmation'].includes(status);
  agentBusy = ['executing', 'waiting_human_confirmation'].includes(status);
  agentDot.className = `status-dot ${agentOnline ? 'online' : 'offline'}`;
  const suffix = agentId ? `：${agentId}` : '';
  if (!agentOnline) {
    agentStatus.textContent = 'Windows Agent 未连接';
  } else if (agentBusy) {
    agentStatus.textContent = `Windows Agent 忙碌中${suffix}`;
  } else {
    agentStatus.textContent = `Windows Agent 已连接${suffix}`;
  }
  updateSendButton();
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
      agentBusy = true;
      updateSendButton();
      statusBox.textContent = userVisibleText(`正在执行：${message.message}`);
      appendTimeline(message.message, 'info', {
        skill_name: message.skill_name,
        status: message.status,
        timestamp: message.timestamp,
      });
      return;
    }

    if (message.type === 'task_complete') {
      agentBusy = false;
      updateSendButton();
      const observation = message.final_observation || {};
      const data = observation.data || {};
      const errorCode = observation.error?.code;
      const internalCode = observation.error?.internal_code;
      const isPartialSuccess = message.status === 'partial_success';
      if (data.status_reason === 'executing_current_skill') {
        statusBox.textContent = 'Agent 正在响应本次状态查询';
      } else if (errorCode === 'MANUAL_COMPLETION_USER_CONFIRMED_UNVERIFIED') {
        statusBox.textContent = '用户已确认完成，但系统未自动验证';
      } else {
        statusBox.textContent = message.status === 'success' ? '任务完成' : (isPartialSuccess ? '任务部分完成' : '任务失败');
      }
      appendTimeline(message.message, message.status === 'success' ? 'success' : ((isPartialSuccess || errorCode === 'MANUAL_COMPLETION_USER_CONFIRMED_UNVERIFIED') ? 'warning' : 'failed'), {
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

    if (message.type === 'ask_user_for_input') {
      agentBusy = false;
      updateSendButton();
      statusBox.textContent = userVisibleText(message.message || '需要补充信息');
      appendTimeline(statusBox.textContent, 'warning', {
        status: 'WAITING_USER_INPUT',
        timestamp: message.created_at ? message.created_at * 1000 : Date.now(),
        askUserInput: message,
      });
      return;
    }

    if (message.type === 'circuit_breaker') {
      agentBusy = true;
      updateSendButton();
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

    if (message.type === 'human_confirmation_required' || message.type === 'manual_completion_required') {
      agentBusy = true;
      updateSendButton();
      statusBox.textContent = userVisibleText(message.message || (message.type === 'manual_completion_required' ? '任务等待你手动完成' : '任务等待人工确认'));
      appendTimeline(statusBox.textContent, 'warning', {
        skill_name: message.skill_name,
        status: message.type === 'manual_completion_required' ? 'waiting_manual_completion' : 'waiting_human_confirmation',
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
  if (agentBusy) {
    statusBox.textContent = '当前任务正在执行或等待人工确认，请先点击继续执行或取消任务。';
    appendTimeline('当前任务正在等待人工确认，请先继续或取消。', 'warning', {
      errorCode: 'AGENT_BUSY',
    });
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
      const message = body.error?.code === 'AGENT_BUSY'
        ? '当前任务正在等待人工确认，请先继续或取消。'
        : body.error?.detail ||
          body.error?.suggestion ||
          body.detail?.message ||
          body.message ||
          '任务创建失败';
      statusBox.textContent = userVisibleText(
        response.status === 503 ? 'Windows Agent 未连接，请先启动 Agent' : message,
      );
      appendTimeline(statusBox.textContent, 'warning', {
        errorCode: body.error?.code,
        status: body.current_state,
      });
      return;
    }

    agentBusy = true;
    if (body.status === 'WAITING_USER_INPUT') {
      agentBusy = false;
    }
    updateSendButton();
    statusBox.textContent = body.status === 'WAITING_USER_INPUT' ? '任务已创建，等待补充信息' : '任务已创建，等待 Windows Agent 执行';
    appendTimeline(userVisibleText(body.message || '任务已创建，已下发给 Windows Agent'), 'success');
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
    updateSendButton();
  }
});

setAgentStatus('offline');
connectMobileSocket();
