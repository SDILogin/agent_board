const API_ROOT = "/api/agent_board";
const REFRESH_INTERVAL_MS = 5000;

const elements = {
  board: document.querySelector("#board"),
  emptyState: document.querySelector("#empty-state"),
  projectNavigation: document.querySelector("#project-navigation"),
  projectTabs: document.querySelector("#project-tabs"),
  retryButton: document.querySelector("#retry-button"),
  statusBanner: document.querySelector("#status-banner"),
  statusMessage: document.querySelector("#status-message"),
  linkNotice: document.querySelector("#link-notice"),
  linkNoticeMessage: document.querySelector("#link-notice-message"),
  updatedAt: document.querySelector("#updated-at"),
  copyStatus: document.querySelector("#copy-status"),
  dialog: document.querySelector("#task-dialog"),
  dialogClose: document.querySelector("#dialog-close"),
  dialogCopy: document.querySelector("#dialog-copy"),
  dialogTaskId: document.querySelector("#dialog-task-id"),
  dialogTitle: document.querySelector("#dialog-title"),
  dialogDescription: document.querySelector("#dialog-description"),
  dialogMetadata: document.querySelector("#dialog-metadata"),
  eventList: document.querySelector("#event-list"),
  eventsStatus: document.querySelector("#events-status"),
  lists: {
    todo: document.querySelector("#todo-list"),
    in_progress: document.querySelector("#in-progress-list"),
    done: document.querySelector("#done-list"),
  },
  counts: {
    todo: document.querySelector("#todo-count"),
    in_progress: document.querySelector("#in-progress-count"),
    done: document.querySelector("#done-count"),
  },
};

const state = {
  projects: [],
  selectedProjectId: null,
  tasks: [],
  openTaskId: null,
  events: [],
  refreshing: false,
  refreshPending: false,
  hasLoaded: false,
  lastUpdated: null,
  openedFromDirectLink: false,
  projectsRenderKey: null,
  boardRenderKey: null,
};

let taskModal = null;
let modalCloseReason = null;
let modalReturnFocus = null;
let modalReturnTaskId = null;
let modalIsShowing = false;
let modalHidePending = false;
let modalIsHiding = false;
let modalShowPending = false;

function apiError(message, status = null) {
  const error = new Error(message);
  error.status = status;
  return error;
}

async function fetchJson(path) {
  let response;
  try {
    response = await fetch(path, { headers: { Accept: "application/json" }, cache: "no-store" });
  } catch (_error) {
    throw apiError("The Agent Board API is unavailable.");
  }
  let payload;
  try {
    payload = await response.json();
  } catch (_error) {
    throw apiError("The Agent Board API returned an invalid response.", response.status);
  }
  if (!response.ok) throw apiError(payload?.error?.message || `Request failed (${response.status}).`, response.status);
  return payload;
}

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function formatEventType(value) { return value ? value.replaceAll("_", " ") : ""; }
function showBanner(error) { elements.statusMessage.textContent = error.message; elements.statusBanner.hidden = false; }
function hideBanner() { elements.statusBanner.hidden = true; }
function showLinkNotice(message) { elements.linkNoticeMessage.textContent = message; elements.linkNotice.hidden = false; }
function clearLinkNotice() { elements.linkNotice.hidden = true; elements.linkNoticeMessage.textContent = ""; }

function sortProjects(projects) {
  return [...projects].sort((left, right) => left.id - right.id);
}

function parseId(value) {
  if (value === null) return { id: null, invalid: false };
  if (!/^[1-9]\d*$/.test(value)) return { id: null, invalid: true };
  const id = Number(value);
  return { id: Number.isSafeInteger(id) ? id : null, invalid: !Number.isSafeInteger(id) };
}

function readRoute() {
  const params = new URLSearchParams(window.location.search);
  const project = parseId(params.get("project_id"));
  const task = parseId(params.get("task_id"));
  return { projectId: project.id, taskId: task.id, invalidProjectId: project.invalid, invalidTaskId: task.invalid };
}

function routePath(projectId, taskId) {
  const params = new URLSearchParams();
  if (projectId !== null) params.set("project_id", String(projectId));
  if (taskId !== null) params.set("task_id", String(taskId));
  return params.size ? `/?${params.toString()}` : "/";
}

