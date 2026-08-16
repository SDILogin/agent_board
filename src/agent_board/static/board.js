const API_ROOT = "/api/agent_board";
const REFRESH_INTERVAL_MS = 5000;

const elements = {
  board: document.querySelector("#board"),
  emptyState: document.querySelector("#empty-state"),
  projectSelect: document.querySelector("#project-select"),
  refreshButton: document.querySelector("#refresh-button"),
  retryButton: document.querySelector("#retry-button"),
  statusBanner: document.querySelector("#status-banner"),
  statusMessage: document.querySelector("#status-message"),
  updatedAt: document.querySelector("#updated-at"),
  dialog: document.querySelector("#task-dialog"),
  dialogClose: document.querySelector("#dialog-close"),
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
  hasLoaded: false,
  lastUpdated: null,
};

function apiError(message) {
  const error = new Error(message);
  error.isApiError = true;
  return error;
}

async function fetchJson(path) {
  let response;
  try {
    response = await fetch(path, {
      headers: { Accept: "application/json" },
      cache: "no-store",
    });
  } catch (_error) {
    throw apiError("The Agent Board API is unavailable.");
  }

  let payload;
  try {
    payload = await response.json();
  } catch (_error) {
    throw apiError("The Agent Board API returned an invalid response.");
  }
  if (!response.ok) {
    throw apiError(payload?.error?.message || `Request failed (${response.status}).`);
  }
  return payload;
}

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function formatEventType(value) {
  return value ? value.replaceAll("_", " ") : "";
}

function showBanner(error) {
  elements.statusMessage.textContent = error.message;
  elements.statusBanner.hidden = false;
}

function hideBanner() {
  elements.statusBanner.hidden = true;
}

function renderProjects() {
  elements.projectSelect.replaceChildren();
  state.projects.forEach((project) => {
    const option = document.createElement("option");
    option.value = String(project.id);
    option.textContent = `${project.name} (#${project.id})`;
    option.selected = project.id === state.selectedProjectId;
    elements.projectSelect.append(option);
  });
  elements.projectSelect.disabled = state.projects.length === 0;
}

function addText(parent, tagName, className, text) {
  const element = document.createElement(tagName);
  if (className) element.className = className;
  element.textContent = text;
  parent.append(element);
  return element;
}

function renderCard(task) {
  const card = document.createElement("button");
  card.type = "button";
  card.className = "task-card";
  card.dataset.taskId = String(task.id);
  card.setAttribute("aria-label", `View task ${task.id}: ${task.title}`);
  card.addEventListener("click", () => openTask(task.id));

  const top = document.createElement("div");
  top.className = "task-card-top";
  addText(top, "span", "task-id", `#${task.id}`);
  addText(top, "span", `task-state state-${task.state}`, formatEventType(task.state));
  card.append(top);
  addText(card, "h3", "", task.title);
  const description = task.description || "No description provided.";
  addText(card, "p", "task-description", description.length > 140 ? `${description.slice(0, 137)}…` : description);
  const owner = document.createElement("p");
  owner.className = "task-owner";
  owner.append(document.createTextNode("Session: "));
  const ownerValue = document.createElement("strong");
  ownerValue.textContent = task.owner_session_id || "Unassigned";
  owner.append(ownerValue);
  card.append(owner);
  return card;
}

function renderBoard() {
  const hasProject = state.selectedProjectId !== null;
  elements.board.hidden = !hasProject;
  elements.emptyState.hidden = hasProject || !state.hasLoaded;
  ["todo", "in_progress", "done"].forEach((status) => {
    const tasks = state.tasks.filter((task) => task.state === status);
    elements.counts[status].textContent = String(tasks.length);
    elements.lists[status].replaceChildren();
    if (tasks.length === 0) {
      addText(elements.lists[status], "p", "column-empty", "No tasks in this column.");
    } else {
      tasks.forEach((task) => elements.lists[status].append(renderCard(task)));
    }
  });
}

function metadataRow(label, value) {
  const wrapper = document.createElement("div");
  addText(wrapper, "dt", "", label);
  addText(wrapper, "dd", "", value || "—");
  return wrapper;
}

