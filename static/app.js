const $ = (selector) => document.querySelector(selector);

const state = {
  user: null,
  documents: [],
  conversationId: null,
  activeView: 'chat',
  busy: false,
  lastFocus: null,
  referenceMode: 'recent',
};
const initialSuggestions = $('.suggestions').cloneNode(true);
const categoryNames = {
  specification: 'Specification',
  contract: 'Contract',
  manual: 'Manual',
  circular: 'Circular',
  minutes: 'Meeting minutes',
  other: 'Other',
};
const roleNames = { admin: 'Administrator', engineer: 'Engineer', head_office: 'Head office' };

function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.classList.add('icon');
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', `#icon-${name}`);
  svg.append(use);
  return svg;
}

async function api(url, options = {}) {
  const response = await fetch(url, { credentials: 'same-origin', ...options });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === 'string' ? error.detail : `Request failed (${response.status})`);
  }
  return response.json();
}

function formatDate(value) {
  if (!value) return '—';
  const parsed = new Date(value.length === 10 ? `${value}T00:00:00Z` : `${value.replace(' ', 'T')}Z`);
  if (Number.isNaN(parsed.getTime())) return value;
  return new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(parsed);
}

function setUser(account) {
  state.user = account;
  $('#login').classList.add('hidden');
  $('#workspace').classList.remove('hidden');
  $('#who').textContent = account.username;
  $('#role').textContent = account.packages.join(', ') || roleNames[account.role] || account.role;
  $('#top-user').textContent = roleNames[account.role] || account.role;
  $('#initials').textContent = account.username[0].toUpperCase();
  document.querySelectorAll('.admin-only').forEach((item) => item.classList.toggle('hidden', account.role !== 'admin'));
  showView('chat');
  loadDocuments();
}

function showView(name) {
  if ((name === 'upload' || name === 'feedback') && state.user?.role !== 'admin') return;
  state.activeView = name;
  document.querySelectorAll('.view').forEach((view) => view.classList.toggle('hidden', view.id !== `${name}-view`));
  document.querySelectorAll('.nav').forEach((button) => {
    const active = button.dataset.view === name;
    button.classList.toggle('active', active);
    if (active) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  });
  $('#view-name').textContent = {
    chat: 'Ask documents', library: 'Document library', upload: 'Upload & index', feedback: 'Feedback',
  }[name];
  if (name === 'library' || name === 'upload') loadDocuments();
  if (name === 'upload') loadUsers();
  if (name === 'feedback') loadFeedback();
  window.scrollTo({ top: 0, behavior: 'auto' });
}