function writeRoute(projectId, taskId, mode) {
  const next = routePath(projectId, taskId);
  if (next !== `${window.location.pathname}${window.location.search}`) window.history[`${mode}State`]({}, "", next);
}

function addText(parent, tagName, className, text) {
  const element = document.createElement(tagName);
  if (className) element.className = className;
  element.textContent = text;
  parent.append(element);
  return element;
}

function projectsRenderKey() {
  return JSON.stringify([
    state.selectedProjectId,
    state.projects.map((project) => [project.id, project.name, project.todo_count, project.active_task_count]),
  ]);
}

function projectTaskSummary(project) {
  const pendingLabel = `${project.todo_count} pending ${project.todo_count === 1 ? "task" : "tasks"}`;
  const activeLabel = `${project.active_task_count} active ${project.active_task_count === 1 ? "task" : "tasks"}`;
  return { visible: `${project.name} · ○ ${project.todo_count}`, accessible: `${project.name} · ${pendingLabel}, ${activeLabel}` };
}

function revealProjectTabHorizontally(tab) {
  const containerRect = elements.projectTabs.getBoundingClientRect();
  const tabRect = tab.getBoundingClientRect();
  if (tabRect.left < containerRect.left) {
    elements.projectTabs.scrollLeft -= containerRect.left - tabRect.left;
  } else if (tabRect.right > containerRect.right) {
    elements.projectTabs.scrollLeft += tabRect.right - containerRect.right;
  }
}

function renderProjects() {
  const renderKey = projectsRenderKey();
  elements.projectNavigation.hidden = state.projects.length === 0;
  if (renderKey === state.projectsRenderKey) return;

  const previousScrollLeft = elements.projectTabs.scrollLeft;
  elements.projectTabs.replaceChildren();
  state.projects.forEach((project) => {
    const tab = document.createElement("button");
    tab.type = "button";
    const selected = project.id === state.selectedProjectId;
    const hasActiveTasks = project.active_task_count > 0;
    const summary = projectTaskSummary(project);
    tab.className = `nav-link project-chip${selected ? " active" : ""}${hasActiveTasks ? " has-active-tasks" : ""}`;
    tab.id = `project-tab-${project.id}`;
    tab.dataset.projectId = String(project.id);
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-controls", "board");
    tab.setAttribute("aria-label", summary.accessible);
    tab.setAttribute("aria-selected", String(selected));
    tab.tabIndex = selected ? 0 : -1;
    tab.title = summary.accessible;
    tab.textContent = summary.visible;
    elements.projectTabs.append(tab);
  });
  state.projectsRenderKey = renderKey;
  const selectedTab = elements.projectTabs.querySelector('[aria-selected="true"]');
  if (selectedTab) {
    elements.board.setAttribute("aria-labelledby", selectedTab.id);
    window.requestAnimationFrame(() => {
      elements.projectTabs.scrollLeft = previousScrollLeft;
      revealProjectTabHorizontally(selectedTab);
    });
  } else {
    elements.board.removeAttribute("aria-labelledby");
  }
}

function taskReference(task) {
  return `Agent Board task #${task.id} (project #${task.project_id}): ${task.title}\n${window.location.origin}/?project_id=${task.project_id}&task_id=${task.id}`;
}

function fallbackCopy(text) {
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.append(textarea);
  textarea.select();
  const copied = document.execCommand("copy");
  textarea.remove();
  if (!copied) throw new Error("Copy command failed");
}

async function copyTaskReference(task, button) {
  const originalText = button.textContent;
  const originalLabel = button.getAttribute("aria-label");
  const originalTitle = button.getAttribute("title");
  const iconOnly = button.classList.contains("card-copy-button");
  try {
    if (navigator.clipboard?.writeText) {
      try { await navigator.clipboard.writeText(taskReference(task)); } catch (_error) { fallbackCopy(taskReference(task)); }
    } else {
      fallbackCopy(taskReference(task));
    }
    if (iconOnly) {
      button.setAttribute("aria-label", `Copied reference for task ${task.id}`);
      button.title = "Copied";
    } else {
      button.textContent = "Copied";
    }
    elements.copyStatus.textContent = `Copied reference for task #${task.id}.`;
  } catch (_error) {
    if (iconOnly) {
      button.setAttribute("aria-label", `Copy failed for task ${task.id}`);
      button.title = "Copy failed";
    } else {
      button.textContent = "Copy failed";
    }
    elements.copyStatus.textContent = `Could not copy reference for task #${task.id}.`;
  }
  window.setTimeout(() => {
    if (!button.isConnected) return;
    if (iconOnly) {
      if (originalLabel === null) button.removeAttribute("aria-label");
      else button.setAttribute("aria-label", originalLabel);
      if (originalTitle === null) button.removeAttribute("title");
      else button.title = originalTitle;
    } else {
      button.textContent = originalText;
    }
  }, 1800);
}

