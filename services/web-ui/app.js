{
const $ = (s) => document.querySelector(s);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const STAGES = [
  ['NEW', 'Nouvelle'], ['QUALIFIED', 'Qualifiée'], ['PROPOSAL', 'Proposition'],
  ['NEGOTIATION', 'Négociation'], ['WON', 'Gagnée'], ['LOST', 'Perdue'],
];
const STAGE_LABEL = Object.fromEntries(STAGES);
const NEXT = { NEW: 'QUALIFIED', QUALIFIED: 'PROPOSAL', PROPOSAL: 'NEGOTIATION', NEGOTIATION: 'WON' };
const KIND = { CALL: 'Appel', MEETING: 'Rendez-vous', EMAIL: 'E-mail', TASK: 'Tâche' };
// « Appel · Appel de bienvenue » : on n'affiche le type que s'il n'est pas déjà dans l'objet.
const what = (a) => { const k = KIND[a.kind] || a.kind; return a.subject.toLowerCase().startsWith(k.toLowerCase()) ? esc(a.subject) : `${esc(k)} · ${esc(a.subject)}`; };
const STATUS = { ISSUED: 'Émise', PAID: 'Payée', CANCELLED: 'Annulée' };

const tnd = (v) => Number(v || 0).toLocaleString('fr-FR', { minimumFractionDigits: 3, maximumFractionDigits: 3 }) + ' TND';
const day = (iso) => new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });
const dayTime = (iso) => new Date(iso).toLocaleString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

// --- Accès à l'API (même origine : /api passe par Istio puis la passerelle) ---
let token = sessionStorage.getItem('crm-token');

async function api(path, opts = {}) {
  const res = await fetch('/api' + path, {
    ...opts,
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: 'Bearer ' + token } : {}) },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (res.status === 401 && !path.startsWith('/auth')) { logout(); throw new Error('Session expirée. Reconnectez-vous.'); }
  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) {
    const fields = data && data.fields ? Object.values(data.fields).join(' · ') : '';
    throw new Error((data && (data.message || data.detail)) ? `${data.message || 'Requête refusée'}${fields ? ' : ' + fields : ''}` : `Erreur ${res.status}`);
  }
  return data;
}

function showError(el, err) { el.textContent = err ? err.message : ''; el.hidden = !err; }

// --- Connexion ---
$('#login-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const r = await api('/auth/login', { method: 'POST', body: { username: $('#login-user').value, password: $('#login-pass').value } });
    token = r.accessToken;
    sessionStorage.setItem('crm-token', token);
    showError($('#login-error'), null);
    start();
  } catch (err) { showError($('#login-error'), err); }
});

function logout() {
  token = null;
  sessionStorage.removeItem('crm-token');
  $('#app').hidden = true;
  $('#login').hidden = false;
}
$('#logout').addEventListener('click', logout);

// --- Navigation ---
const views = { tableau: loadDashboard, clients: loadCustomers, affaires: loadDeals, factures: loadInvoices, activites: loadActivities };