function renderDialog(task) {
  elements.dialogTaskId.textContent = `Task #${task.id} · ${formatEventType(task.state)}`;
  elements.dialogTitle.textContent = task.title;
  elements.dialogDescription.textContent = task.description || "No description provided.";
  elements.dialogMetadata.replaceChildren(
    metadataRow("State", formatEventType(task.state)),
    metadataRow("Owner session", task.owner_session_id || "Unassigned"),
    metadataRow("Claimed", formatDate(task.claimed_at)),
    metadataRow("Created", formatDate(task.created_at)),
    metadataRow("Updated", formatDate(task.updated_at)),
  );
  renderEvents();
}

function renderEvents() {
  elements.eventList.replaceChildren();
  if (state.events.length === 0) {
    addText(elements.eventList, "li", "column-empty", "No history recorded.");
    return;
  }
  state.events.forEach((event) => {
    const item = document.createElement("li");
    item.className = "event-item";
    const top = document.createElement("div");
    top.className = "event-top";
    addText(top, "span", "event-type", formatEventType(event.event_type));
    addText(top, "time", "event-time", formatDate(event.created_at));
    item.append(top);
    const transition = event.from_state || event.to_state
      ? `${formatEventType(event.from_state) || "—"} → ${formatEventType(event.to_state) || "—"}`
      : "";
    if (transition) addText(item, "p", "event-detail", transition);
    if (event.message) addText(item, "p", "event-detail", event.message);
    addText(item, "p", "event-session", `Session: ${event.session_id || "Unattributed"}`);
    elements.eventList.append(item);
  });
}

function closeDialog() {
  state.openTaskId = null;
  state.events = [];
  if (elements.dialog.open) elements.dialog.close();
}

async function openTask(taskId) {
  const task = state.tasks.find((candidate) => candidate.id === taskId);
  if (!task) return;
  state.openTaskId = taskId;
  state.events = [];
  renderDialog(task);
  elements.eventsStatus.textContent = "Loading history…";
  if (!elements.dialog.open) elements.dialog.showModal();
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

function selectProject(projects) {
  const stillExists = projects.some((project) => project.id === state.selectedProjectId);
  return stillExists ? state.selectedProjectId : (projects[0]?.id ?? null);
}

async function refresh() {
  if (state.refreshing) return;
  state.refreshing = true;
  elements.refreshButton.disabled = true;
  elements.refreshButton.textContent = "Refreshing…";
  try {
    const projectPayload = await fetchJson(`${API_ROOT}/projects`);
    const projects = projectPayload.items || [];
    const selectedProjectId = selectProject(projects);
    let tasks = [];
    if (selectedProjectId !== null) {
      const taskPayload = await fetchJson(`${API_ROOT}/projects/${selectedProjectId}/tasks`);
      tasks = taskPayload.items || [];
    }

    let events = state.events;
    if (state.openTaskId !== null) {
      const openTaskStillExists = tasks.some((task) => task.id === state.openTaskId);
      if (!openTaskStillExists) {
        closeDialog();
        events = [];
      } else {
        const eventPayload = await fetchJson(`${API_ROOT}/tasks/${state.openTaskId}/events`);
        events = eventPayload.items || [];
      }
    }

    state.projects = projects;
    state.selectedProjectId = selectedProjectId;
    state.tasks = tasks;
    state.events = events;
    state.hasLoaded = true;
    state.lastUpdated = new Date();
    renderProjects();
    renderBoard();
    if (state.openTaskId !== null) {
      const openTask = tasks.find((task) => task.id === state.openTaskId);
      if (openTask) renderDialog(openTask);
    }
    elements.updatedAt.textContent = `Updated ${formatDate(state.lastUpdated.toISOString())}`;
    hideBanner();
  } catch (error) {
    showBanner(error);
    renderProjects();
    renderBoard();
  } finally {
    state.refreshing = false;
    elements.refreshButton.disabled = false;
    elements.refreshButton.textContent = "Refresh";
  }
}

elements.projectSelect.addEventListener("change", () => {
  state.selectedProjectId = Number(elements.projectSelect.value);
  closeDialog();
  refresh();
});
elements.refreshButton.addEventListener("click", refresh);
elements.retryButton.addEventListener("click", refresh);
elements.dialogClose.addEventListener("click", closeDialog);
elements.dialog.addEventListener("cancel", (event) => {
  event.preventDefault();
  closeDialog();
});
elements.dialog.addEventListener("click", (event) => {
  if (event.target === elements.dialog) closeDialog();
});
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh();
});
setInterval(() => {
  if (!document.hidden) refresh();
}, REFRESH_INTERVAL_MS);

refresh();