$('#login-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const button = $('#login-form button[type="submit"]');
  button.disabled = true;
  $('#login-error').textContent = '';
  try {
    const account = await api('/api/login', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: $('#username').value.trim(), password: $('#password').value }),
    });
    setUser(account);
  } catch (error) {
    $('#login-error').textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

document.querySelectorAll('[data-user]').forEach((button) => button.addEventListener('click', () => {
  $('#username').value = button.dataset.user;
  $('#password').value = 'Demo123!';
  $('#login-form').requestSubmit();
}));
document.querySelectorAll('.nav').forEach((button) => button.addEventListener('click', () => showView(button.dataset.view)));
$('#logout').addEventListener('click', async () => {
  try { await api('/api/logout', { method: 'POST' }); location.reload(); }
  catch (error) { $('#logout').title = error.message; }
});
$('#new-chat').addEventListener('click', () => {
  state.conversationId = null;
  $('#conversation').replaceChildren(initialSuggestions.cloneNode(true));
  state.referenceMode = 'recent';
  renderRecentDocuments();
  $('#question').focus();
});
$('#as-on').addEventListener('change', () => {
  state.referenceMode = 'recent';
  renderRecentDocuments();
});
$('#reference-library').addEventListener('click', () => showView('library'));
$('#conversation').addEventListener('click', (event) => {
  const prompt = event.target.closest('[data-question]');
  if (!prompt) return;
  $('#question').value = prompt.dataset.question;
  $('#ask-form').requestSubmit();
});

function createMessage(sender, text = '') {
  const message = document.createElement('article');
  message.className = `message ${sender === 'You' ? 'user' : 'assistant'}`;
  const heading = document.createElement('div');
  heading.className = 'sender';
  heading.textContent = sender;
  const body = document.createElement('div');
  body.className = 'body';
  body.textContent = text;
  message.append(heading, body);
  $('#conversation').append(message);
  return { message, body };
}

function renderCitations(body, text, sources, usedIds) {
  body.replaceChildren();
  const pattern = /\[([^\[\]]+), page (\d+)\]/g;
  let position = 0;
  for (const match of text.matchAll(pattern)) {
    body.append(document.createTextNode(text.slice(position, match.index)));
    const source = sources.find((item) => usedIds.includes(item.id) && item.title === match[1] && item.page === Number(match[2]));
    if (source) {
      const link = document.createElement('button');
      link.type = 'button';
      link.className = 'inline-citation';
      link.textContent = match[0];
      link.setAttribute('aria-label', `Open ${source.title} at page ${source.page}`);
      link.addEventListener('click', () => openPassage(source.id));
      body.append(link);
    } else {
      body.append(document.createTextNode(match[0]));
    }
    position = match.index + match[0].length;
  }
  body.append(document.createTextNode(text.slice(position)));
}

function addFeedback(message, messageId) {
  const container = document.createElement('div');
  container.className = 'rating';
  const label = document.createElement('span');
  label.className = 'rating-label';
  label.textContent = 'Was this helpful?';
  container.append(label);

  const submit = async (rating, comment = '') => {
    try {
      await api('/api/feedback', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message_id: messageId, rating, comment }),
      });
      container.replaceChildren(document.createTextNode('Thanks for your feedback.'));
    } catch (error) {
      const notice = document.createElement('span');
      notice.className = 'feedback-error';
      notice.textContent = error.message;
      container.append(notice);
    }
  };

  const helpful = document.createElement('button');
  helpful.type = 'button';
  helpful.className = 'rating-button';
  helpful.textContent = 'Yes';
  helpful.setAttribute('aria-label', 'This answer was helpful');
  helpful.addEventListener('click', () => submit(1));
  const unhelpful = document.createElement('button');
  unhelpful.type = 'button';
  unhelpful.className = 'rating-button';
  unhelpful.textContent = 'No';
  unhelpful.setAttribute('aria-label', 'This answer was not helpful');
  unhelpful.addEventListener('click', () => {
    if (message.querySelector('.feedback-entry')) return;
    const form = document.createElement('form');
    form.className = 'feedback-entry';
    const field = document.createElement('textarea');
    field.placeholder = 'What could be improved? (optional)';
    field.setAttribute('aria-label', 'Feedback comment');
    field.maxLength = 500;
    const save = document.createElement('button');
    save.type = 'submit'; save.className = 'button button-secondary'; save.textContent = 'Send feedback';
    const cancel = document.createElement('button');
    cancel.type = 'button'; cancel.className = 'button button-quiet'; cancel.textContent = 'Cancel';
    cancel.addEventListener('click', () => form.remove());
    form.addEventListener('submit', async (event) => { event.preventDefault(); await submit(-1, field.value); form.remove(); });
    form.append(field, save, cancel);
    message.append(form);
    field.focus();
  });
  container.append(helpful, unhelpful);
  message.append(container);
}

function addSources(message, sources, usedIds, messageId, model) {
  const displayed = usedIds.length ? sources.filter((source) => usedIds.includes(source.id)) : sources.slice(0, 5);
  if (displayed.length) {
    const list = document.createElement('div');
    list.className = 'source-list';
    const label = document.createElement('span');
    label.className = 'source-label';
    label.textContent = usedIds.length ? 'Sources' : 'Closest passages';
    list.append(label);
    displayed.forEach((source) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.classList.toggle('used', usedIds.includes(source.id));
      button.textContent = `${source.title} · p. ${source.page}`;
      button.addEventListener('click', () => openPassage(source.id));
      list.append(button);
    });
    message.append(list);
  }
  const note = document.createElement('div');
  note.className = 'model-note';
  note.textContent = model.startsWith('extractive fallback') ? 'Source-only fallback' : `Evidence selected by ${model}`;
  message.append(note);
  addFeedback(message, messageId);
}

