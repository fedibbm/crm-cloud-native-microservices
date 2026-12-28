{
const $ = (s) => document.querySelector(s);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const STAGES = [
  ['NEW', 'Nouvelle'], ['QUALIFIED', 'Qualifiée'], ['PROPOSAL', 'Proposition'],
  ['NEGOTIATION', 'Négociation'], ['WON', 'Gagnée'], ['LOST', 'Perdue'],
];
const OPEN = ['NEW', 'QUALIFIED', 'PROPOSAL', 'NEGOTIATION'];
const STAGE_LABEL = Object.fromEntries(STAGES);
const NEXT = { NEW: 'QUALIFIED', QUALIFIED: 'PROPOSAL', PROPOSAL: 'NEGOTIATION', NEGOTIATION: 'WON' };
const KIND = { CALL: 'Appel', MEETING: 'Rendez-vous', EMAIL: 'E-mail', TASK: 'Tâche' };
const STATUS = { ISSUED: 'À encaisser', PAID: 'Payée', CANCELLED: 'Annulée' };
const PAGE = 15;

// « Appel · Appel de bienvenue » : on n'affiche le type que s'il n'est pas déjà dans l'objet.
const what = (a) => { const k = KIND[a.kind] || a.kind; return a.subject.toLowerCase().startsWith(k.toLowerCase()) ? esc(a.subject) : `${esc(k)} · ${esc(a.subject)}`; };
const tnd = (v) => Number(v || 0).toLocaleString('fr-FR', { minimumFractionDigits: 3, maximumFractionDigits: 3 }) + ' TND';
const tndShort = (v) => Number(v || 0).toLocaleString('fr-FR', { maximumFractionDigits: 0 }) + ' TND';
const day = (iso) => new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });
const dayTime = (iso) => new Date(iso).toLocaleString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const plural = (n, one, many) => `${n.toLocaleString('fr-FR')} ${n > 1 ? many : one}`;
const sum = (list, f) => list.reduce((s, x) => s + Number(f(x) || 0), 0);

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

// Pagination côté navigateur : une page de PAGE éléments, boutons précédent / suivant.
const pages = {};
function pager(key, list, render, onChange) {
  const total = list.length, n = Math.max(1, Math.ceil(total / PAGE));
  pages[key] = Math.min(pages[key] || 0, n - 1);
  const p = pages[key], from = p * PAGE;
  render(list.slice(from, from + PAGE));
  const el = $(`#${key}-pager`);
  if (!el) return;
  el.innerHTML = total > PAGE ? `<span>${from + 1}–${Math.min(from + PAGE, total)} sur ${total.toLocaleString('fr-FR')}</span>
    <div><button type="button" class="small ghost" data-p="-1" ${p === 0 ? 'disabled' : ''}>Précédent</button>
    <button type="button" class="small ghost" data-p="1" ${p >= n - 1 ? 'disabled' : ''}>Suivant</button></div>` : '';
  el.onclick = (e) => { const b = e.target.closest('[data-p]'); if (b) { pages[key] = p + Number(b.dataset.p); onChange(); } };
}

// --- Connexion ---
$('#login-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const r = await api('/auth/login', { method: 'POST', body: { username: $('#login-user').value, password: $('#login-pass').value } });
    token = r.accessToken;
    sessionStorage.setItem('crm-token', token);
    showError($('#login-error'), null);
    start();
  } catch (err) { showError($('#login-error'), err.message.startsWith('Erreur 401') ? new Error('Identifiant ou mot de passe incorrect.') : err); }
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
  const opts = [...customers].sort((a, b) => a.fullName.localeCompare(b.fullName, 'fr'))
    .map((c) => `<option value="${c.id}">${esc(c.fullName)}${c.company ? ' — ' + esc(c.company) : ''}</option>`).join('');
  $('#d-customer').innerHTML = '<option value="">Choisir un client</option>' + opts;
  $('#a-customer').innerHTML = '<option value="">Choisir un client</option>' + opts;
}
const customerName = (id) => (customers.find((c) => c.id === id) || {}).fullName || `Client ${id}`;