function route() {
  const v = (location.hash || '#tableau').slice(1);
  const view = views[v] ? v : 'tableau';
  document.querySelectorAll('[data-page]').forEach((s) => { s.hidden = s.dataset.page !== view; });
  document.querySelectorAll('#tabs a').forEach((a) => {
    if (a.dataset.view === view) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  views[view]().catch((err) => console.error(err));
}
window.addEventListener('hashchange', route);

let customers = [];
async function refreshCustomers() {
  customers = await api('/customers');
  const opts = customers.map((c) => `<option value="${c.id}">${esc(c.fullName)}${c.company ? ' — ' + esc(c.company) : ''}</option>`).join('');
  $('#d-customer').innerHTML = '<option value="">Choisir un client</option>' + opts;
  $('#a-customer').innerHTML = '<option value="">Choisir un client</option>' + opts;
}
const customerName = (id) => (customers.find((c) => c.id === id) || {}).fullName || `Client ${id}`;

// --- Tableau de bord ---
async function loadDashboard() {
  const [deals, activities, feed] = await Promise.all([
    api('/deals'), api('/activities?pending_only=true'), api('/notifications?limit=8'),
  ]);
  const open = deals.filter((d) => !['WON', 'LOST'].includes(d.stage));
  const month = new Date().toISOString().slice(0, 7);
  const wonThisMonth = deals.filter((d) => d.stage === 'WON' && (d.closedAt || '').startsWith(month));
  const sum = (list) => list.reduce((s, d) => s + Number(d.amount), 0);

  $('#won-total').textContent = tnd(sum(wonThisMonth));
  $('#hero-title').textContent = open.length
    ? `${open.length} affaire${open.length > 1 ? 's' : ''} en cours, ${tnd(sum(open))} à signer`
    : 'Aucune affaire en cours';
  $('#hero-sub').textContent = `${wonThisMonth.length} gagnée${wonThisMonth.length > 1 ? 's' : ''} ce mois-ci`;

  const byStage = STAGES.filter(([k]) => k !== 'LOST').map(([k, label]) => {
    const list = deals.filter((d) => d.stage === k);
    return { k, label, n: list.length, total: sum(list) };
  });
  const max = Math.max(1, ...byStage.map((s) => s.total));
  $('#pipeline').innerHTML = byStage.map((s) => `
    <div class="stage-row ${s.k === 'WON' ? 'won' : ''}">
      <span>${s.label} <span class="muted">(${s.n})</span></span>
      <div class="stage-bar"><span style="width:${(s.total / max) * 100}%"></span></div>
      <span class="stage-amount">${tnd(s.total)}</span>
    </div>`).join('');

  const now = Date.now();
  $('#todo').innerHTML = activities.length ? activities.slice(0, 6).map((a) => `
    <li><span>${what(a)}</span>
    <span class="when ${new Date(a.due_at) < now ? 'late' : ''}">${new Date(a.due_at) < now ? 'En retard · ' : ''}${dayTime(a.due_at)}</span></li>`).join('')
    : '<li class="empty">Rien à faire pour l\'instant.</li>';

  $('#feed').innerHTML = feed.length ? feed.map((n) => `
    <li><span>${esc(n.message)}</span><span class="when">${dayTime(n.at)}</span></li>`).join('')
    : '<li class="empty">Les événements apparaîtront ici dès la première action.</li>';
}

// --- Clients ---
async function loadCustomers() {
  const q = $('#customer-search').value.trim();
  const list = await api('/customers' + (q ? '?q=' + encodeURIComponent(q) : ''));
  $('#customers').innerHTML = list.length ? list.map((c) => `
    <tr><td data-l="Nom"><strong>${esc(c.fullName)}</strong></td><td data-l="Entreprise">${esc(c.company)}</td>
    <td data-l="Ville">${esc(c.city)}</td><td data-l="E-mail">${esc(c.email)}</td><td data-l="Téléphone">${esc(c.phone)}</td></tr>`).join('')
    : `<tr><td colspan="5" class="empty">${q ? 'Aucun client ne correspond à cette recherche.' : 'Aucun client. Créez le premier avec le formulaire ci-dessus.'}</td></tr>`;
}
let searchTimer;
$('#customer-search').addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(loadCustomers, 250); });

$('#customer-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    await api('/customers', { method: 'POST', body: {
      fullName: $('#c-name').value, email: $('#c-email').value, phone: $('#c-phone').value,
      company: $('#c-company').value, city: $('#c-city').value } });
    e.target.reset();
    showError($('#customer-error'), null);
    await refreshCustomers();
    loadCustomers();
  } catch (err) { showError($('#customer-error'), err); }
});