$('#ask-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const question = $('#question').value.trim();
  if (!question || state.busy) return;
  state.busy = true;
  $('.send-button').disabled = true;
  $('.suggestions')?.remove();
  createMessage('You', question);
  $('#question').value = '';
  $('#reference-title').textContent = 'Checking sources';
  $('#reference-content').replaceChildren(referenceEmpty('Searching your available documents…'));
  const { message, body } = createMessage('Roadwise', 'Searching your available documents…');
  message.classList.add('is-loading');
  let sources = [], usedIds = [], messageId = null, answerText = '', model = 'extractive fallback';
  try {
    const response = await fetch('/api/chat/stream', {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, conversation_id: state.conversationId, as_on: $('#as-on').value || null }),
    });
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(typeof error.detail === 'string' ? error.detail : 'Search failed');
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split('\n\n');
      buffer = events.pop();
      for (const line of events) {
        if (!line.startsWith('data: ')) continue;
        const item = JSON.parse(line.slice(6));
        if (item.type === 'status') body.textContent = item.text;
        if (item.type === 'sources') {
          sources = item.sources; usedIds = item.used_ids;
          renderReferenceSources(sources, usedIds);
        }
        if (item.type === 'delta') {
          answerText += item.text;
          message.classList.remove('is-loading');
          renderCitations(body, answerText, sources, usedIds);
        }
        if (item.type === 'done') {
          state.conversationId = item.conversation_id;
          messageId = item.message_id;
          model = item.model || model;
        }
      }
    }
    if (messageId) addSources(message, sources, usedIds, messageId, model);
  } catch (error) {
    message.classList.remove('is-loading');
    body.textContent = `Unable to answer: ${error.message}`;
    state.referenceMode = 'recent';
    renderRecentDocuments();
  } finally {
    state.busy = false;
    $('.send-button').disabled = false;
    $('#question').focus();
    message.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
});

function tableMessage(tbody, text, retry, actionLabel = 'Try again') {
  const row = document.createElement('tr');
  const cell = document.createElement('td');
  cell.colSpan = 7;
  cell.className = 'table-message';
  cell.textContent = text;
  if (retry) {
    const line = document.createElement('div');
    const button = document.createElement('button');
    button.type = 'button'; button.className = 'button button-secondary'; button.textContent = actionLabel;
    button.addEventListener('click', retry);
    line.append(button); cell.append(line);
  }
  row.append(cell);
  tbody.replaceChildren(row);
}

function documentRow(doc) {
  const row = document.createElement('tr');
  row.className = 'doc-row';
  const columns = [
    ['Document name', doc.title],
    ['Category', categoryNames[doc.kind] || doc.kind],
    ['Scope', doc.package === 'all' ? 'All packages' : doc.package],
    ['Effective date', formatDate(doc.effective_date)],
    ['Version', `v${doc.version}`],
  ];
  columns.forEach(([label, value], index) => {
    const cell = document.createElement('td');
    cell.dataset.label = label;
    if (index === 0) {
      cell.className = 'name-cell';
      const name = document.createElement('span');
      name.className = 'doc-name';
      name.append(icon('files'), document.createElement('span'));
      name.lastChild.textContent = value;
      cell.append(name);
    } else cell.textContent = value;
    row.append(cell);
  });
  const statusCell = document.createElement('td');
  statusCell.className = 'status-cell'; statusCell.dataset.label = 'Status';
  const status = document.createElement('span');
  status.className = `status ${doc.status}`;
  const dot = document.createElement('span'); dot.className = 'status-dot'; dot.setAttribute('aria-hidden', 'true');
  const text = document.createElement('span'); text.textContent = doc.status[0].toUpperCase() + doc.status.slice(1);
  status.append(dot, text); statusCell.append(status);
  if (doc.error) {
    const reason = document.createElement('span');
    reason.className = 'status-reason'; reason.textContent = doc.error;
    statusCell.append(reason);
  }
  row.append(statusCell);
  const action = document.createElement('td');
  action.className = 'action-cell'; action.dataset.label = 'Action';
  if (doc.status === 'ready') {
    const link = document.createElement('a');
    link.className = 'table-action'; link.href = `/api/documents/${doc.id}/pdf`;
    link.target = '_blank'; link.rel = 'noopener'; link.textContent = 'Open';
    link.setAttribute('aria-label', `Open ${doc.title} PDF`);
    link.append(icon('external')); action.append(link);
  }
  row.append(action);
  return row;
}