function copyIcon() {
  const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  icon.setAttribute("viewBox", "0 0 16 16");
  icon.setAttribute("width", "16");
  icon.setAttribute("height", "16");
  icon.setAttribute("fill", "currentColor");
  icon.setAttribute("aria-hidden", "true");
  icon.setAttribute("focusable", "false");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", "M4 2.5A1.5 1.5 0 0 1 5.5 1h7A1.5 1.5 0 0 1 14 2.5v7a1.5 1.5 0 0 1-1.5 1.5h-7A1.5 1.5 0 0 1 4 9.5zm1.5-.5a.5.5 0 0 0-.5.5v7a.5.5 0 0 0 .5.5h7a.5.5 0 0 0 .5-.5v-7a.5.5 0 0 0-.5-.5zM2.5 5A.5.5 0 0 0 2 5.5v7a.5.5 0 0 0 .5.5h7a.5.5 0 0 0 .5-.5V12h1v.5A1.5 1.5 0 0 1 9.5 14h-7A1.5 1.5 0 0 1 1 12.5v-7A1.5 1.5 0 0 1 2.5 4H3v1z");
  icon.append(path);
  return icon;
}

function positionTaskPreview(shell, preview) {
  window.requestAnimationFrame(() => {
    if (!shell.isConnected || !preview.isConnected) return;
    const shellRect = shell.getBoundingClientRect();
    const previewHeight = preview.getBoundingClientRect().height;
    const spaceBelow = window.innerHeight - shellRect.bottom;
    const spaceAbove = shellRect.top;
    const showAbove = spaceBelow < previewHeight + 12 && spaceAbove > spaceBelow;
    const availableSpace = Math.max(64, (showAbove ? spaceAbove : spaceBelow) - 12);
    shell.classList.toggle("preview-above", showAbove);
    shell.style.setProperty("--task-preview-max-height", `${availableSpace}px`);
  });
}

function taskStateSymbol(state) {
  return { in_progress: "", todo: "○", done: "✓" }[state] ?? "•";
}

function renderCard(task) {
  const shell = document.createElement("article");
  shell.className = "task-card-shell";
  const card = document.createElement("button");
  card.type = "button";
  card.className = "card card-body task-card";
  card.dataset.taskId = String(task.id);
  card.setAttribute("aria-label", `Open details for task ${task.id}, ${formatEventType(task.state)}: ${task.title}`);
  card.addEventListener("click", () => openTask(task.id, { historyMode: "push" }));
  const stateClass = task.state.replaceAll("_", "-");
  const stateIcon = addText(card, "span", `task-status-icon status-${stateClass}`, taskStateSymbol(task.state));
  stateIcon.setAttribute("aria-hidden", "true");
  stateIcon.title = formatEventType(task.state);
  addText(card, "h3", "task-card-title", task.title);
  const copy = document.createElement("button");
  copy.type = "button";
  copy.className = "btn btn-outline-secondary btn-sm button button-secondary copy-button card-copy-button";
  copy.setAttribute("aria-label", `Copy reference for task ${task.id}: ${task.title}`);
  copy.title = "Copy reference";
  copy.append(copyIcon());
  copy.addEventListener("click", () => copyTaskReference(task, copy));
  const preview = document.createElement("div");
  preview.className = "task-preview";
  preview.id = `task-preview-${task.id}`;
  preview.setAttribute("aria-hidden", "true");
  addText(preview, "p", "task-preview-description", task.description || "No description provided.");
  addText(
    preview,
    "p",
    "task-preview-metadata",
    `#${task.id} · ${formatEventType(task.state)} · Session: ${task.owner_session_id || "Unassigned"}`,
  );
  const updatePreviewPosition = () => positionTaskPreview(shell, preview);
  shell.addEventListener("pointerenter", updatePreviewPosition);
  shell.addEventListener("focusin", updatePreviewPosition);
  shell.append(card, copy, preview);
  return shell;
}