// --- Tableau de bord ---
async function loadDashboard() {
  const [deals, activities, feed, invoices] = await Promise.all([
    api('/deals'), api('/activities?pending_only=true'), api('/notifications?limit=8'), api('/invoices'),
  ]);
  const open = deals.filter((d) => OPEN.includes(d.stage));
  const now = new Date();
  const month = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
  const wonThisMonth = deals.filter((d) => d.stage === 'WON' && (d.closedAt || '').startsWith(month));
  const unpaid = invoices.filter((i) => i.status === 'ISSUED');
  const late = activities.filter((a) => new Date(a.due_at) < now);

  $('#won-total').textContent = tnd(sum(wonThisMonth, (d) => d.amount));
  $('#hero-title').textContent = open.length
    ? `${plural(open.length, 'affaire en cours', 'affaires en cours')}, ${tndShort(sum(open, (d) => d.amount))} à signer`
    : 'Aucune affaire en cours';
  $('#hero-sub').textContent = `${plural(wonThisMonth.length, 'affaire gagnée', 'affaires gagnées')} ce mois-ci · montants hors taxes`;

  const tiles = [
    { v: tndShort(sum(open, (d) => d.amount)), l: plural(open.length, 'affaire à signer', 'affaires à signer') },
    { v: tndShort(sum(wonThisMonth, (d) => d.amount)), l: 'gagnés ce mois-ci', hot: true },
    { v: tndShort(sum(unpaid, (i) => i.amountInclTax)), l: plural(unpaid.length, 'facture à encaisser (TTC)', 'factures à encaisser (TTC)') },
    { v: activities.length.toLocaleString('fr-FR'), l: late.length ? `rappels à faire, dont ${late.length} en retard` : 'rappels à faire' },
  ];
  $('#readout').innerHTML = tiles.map((t) => `<div class="${t.hot ? 'hot' : ''}"><b>${esc(t.v)}</b><span>${esc(t.l)}</span></div>`).join('');

  const byStage = STAGES.filter(([k]) => k !== 'LOST').map(([k, label]) => {
    const list = deals.filter((d) => d.stage === k);
    return { k, label, n: list.length, total: sum(list, (d) => d.amount) };
  });
  const max = Math.max(1, ...byStage.map((s) => s.total));
  $('#pipeline').innerHTML = byStage.map((s) => `
    <div class="stage-row ${s.k === 'WON' ? 'won' : ''}" title="${esc(s.label)} : ${plural(s.n, 'affaire', 'affaires')}, ${tnd(s.total)} HT">
      <span class="lab">${esc(s.label)}<small>${s.n}</small></span>
      <div class="stage-bar"><span style="width:${(s.total / max) * 100}%"></span></div>
      <span class="stage-amount">${tnd(s.total)}</span>
    </div>`).join('');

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
  list.sort((a, b) => a.fullName.localeCompare(b.fullName, 'fr'));
  $('#customers-count').textContent = list.length ? list.length.toLocaleString('fr-FR') : '';
  const render = (rows) => {
    $('#customers').innerHTML = rows.length ? rows.map((c) => `
      <tr><td data-l="Nom"><strong>${esc(c.fullName)}</strong></td><td data-l="Entreprise">${esc(c.company)}</td>
      <td data-l="Ville">${esc(c.city)}</td><td data-l="E-mail">${esc(c.email)}</td><td data-l="Téléphone">${esc(c.phone)}</td></tr>`).join('')
      : `<tr><td colspan="5" class="empty">${q ? 'Aucun client ne correspond à cette recherche.' : 'Aucun client. Créez le premier avec le formulaire ci-dessus.'}</td></tr>`;
  };
  pager('customers', list, render, loadCustomers);
}
let searchTimer;
$('#customer-search').addEventListener('input', () => { clearTimeout(searchTimer); pages.customers = 0; searchTimer = setTimeout(loadCustomers, 250); });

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
const dealCard = (d) => `
  <div class="deal">
    <strong>${esc(d.title)}</strong>
    <span class="muted">${esc(customerName(d.customerId))} · ${tnd(d.amount)}</span>
    ${NEXT[d.stage] ? `<div class="actions">
      <button class="small ${NEXT[d.stage] === 'WON' ? 'win' : ''}" data-move="${d.id}" data-to="${NEXT[d.stage]}">${NEXT[d.stage] === 'WON' ? 'Marquer gagnée' : 'Passer à « ' + STAGE_LABEL[NEXT[d.stage]] + ' »'}</button>
      <button class="small ghost" data-move="${d.id}" data-to="LOST">Perdue</button></div>` : ''}
  </div>`;