function populateCategoryFilter() {
  const select = $('#doc-category');
  const previous = select.value;
  const categories = [...new Set(state.documents.map((doc) => doc.kind))].sort((a, b) =>
    (categoryNames[a] || a).localeCompare(categoryNames[b] || b));
  select.replaceChildren(new Option('All categories', 'all'));
  categories.forEach((category) => select.add(new Option(categoryNames[category] || category, category)));
  select.value = categories.includes(previous) ? previous : 'all';
}

function referenceEmpty(text) {
  const paragraph = document.createElement('p');
  paragraph.className = 'reference-empty';
  paragraph.textContent = text;
  return paragraph;
}

function renderRecentDocuments() {
  state.referenceMode = 'recent';
  $('#reference-title').textContent = 'Recent documents';
  const date = $('#as-on').value || new Date().toISOString().slice(0, 10);
  const docs = state.documents.filter((doc) => doc.status === 'ready' && doc.effective_date <= date)
    .sort((a, b) => b.effective_date.localeCompare(a.effective_date) || a.title.localeCompare(b.title))
    .slice(0, 10);
  if (!docs.length) {
    $('#reference-content').replaceChildren(referenceEmpty(state.documents.length ?
      'No accessible documents were effective on this date.' : 'No documents available to this account.'));
    return;
  }
  const rows = docs.map((doc) => {
    const link = document.createElement('a');
    link.className = 'reference-row';
    link.href = `/api/documents/${doc.id}/pdf`; link.target = '_blank'; link.rel = 'noopener';
    link.setAttribute('aria-label', `Open ${doc.title} PDF`);
    const name = document.createElement('span'); name.className = 'reference-name'; name.textContent = doc.title;
    const meta = document.createElement('span'); meta.className = 'reference-meta';
    meta.textContent = `${categoryNames[doc.kind] || doc.kind} · ${formatDate(doc.effective_date)}`;
    link.append(name, meta);
    return link;
  });
  $('#reference-content').replaceChildren(...rows);
}

function renderReferenceSources(sources, usedIds) {
  state.referenceMode = 'sources';
  $('#reference-title').textContent = usedIds.length ? 'Sources in this answer' : 'Closest passages';
  const shown = usedIds.length ? sources.filter((source) => usedIds.includes(source.id)) : sources.slice(0, 5);
  if (!shown.length) {
    $('#reference-content').replaceChildren(referenceEmpty('No matching passages in your available documents.'));
    return;
  }
  const rows = shown.map((source) => {
    const button = document.createElement('button');
    button.type = 'button'; button.className = 'reference-row';
    button.setAttribute('aria-label', `Open ${source.title} at page ${source.page}`);
    const name = document.createElement('span'); name.className = 'reference-name'; name.textContent = source.title;
    const meta = document.createElement('span'); meta.className = 'reference-meta'; meta.textContent = `Page ${source.page}`;
    const excerpt = document.createElement('span'); excerpt.className = 'reference-excerpt';
    excerpt.textContent = source.text.replace(/\s+/g, ' ').trim();
    button.append(name, meta, excerpt);
    button.addEventListener('click', () => openPassage(source.id));
    return button;
  });
  $('#reference-content').replaceChildren(...rows);
}