function boardRenderKey() {
  return JSON.stringify([
    state.hasLoaded,
    state.selectedProjectId,
    state.tasks.map((task) => [
      task.id,
      task.project_id,
      task.title,
      task.description,
      task.state,
      task.owner_session_id,
    ]),
  ]);
}

function renderBoard() {
  const hasProject = state.selectedProjectId !== null;
  elements.board.hidden = !hasProject;
  elements.emptyState.hidden = hasProject || !state.hasLoaded;
  const renderKey = boardRenderKey();
  if (renderKey === state.boardRenderKey) return;

  ["in_progress", "todo", "done"].forEach((status) => {
    const tasks = state.tasks.filter((task) => task.state === status);
    elements.counts[status].textContent = String(tasks.length);
    elements.lists[status].replaceChildren();
    tasks.forEach((task) => elements.lists[status].append(renderCard(task)));
  });
  state.boardRenderKey = renderKey;
}

function metadataRow(label, value) {
  const wrapper = document.createElement("div");
  addText(wrapper, "dt", "", label);
  addText(wrapper, "dd", "", value || "—");
  return wrapper;
}

function renderEvents() {
  elements.eventList.replaceChildren();
  if (!state.events.length) { addText(elements.eventList, "li", "column-empty", "No history recorded."); return; }
  state.events.forEach((event) => {
    const item = document.createElement("li");
    item.className = "list-group-item event-item";
    const top = document.createElement("div");
    top.className = "event-top";
    addText(top, "span", "event-type", formatEventType(event.event_type));
    addText(top, "time", "event-time", formatDate(event.created_at));
    item.append(top);
    const transition = event.from_state || event.to_state
      ? `${formatEventType(event.from_state) || "—"} → ${formatEventType(event.to_state) || "—"}` : "";
    if (transition) addText(item, "p", "event-detail", transition);
    if (event.message) addText(item, "p", "event-detail", event.message);
    addText(item, "p", "event-session", `Session: ${event.session_id || "Unattributed"}`);
    elements.eventList.append(item);
  });
}

function renderDialog(task) {
  elements.dialogTaskId.textContent = `Task #${task.id} · ${formatEventType(task.state)}`;
  elements.dialogTitle.textContent = task.title;
  elements.dialogDescription.textContent = task.description || "No description provided.";
  elements.dialogCopy.setAttribute("aria-label", `Copy reference for task ${task.id}: ${task.title}`);
  elements.dialogMetadata.replaceChildren(
    metadataRow("Project", `#${task.project_id}`), metadataRow("State", formatEventType(task.state)),
    metadataRow("Owner session", task.owner_session_id || "Unassigned"), metadataRow("Claimed", formatDate(task.claimed_at)),
    metadataRow("Created", formatDate(task.created_at)), metadataRow("Updated", formatDate(task.updated_at)),
  );
  renderEvents();
}

function getTaskModal() {
  if (!window.bootstrap?.Modal) throw new Error("Bootstrap modal is unavailable.");
  if (!taskModal) taskModal = window.bootstrap.Modal.getOrCreateInstance(elements.dialog);
  return taskModal;
}

function modalIsVisible() {
  return elements.dialog.classList.contains("show");
}

function showTaskModal() {
  if (modalIsHiding) {
    modalShowPending = true;
    return;
  }
  modalShowPending = false;
  getTaskModal().show();
}

function hideTaskModal() {
  if (modalIsShowing) {
    modalHidePending = true;
    return;
  }
  getTaskModal().hide();
}

function applyUserCloseRoute(wasDirectLink) {
  clearLinkNotice();
  if (wasDirectLink) writeRoute(state.selectedProjectId, null, "replace");
  else if (readRoute().taskId !== null) window.history.back();
}