async function loadDeals() {
  const deals = await api('/deals');
  const head = (label, list) => `<h2><span>${label}<span class="sum">${tnd(sum(list, (d) => d.amount))}</span></span><small>${list.length}</small></h2>`;
  const openCols = OPEN.map((k) => {
    const list = deals.filter((d) => d.stage === k);
    return `<div class="column">${head(STAGE_LABEL[k], list)}${list.map(dealCard).join('') || '<p class="more">Aucune affaire.</p>'}</div>`;
  }).join('');
  // Affaires closes : les plus récentes seulement, le total reste exact.
  const closed = ['WON', 'LOST'].map((k) => {
    const list = deals.filter((d) => d.stage === k).sort((a, b) => (b.closedAt || '').localeCompare(a.closedAt || ''));
    const shown = list.slice(0, 6);
    return `<div class="column closed">${head(STAGE_LABEL[k], list)}<div class="deals">${shown.map(dealCard).join('') || '<p class="more">Aucune affaire.</p>'}</div>
      ${list.length > shown.length ? `<p class="more">et ${plural(list.length - shown.length, 'autre', 'autres')}</p>` : ''}</div>`;
  }).join('');
  $('#board').innerHTML = openCols + closed;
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
let invoiceFilter = 'ALL';
async function loadInvoices() {
  const all = await api('/invoices');
  const list = invoiceFilter === 'ALL' ? all : all.filter((i) => i.status === invoiceFilter);
  $('#invoices-count').textContent = all.length ? all.length.toLocaleString('fr-FR') : '';
  const render = (rows) => {
    $('#invoices').innerHTML = rows.length ? rows.map((i) => `
      <tr><td data-l="Numéro"><strong>${esc(i.number)}</strong></td><td data-l="Client">${esc(customerName(i.customerId))}</td>
      <td data-l="Objet">${esc(i.label)}</td><td data-l="TTC" class="num">${tnd(i.amountInclTax)}</td>
      <td data-l="Échéance">${day(i.dueDate)}</td>
      <td data-l="Statut"><span class="tag ${i.status === 'PAID' ? 'paid' : ''}">${STATUS[i.status] || esc(i.status)}</span></td>
      <td>${i.status === 'ISSUED' ? `<button class="small ghost" data-pay="${i.id}">Marquer comme payée</button>` : ''}</td></tr>`).join('')
      : '<tr><td colspan="7" class="empty">Aucune facture ici. Elles arrivent quand une affaire est gagnée.</td></tr>';
  };
  pager('invoices', list, render, loadInvoices);
}
$('#invoice-filters').addEventListener('click', (e) => {
  const b = e.target.closest('[data-f]');
  if (!b) return;
  invoiceFilter = b.dataset.f; pages.invoices = 0;
  document.querySelectorAll('#invoice-filters button').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
  loadInvoices();
});
$('#invoices').addEventListener('click', async (e) => {
  const b = e.target.closest('[data-pay]');
  if (!b) return;
  b.disabled = true;
  await api(`/invoices/${b.dataset.pay}/pay`, { method: 'PATCH' }).catch(console.error);
  loadInvoices();
});

// --- Activités : en retard, à venir, faites ---
async function loadActivities() {
  const list = await api('/activities');
  const now = new Date();
  const late = list.filter((a) => !a.done && new Date(a.due_at) < now).sort((a, b) => a.due_at.localeCompare(b.due_at));
  const next = list.filter((a) => !a.done && new Date(a.due_at) >= now).sort((a, b) => a.due_at.localeCompare(b.due_at));
  const done = list.filter((a) => a.done).sort((a, b) => b.due_at.localeCompare(a.due_at));
  const rows = [...late.map((a) => ['En retard', a]), ...next.map((a) => ['À venir', a]), ...done.map((a) => ['Faites', a])];
  const render = (page) => {
    let group = '';
    $('#activities').innerHTML = page.length ? page.map(([g, a]) => {
      const name = customerName(a.customer_id);
      const who = a.subject.includes(name) ? '' : ` <span class="muted">— ${esc(name)}</span>`;
      const head = g !== group ? `<li class="group">${(group = g)}</li>` : '';
      return `${head}<li><span>${a.done ? '<s>' : ''}${what(a)}${who}${a.done ? '</s>' : ''}</span>
        <span class="when ${g === 'En retard' ? 'late' : ''}">${dayTime(a.due_at)}
        ${a.done ? '' : ` <button class="small ghost" data-done="${a.id}">Fait</button>`}</span></li>`;
    }).join('') : '<li class="empty">Aucune activité planifiée.</li>';
  };
  pager('activities', rows, render, loadActivities);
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