// --- Affaires ---
async function loadDeals() {
  const deals = await api('/deals');
  $('#board').innerHTML = STAGES.map(([k, label]) => {
    const list = deals.filter((d) => d.stage === k);
    return `<div class="column"><h2><span>${label}</span><span class="muted">${list.length}</span></h2>
      ${list.map((d) => `
        <div class="deal">
          <strong>${esc(d.title)}</strong>
          <span class="muted">${esc(customerName(d.customerId))} · ${tnd(d.amount)}</span>
          ${NEXT[k] ? `<div class="actions">
            <button class="small ${NEXT[k] === 'WON' ? 'win' : ''}" data-move="${d.id}" data-to="${NEXT[k]}">${NEXT[k] === 'WON' ? 'Marquer gagnée' : 'Passer à « ' + STAGE_LABEL[NEXT[k]] + ' »'}</button>
            <button class="small ghost" data-move="${d.id}" data-to="LOST">Perdue</button></div>` : ''}
        </div>`).join('') || '<p class="empty">Aucune affaire.</p>'}
    </div>`;
  }).join('');
}

$('#board').addEventListener('click', async (e) => {
  const b = e.target.closest('[data-move]');
  if (!b) return;
  b.disabled = true;
  try {
    await api(`/deals/${b.dataset.move}/stage`, { method: 'PATCH', body: { stage: b.dataset.to } });
    showError($('#deal-error'), null);
  } catch (err) { showError($('#deal-error'), err); }
  loadDeals();
});

$('#deal-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    await api('/deals', { method: 'POST', body: {
      customerId: Number($('#d-customer').value), title: $('#d-title').value, amount: Number($('#d-amount').value) } });
    e.target.reset();
    showError($('#deal-error'), null);
    loadDeals();
  } catch (err) { showError($('#deal-error'), err); }
});

// --- Factures ---
async function loadInvoices() {
  const list = await api('/invoices');
  $('#invoices').innerHTML = list.length ? list.map((i) => `
    <tr><td data-l="Numéro"><strong>${esc(i.number)}</strong></td><td data-l="Client">${esc(customerName(i.customerId))}</td>
    <td data-l="Objet">${esc(i.label)}</td><td data-l="TTC" class="num">${tnd(i.amountInclTax)}</td>
    <td data-l="Échéance">${day(i.dueDate)}</td>
    <td data-l="Statut"><span class="tag ${i.status === 'PAID' ? 'paid' : ''}">${STATUS[i.status] || esc(i.status)}</span></td>
    <td>${i.status === 'ISSUED' ? `<button class="small" data-pay="${i.id}">Marquer comme payée</button>` : ''}</td></tr>`).join('')
    : '<tr><td colspan="7" class="empty">Aucune facture. Elles arrivent ici quand une affaire est gagnée.</td></tr>';
}
$('#invoices').addEventListener('click', async (e) => {
  const b = e.target.closest('[data-pay]');
  if (!b) return;
  b.disabled = true;
  await api(`/invoices/${b.dataset.pay}/pay`, { method: 'PATCH' }).catch(console.error);
  loadInvoices();
});

// --- Activités ---
async function loadActivities() {
  const list = await api('/activities');
  const now = Date.now();
  $('#activities').innerHTML = list.length ? list.map((a) => `
    <li><span>${a.done ? '<s>' : ''}${what(a)} <span class="muted">— ${esc(customerName(a.customer_id))}</span>${a.done ? '</s>' : ''}</span>
    <span class="when ${!a.done && new Date(a.due_at) < now ? 'late' : ''}">${dayTime(a.due_at)}
    ${a.done ? '' : ` <button class="small" data-done="${a.id}">Fait</button>`}</span></li>`).join('')
    : '<li class="empty">Aucune activité planifiée.</li>';
}
$('#activities').addEventListener('click', async (e) => {
  const b = e.target.closest('[data-done]');
  if (!b) return;
  b.disabled = true;
  await api(`/activities/${b.dataset.done}/done`, { method: 'PATCH' }).catch(console.error);
  loadActivities();
});
$('#activity-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  await api('/activities', { method: 'POST', body: {
    customer_id: Number($('#a-customer').value), kind: $('#a-kind').value,
    subject: $('#a-subject').value, due_at: new Date($('#a-due').value).toISOString() } }).catch(console.error);
  e.target.reset();
  loadActivities();
});

// --- Démarrage ---
async function start() {
  $('#login').hidden = true;
  $('#app').hidden = false;
  await refreshCustomers().catch(console.error);
  route();
}
if (token) start(); else $('#login').hidden = false;
}