function renderLibrary() {
  const query = $('#doc-search').value.trim().toLocaleLowerCase();
  const category = $('#doc-category').value;
  const sort = $('#doc-sort').value;
  const docs = state.documents.filter((doc) =>
    (category === 'all' || doc.kind === category) &&
    (!query || doc.title.toLocaleLowerCase().includes(query) || doc.logical_id.toLocaleLowerCase().includes(query)));
  docs.sort((a, b) => {
    if (sort === 'title-asc') return a.title.localeCompare(b.title);
    if (sort === 'title-desc') return b.title.localeCompare(a.title);
    const order = a.effective_date.localeCompare(b.effective_date);
    return (sort === 'effective-asc' ? order : -order) || a.title.localeCompare(b.title);
  });
  $('#doc-count').textContent = docs.length === state.documents.length ?
    `${docs.length} ${docs.length === 1 ? 'document' : 'documents'}` : `${docs.length} of ${state.documents.length} documents`;
  if (docs.length) $('#docs-list').replaceChildren(...docs.map(documentRow));
  else tableMessage($('#docs-list'), state.documents.length ? 'No documents match your search or category.' : 'No documents available to this account.',
    state.documents.length ? () => { $('#doc-search').value = ''; $('#doc-category').value = 'all'; renderLibrary(); } : null, 'Clear filters');
}

function renderQueue() {
  const docs = [...state.documents].sort((a, b) => b.id - a.id);
  if (docs.length) $('#upload-list').replaceChildren(...docs.map(documentRow));
  else tableMessage($('#upload-list'), 'No documents have been uploaded.');
}

async function loadDocuments() {
  try {
    state.documents = await api('/api/documents');
    populateCategoryFilter();
    renderLibrary();
    renderQueue();
    if (state.referenceMode === 'recent') renderRecentDocuments();
  } catch (error) {
    tableMessage($('#docs-list'), `Could not load documents: ${error.message}`, loadDocuments);
    tableMessage($('#upload-list'), `Could not load documents: ${error.message}`, loadDocuments);
    if (state.referenceMode === 'recent') $('#reference-content').replaceChildren(referenceEmpty(`Could not load documents: ${error.message}`));
  }
}
$('#doc-search').addEventListener('input', renderLibrary);
$('#doc-category').addEventListener('change', renderLibrary);
$('#doc-sort').addEventListener('change', renderLibrary);
$('#refresh-docs').addEventListener('click', loadDocuments);
setInterval(() => {
  if (state.activeView === 'upload' && state.documents.some((doc) => ['queued', 'processing'].includes(doc.status))) loadDocuments();
}, 5000);

async function loadUsers() {
  const list = $('#users-list');
  try {
    const users = await api('/api/users');
    const engineers = users.filter((item) => item.role === 'engineer');
    list.replaceChildren();
    engineers.forEach((engineer) => {
      const row = document.createElement('div'); row.className = 'user-row';
      const name = document.createElement('span'); name.className = 'user-row-name'; name.textContent = engineer.username;
      const input = document.createElement('input'); input.className = 'user-row-input';
      input.value = engineer.packages.join(', '); input.setAttribute('aria-label', `Packages for ${engineer.username}`);
      const button = document.createElement('button'); button.type = 'button';
      button.className = 'button button-secondary'; button.textContent = 'Save';
      button.addEventListener('click', async () => {
        button.disabled = true;
        try {
          const packages = input.value.split(',').map((value) => value.trim()).filter(Boolean);
          const result = await api(`/api/users/${engineer.id}/packages`, {
            method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ packages }),
          });
          input.value = result.packages.join(', '); button.textContent = 'Saved';
          setTimeout(() => { button.textContent = 'Save'; }, 1700);
        } catch (error) { button.textContent = error.message; }
        finally { button.disabled = false; }
      });
      row.append(name, input, button); list.append(row);
    });
    if (!engineers.length) list.textContent = 'No engineers are configured.';
  } catch (error) { list.textContent = `Could not load engineers: ${error.message}`; }
}

function updateCircularFields() {
  const circular = $('#document-type').value === 'circular';
  document.querySelectorAll('.circular-field').forEach((field) => field.classList.toggle('hidden', !circular));
  $('#amends-id').required = circular;
  $('#amends-clause').required = circular;
}
$('#document-type').addEventListener('change', updateCircularFields);
$('#upload-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const notice = $('#upload-status');
  button.disabled = true; notice.classList.remove('is-error'); notice.textContent = 'Uploading and queuing document…';
  try {
    const result = await api('/api/documents', { method: 'POST', body: new FormData(form) });
    notice.textContent = `Version ${result.version} queued. Indexing status appears below.`;
    form.reset(); updateCircularFields(); await loadDocuments();
  } catch (error) {
    notice.textContent = error.message; notice.classList.add('is-error');
  } finally { button.disabled = false; }
});