function closeDialog({ historyMode = null } = {}) {
  state.openTaskId = null;
  state.events = [];
  const wasDirectLink = state.openedFromDirectLink;
  if (historyMode === "user") applyUserCloseRoute(wasDirectLink);
  state.openedFromDirectLink = false;
  if (modalIsVisible()) {
    modalCloseReason = historyMode || "programmatic";
    hideTaskModal();
  } else {
    modalCloseReason = null;
  }
}

async function openTask(taskId, { historyMode = null } = {}) {
  const task = state.tasks.find((candidate) => candidate.id === taskId);
  if (!task) return;
  if (historyMode) {
    modalReturnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    modalReturnTaskId = taskId;
    clearLinkNotice();
    writeRoute(task.project_id, task.id, historyMode);
  }
  state.openedFromDirectLink = false;
  state.openTaskId = taskId;
  state.events = [];
  renderDialog(task);
  elements.eventsStatus.textContent = "Loading history…";
  if (!modalIsVisible()) {
    modalCloseReason = null;
    showTaskModal();
  }
  try {
    const payload = await fetchJson(`${API_ROOT}/tasks/${taskId}/events`);
    if (state.openTaskId !== taskId) return;
    state.events = payload.items || [];
    elements.eventsStatus.textContent = "";
    renderEvents();
  } catch (error) {
    if (state.openTaskId !== taskId) return;
    elements.eventsStatus.textContent = "History unavailable";
    showBanner(error);
  }
}

async function resolveRoute(projects) {
  const route = readRoute();
  const notices = [];
  if (route.invalidProjectId) notices.push("The project ID in the link was invalid.");
  if (route.invalidTaskId) notices.push("The task ID in the link was invalid.");
  let linkedTask = null;
  if (route.taskId !== null) {
    try { linkedTask = await fetchJson(`${API_ROOT}/tasks/${route.taskId}`); }
    catch (error) {
      if (error.status !== 404) throw error;
      notices.push(`Task #${route.taskId} is no longer available.`);
    }
  }
  let projectId = linkedTask?.project_id ?? route.projectId;
  if (linkedTask && route.projectId !== null && route.projectId !== linkedTask.project_id) {
    notices.push(`Task #${linkedTask.id} belongs to project #${linkedTask.project_id}; the link was corrected.`);
  }
  if (projectId !== null && !projects.some((project) => project.id === projectId)) {
    notices.push(`Project #${projectId} is no longer available.`);
    projectId = null;
    linkedTask = null;
  }
  if (projectId === null) projectId = projects[0]?.id ?? null;
  return { projectId, linkedTask, notices };
}

async function refresh() {
  if (state.refreshing) { state.refreshPending = true; return; }
  state.refreshing = true;
  const routeAtStart = window.location.search;
  const previousOpenTaskId = state.openTaskId;
  const previousOpenedFromDirectLink = state.openedFromDirectLink;
  try {
    const projectPayload = await fetchJson(`${API_ROOT}/projects`);
    const projects = sortProjects(projectPayload.items || []);
    const resolved = await resolveRoute(projects);
    let tasks = [];
    if (resolved.projectId !== null) tasks = (await fetchJson(`${API_ROOT}/projects/${resolved.projectId}/tasks`)).items || [];
    let openTask = resolved.linkedTask;
    if (openTask && !tasks.some((task) => task.id === openTask.id)) {
      resolved.notices.push(`Task #${openTask.id} is no longer available.`);
      openTask = null;
    }
    let events = [];
    if (openTask) events = (await fetchJson(`${API_ROOT}/tasks/${openTask.id}/events`)).items || [];
    // A browser navigation may have happened while these requests were in flight.
    // Leave the current URL/state untouched and let the queued refresh resolve it.
    if (window.location.search !== routeAtStart) return;
    state.projects = projects;
    state.selectedProjectId = resolved.projectId;
    state.tasks = tasks;
    state.openTaskId = openTask?.id ?? null;
    state.events = events;
    state.openedFromDirectLink = Boolean(
      openTask && (previousOpenTaskId === openTask.id ? previousOpenedFromDirectLink : readRoute().taskId !== null),
    );
    state.hasLoaded = true;
    state.lastUpdated = new Date();
    renderProjects();
    renderBoard();
    if (openTask) {
      renderDialog(tasks.find((task) => task.id === openTask.id) || openTask);
      elements.eventsStatus.textContent = "";
      if (!modalIsVisible()) {
        modalCloseReason = null;
        showTaskModal();
      }
    } else closeDialog();
    writeRoute(state.selectedProjectId, state.openTaskId, "replace");
    if (resolved.notices.length) showLinkNotice(resolved.notices.join(" "));
    elements.updatedAt.textContent = `Updated ${formatDate(state.lastUpdated.toISOString())}`;
    hideBanner();
  } catch (error) {
    showBanner(error);
    renderProjects();
    renderBoard();
  } finally {
    state.refreshing = false;
    if (state.refreshPending) { state.refreshPending = false; window.queueMicrotask(refresh); }
  }
}