async function loadFeedback() {
  const list = $('#feedback-list');
  try {
    const items = await api('/api/feedback');
    if (!items.length) {
      const row = document.createElement('tr'); const cell = document.createElement('td');
      cell.colSpan = 5; cell.className = 'table-message'; cell.textContent = 'No feedback has been submitted yet.';
      row.append(cell); list.replaceChildren(row); return;
    }
    list.replaceChildren(...items.map((item) => {
      const row = document.createElement('tr');
      [item.rating === 1 ? 'Helpful' : 'Not helpful', item.username, item.comment || '—',
        item.answer.length > 170 ? `${item.answer.slice(0, 170)}…` : item.answer, formatDate(item.created_at)]
        .forEach((text, index) => {
          const cell = document.createElement('td'); cell.textContent = text;
          if (index === 2) cell.className = 'comment-cell';
          if (index === 3) cell.className = 'answer-cell';
          row.append(cell);
        });
      return row;
    }));
  } catch (error) {
    const row = document.createElement('tr'); const cell = document.createElement('td');
    cell.colSpan = 5; cell.className = 'table-message'; cell.textContent = `Could not load feedback: ${error.message}`;
    row.append(cell); list.replaceChildren(row);
  }
}

async function openPassage(id) {
  try {
    const source = await api(`/api/passages/${id}`);
    state.lastFocus = document.activeElement;
    $('#viewer-error').classList.add('hidden');
    $('.viewer-body').classList.remove('hidden');
    $('#viewer-title').textContent = `${source.title} · page ${source.page}`;
    $('#viewer-sub').textContent = source.is_table ? 'Table source' : 'Document source';
    $('#passage-text').textContent = source.text;
    $('#page-image').src = `/api/documents/${source.document_id}/page/${source.page}/image`;
    $('#original-pdf').href = `/api/documents/${source.document_id}/pdf#page=${source.page}`;
    const layer = $('#highlights'); layer.replaceChildren();
    source.boxes.forEach(([x, y, width, height]) => {
      const highlight = document.createElement('span'); highlight.className = 'highlight';
      Object.assign(highlight.style, { left: `${x * 100}%`, top: `${y * 100}%`, width: `${width * 100}%`, height: `${height * 100}%` });
      layer.append(highlight);
    });
    $('#viewer').classList.remove('hidden');
    document.body.classList.add('dialog-open');
    $('#workspace').inert = true;
    $('#close-viewer').focus();
  } catch (error) {
    state.lastFocus = document.activeElement;
    $('#viewer-title').textContent = 'Passage unavailable';
    $('#viewer-sub').textContent = 'Document source';
    $('#viewer-error').textContent = `Could not open the cited passage: ${error.message}`;
    $('#viewer-error').classList.remove('hidden');
    $('.viewer-body').classList.add('hidden');
    $('#viewer').classList.remove('hidden');
    document.body.classList.add('dialog-open');
    $('#workspace').inert = true;
    $('#close-viewer').focus();
  }
}
function closeViewer() {
  $('#viewer').classList.add('hidden');
  document.body.classList.remove('dialog-open');
  $('#workspace').inert = false;
  state.lastFocus?.focus();
}
$('#close-viewer').addEventListener('click', closeViewer);
document.addEventListener('keydown', (event) => {
  if ($('#viewer').classList.contains('hidden')) return;
  if (event.key === 'Escape') closeViewer();
  if (event.key === 'Tab') {
    const focusable = [...$('#viewer').querySelectorAll('button, a[href]')].filter((item) => item.getClientRects().length);
    if (!focusable.length) return;
    if (event.shiftKey && document.activeElement === focusable[0]) {
      event.preventDefault(); focusable.at(-1).focus();
    } else if (!event.shiftKey && document.activeElement === focusable.at(-1)) {
      event.preventDefault(); focusable[0].focus();
    }
  }
});

api('/api/me').then(setUser).catch(() => {});