function selectProject(projectId, { focus = true } = {}) {
  if (!state.projects.some((project) => project.id === projectId)) return;
  state.selectedProjectId = projectId;
  clearLinkNotice();
  closeDialog();
  writeRoute(projectId, null, "push");
  renderProjects();
  if (focus) focusProject(projectId);
  refresh();
}

function focusProject(projectId) {
  const tab = elements.projectTabs.querySelector(`[data-project-id="${projectId}"]`);
  if (tab) tab.focus({ preventScroll: true });
}

elements.projectTabs.addEventListener("click", (event) => {
  const tab = event.target.closest("[role=tab]");
  if (tab) selectProject(Number(tab.dataset.projectId));
});
elements.projectTabs.addEventListener("keydown", (event) => {
  const tabs = [...elements.projectTabs.querySelectorAll("[role=tab]")];
  const currentIndex = tabs.indexOf(event.target);
  if (currentIndex < 0 || !tabs.length) return;
  let nextIndex = null;
  if (event.key === "ArrowRight") nextIndex = (currentIndex + 1) % tabs.length;
  if (event.key === "ArrowLeft") nextIndex = (currentIndex - 1 + tabs.length) % tabs.length;
  if (event.key === "Home") nextIndex = 0;
  if (event.key === "End") nextIndex = tabs.length - 1;
  if (nextIndex === null) return;
  event.preventDefault();
  const nextProjectId = Number(tabs[nextIndex].dataset.projectId);
  selectProject(nextProjectId);
});
elements.retryButton.addEventListener("click", refresh);
elements.dialogCopy.addEventListener("click", () => {
  const task = state.tasks.find((candidate) => candidate.id === state.openTaskId);
  if (task) copyTaskReference(task, elements.dialogCopy);
});
elements.dialogClose.addEventListener("click", () => closeDialog({ historyMode: "user" }));
elements.dialog.addEventListener("click", (event) => { if (event.target === elements.dialog) closeDialog({ historyMode: "user" }); });
elements.dialog.addEventListener("show.bs.modal", () => {
  modalIsShowing = true;
});
elements.dialog.addEventListener("shown.bs.modal", () => {
  modalIsShowing = false;
  if (modalHidePending) {
    modalHidePending = false;
    hideTaskModal();
  }
});
elements.dialog.addEventListener("hide.bs.modal", () => {
  modalIsHiding = true;
  if (modalCloseReason === null && state.openTaskId !== null) {
    const wasDirectLink = state.openedFromDirectLink;
    state.openTaskId = null;
    state.events = [];
    state.openedFromDirectLink = false;
    applyUserCloseRoute(wasDirectLink);
  }
  modalCloseReason = null;
});
elements.dialog.addEventListener("hidden.bs.modal", () => {
  modalIsHiding = false;
  modalCloseReason = null;
  const focusTarget = modalReturnFocus;
  const focusTaskId = modalReturnTaskId;
  modalReturnFocus = null;
  modalReturnTaskId = null;
  if (focusTarget?.isConnected) focusTarget.focus();
  else if (focusTaskId !== null) document.querySelector(`[data-task-id="${focusTaskId}"]`)?.focus();
  if (modalShowPending && state.openTaskId !== null) showTaskModal();
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || !modalIsVisible()) return;
  event.preventDefault();
  event.stopPropagation();
  closeDialog({ historyMode: "user" });
}, true);
window.addEventListener("popstate", () => { clearLinkNotice(); if (readRoute().taskId === null) closeDialog(); refresh(); });
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
window.setInterval(() => { if (!document.hidden) refresh(); }, REFRESH_INTERVAL_MS);

refresh();
