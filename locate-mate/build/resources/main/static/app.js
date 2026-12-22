const state = {
    activeView: 'dashboard',
    locations: [],
    assets: [],
    summary: null,
};

const VIEW_META = {
    dashboard: {
        title: 'Dashboard',
        subtitle: 'Overview of your personal documents, assets, and physical storage locations',
    },
    assets: {
        title: 'Assets & Documents',
        subtitle: 'Search, filter, move, lend, and manage your personal inventory',
    },
    locations: {
        title: 'Locations Tree',
        subtitle: 'Hierarchical map of buildings, rooms, furniture, boxes, and folders',
    },
    history: {
        title: 'Location History',
        subtitle: 'Immutable audit trail of every asset movement and status change',
    },
};

document.addEventListener('DOMContentLoaded', () => {
    bindNavigation();
    bindModals();
    bindFilters();
    bindForms();
    loadAll();
});

async function api(url, options = {}) {
    const config = {
        headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
        ...options,
    };
    const res = await fetch(url, config);
    if (!res.ok) {
        let message = `Request failed (${res.status})`;
        try {
            const err = await res.json();
            if (err && err.message) message = err.message;
        } catch (_) {
            // fallback to default message
        }
        throw new Error(message);
    }
    if (res.status === 204) return null;
    return res.json();
}

async function loadAll() {
    try {
        const [locations, summary] = await Promise.all([
            api('/api/locations'),
            api('/api/dashboard/summary'),
        ]);
        state.locations = locations;
        state.summary = summary;

        populateLocationDropdowns();
        renderDashboard(summary);
        renderLocationsTree(locations);

        document.getElementById('nav-asset-count').textContent = summary.totalAssets;
        document.getElementById('nav-location-count').textContent = locations.length;

        await loadAssets();
        if (state.activeView === 'history') {
            await loadFullHistory();
        }
    } catch (err) {
        showToast(err.message, 'error');
    }
}

async function loadAssets() {
    const params = new URLSearchParams();
    const q = document.getElementById('filter-search').value.trim();
    const category = document.getElementById('filter-category').value;
    const status = document.getElementById('filter-status').value;
    const locationId = document.getElementById('filter-location').value;
    const expiringOnly = document.getElementById('filter-expiring').checked;

    if (q) params.set('q', q);
    if (category) params.set('category', category);
    if (status) params.set('status', status);
    if (locationId) params.set('locationId', locationId);
    if (expiringOnly) params.set('expiringDays', '60');

    const queryString = params.toString();
    const assets = await api('/api/assets' + (queryString ? `?${queryString}` : ''));
    state.assets = assets;
    renderAssetsTable(assets);
}

async function loadFullHistory() {
    const logs = await api('/api/history?limit=60');
    renderTimeline(document.getElementById('full-history-list'), logs, true);
}

function bindNavigation() {
    document.querySelectorAll('.nav-item').forEach((btn) => {
        btn.addEventListener('click', () => switchView(btn.dataset.view));
    });

    document.getElementById('btn-see-all-history').addEventListener('click', () => switchView('history'));
    document.getElementById('btn-refresh-history').addEventListener('click', loadFullHistory);

    document.getElementById('global-search').addEventListener('input', (e) => {
        const value = e.target.value;
        document.getElementById('filter-search').value = value;
        if (value.trim() && state.activeView !== 'assets') {
            switchView('assets');
        }
        loadAssets().catch((err) => showToast(err.message, 'error'));
    });
}

function switchView(viewName) {
    state.activeView = viewName;
    document.querySelectorAll('.nav-item').forEach((btn) => {
        btn.classList.toggle('active', btn.dataset.view === viewName);
    });
    document.querySelectorAll('.view').forEach((sec) => {
        sec.classList.toggle('active', sec.id === `view-${viewName}`);
    });
    const meta = VIEW_META[viewName] || VIEW_META.dashboard;
    document.getElementById('view-title').textContent = meta.title;
    document.getElementById('view-subtitle').textContent = meta.subtitle;

    if (viewName === 'history') {
        loadFullHistory().catch((err) => showToast(err.message, 'error'));
    }
}

function bindModals() {
    document.querySelectorAll('[data-close]').forEach((btn) => {
        btn.addEventListener('click', () => closeModal(btn.dataset.close));
    });

    document.querySelectorAll('.modal-backdrop').forEach((backdrop) => {
        backdrop.addEventListener('click', (e) => {
            if (e.target === backdrop) closeModal(backdrop.id);
        });
    });

    document.getElementById('btn-new-asset').addEventListener('click', () => openAssetModal());
    document.getElementById('btn-new-location').addEventListener('click', () => openLocationModal());
    document.getElementById('btn-add-root-location').addEventListener('click', () => openLocationModal());
    document.getElementById('btn-print-label').addEventListener('click', () => window.print());
}

function openModal(id) {
    document.getElementById(id).classList.remove('hidden');
}

function closeModal(id) {
    document.getElementById(id).classList.add('hidden');
}

function bindFilters() {
    const trigger = () => loadAssets().catch((err) => showToast(err.message, 'error'));
    document.getElementById('filter-search').addEventListener('input', trigger);
    document.getElementById('filter-category').addEventListener('change', trigger);
    document.getElementById('filter-status').addEventListener('change', trigger);
    document.getElementById('filter-location').addEventListener('change', trigger);
    document.getElementById('filter-expiring').addEventListener('change', trigger);

    document.getElementById('btn-reset-filters').addEventListener('click', () => {
        document.getElementById('filter-search').value = '';
        document.getElementById('global-search').value = '';
        document.getElementById('filter-category').value = '';
        document.getElementById('filter-status').value = '';
        document.getElementById('filter-location').value = '';
        document.getElementById('filter-expiring').checked = false;
        trigger();
    });
}

function bindForms() {
    document.getElementById('form-asset').addEventListener('submit', async (e) => {
        e.preventDefault();
        const id = document.getElementById('asset-id').value;
        const locationVal = document.getElementById('asset-location').value;
        const valueRaw = document.getElementById('asset-value').value;

        const payload = {
            name: document.getElementById('asset-name').value.trim(),
            category: document.getElementById('asset-category').value,
            status: document.getElementById('asset-status').value,
            serialOrDocNumber: document.getElementById('asset-serial').value.trim() || null,
            locationId: locationVal ? Number(locationVal) : null,
            purchaseOrIssueDate: document.getElementById('asset-issue-date').value || null,
            expiryDate: document.getElementById('asset-expiry-date').value || null,
            estimatedValue: valueRaw ? Number(valueRaw) : null,
            tags: document.getElementById('asset-tags').value.trim() || null,
            notes: document.getElementById('asset-notes').value.trim() || null,
        };

        try {
            if (id) {
                await api(`/api/assets/${id}`, { method: 'PUT', body: JSON.stringify(payload) });
                showToast('Asset updated', 'success');
            } else {
                await api('/api/assets', { method: 'POST', body: JSON.stringify(payload) });
                showToast('Asset added to inventory', 'success');
            }
            closeModal('modal-asset');
            await loadAll();
        } catch (err) {
            showToast(err.message, 'error');
        }
    });

    document.getElementById('form-move').addEventListener('submit', async (e) => {
        e.preventDefault();
        const id = document.getElementById('move-asset-id').value;
        const payload = {
            locationId: Number(document.getElementById('move-location').value),
            status: document.getElementById('move-status').value,
            note: document.getElementById('move-note').value.trim() || null,
        };
        try {
            await api(`/api/assets/${id}/move`, { method: 'POST', body: JSON.stringify(payload) });
            closeModal('modal-move');
            showToast('Location updated and logged', 'success');
            await loadAll();
        } catch (err) {
            showToast(err.message, 'error');
        }
    });

    document.getElementById('form-lend').addEventListener('submit', async (e) => {
        e.preventDefault();
        const id = document.getElementById('lend-asset-id').value;
        const payload = {
            borrowerName: document.getElementById('lend-borrower').value.trim(),
            borrowerContact: document.getElementById('lend-contact').value.trim() || null,
            expectedReturnDate: document.getElementById('lend-return-date').value || null,
            note: document.getElementById('lend-note').value.trim() || null,
        };
        try {
            await api(`/api/assets/${id}/lend`, { method: 'POST', body: JSON.stringify(payload) });
            closeModal('modal-lend');
            showToast('Loan recorded', 'success');
            await loadAll();
        } catch (err) {
            showToast(err.message, 'error');
        }
    });

    document.getElementById('form-return').addEventListener('submit', async (e) => {
        e.preventDefault();
        const id = document.getElementById('return-asset-id').value;
        const locVal = document.getElementById('return-location').value;
        const payload = {
            locationId: locVal ? Number(locVal) : null,
            note: document.getElementById('return-note').value.trim() || null,
        };
        try {
            await api(`/api/assets/${id}/return`, { method: 'POST', body: JSON.stringify(payload) });
            closeModal('modal-return');
            showToast('Asset marked as returned', 'success');
            await loadAll();
        } catch (err) {
            showToast(err.message, 'error');
        }
    });

    document.getElementById('form-location').addEventListener('submit', async (e) => {
        e.preventDefault();
        const id = document.getElementById('location-id').value;
        const parentVal = document.getElementById('location-parent').value;
        const payload = {
            name: document.getElementById('location-name').value.trim(),
            type: document.getElementById('location-type').value,
            parentId: parentVal ? Number(parentVal) : null,
            description: document.getElementById('location-description').value.trim() || null,
        };

        try {
            if (id) {
                await api(`/api/locations/${id}`, { method: 'PUT', body: JSON.stringify(payload) });
                showToast('Location updated', 'success');
            } else {
                await api('/api/locations', { method: 'POST', body: JSON.stringify(payload) });
                showToast('Location created', 'success');
            }
            closeModal('modal-location');
            await loadAll();
        } catch (err) {
            showToast(err.message, 'error');
        }
    });
}

function populateLocationDropdowns() {
    const selects = [
        { el: document.getElementById('filter-location'), emptyLabel: 'All Locations' },
        { el: document.getElementById('asset-location'), emptyLabel: 'Unassigned' },
        { el: document.getElementById('move-location'), emptyLabel: null },
        { el: document.getElementById('return-location'), emptyLabel: 'Keep previous location' },
        { el: document.getElementById('location-parent'), emptyLabel: 'None (Top-level)' },
    ];

    selects.forEach(({ el, emptyLabel }) => {
        const previous = el.value;
        el.innerHTML = '';
        if (emptyLabel !== null) {
            const opt = document.createElement('option');
            opt.value = '';
            opt.textContent = emptyLabel;
            el.appendChild(opt);
        }
        state.locations.forEach((loc) => {
            const opt = document.createElement('option');
            opt.value = loc.id;
            opt.textContent = loc.fullPath;
            el.appendChild(opt);
        });
        if (previous) el.value = previous;
    });
}

function renderDashboard(summary) {
    document.getElementById('kpi-total').textContent = summary.totalAssets;
    document.getElementById('kpi-locations-sub').textContent = `${summary.totalLocations} storage location(s)`;
    document.getElementById('kpi-stored').textContent = summary.storedCount;
    document.getElementById('kpi-inuse').textContent = summary.inUseCount;
    document.getElementById('kpi-lent').textContent = summary.lentOutCount;
    document.getElementById('kpi-overdue-sub').textContent = `${summary.overdueReturnsCount} overdue`;

    const attentionTotal = summary.expiringSoonCount + summary.missingCount + summary.overdueReturnsCount;
    document.getElementById('kpi-attention').textContent = attentionTotal;
    document.getElementById('kpi-attention-sub').textContent =
        `${summary.expiringSoonCount} expiring • ${summary.missingCount} missing`;

    const alertsBox = document.getElementById('dashboard-alerts');
    const alerts = [];
    summary.overdueAssets.forEach((a) => {
        alerts.push(`
            <div class="alert-row danger">
                <div>
                    <strong>Overdue Return: ${escapeHtml(a.name)}</strong>
                    <div class="asset-meta">With ${escapeHtml(a.borrowerName)} • Due ${escapeHtml(a.expectedReturnDate)}</div>
                </div>
                <button class="btn btn-sm btn-secondary" onclick="openReturnModal(${a.id})">Return</button>
            </div>
        `);
    });
    summary.expiringAssets.forEach((a) => {
        const label = a.expired ? 'Expired' : 'Expiring Soon';
        const rowClass = a.expired ? 'danger' : 'warning';
        alerts.push(`
            <div class="alert-row ${rowClass}">
                <div>
                    <strong>${label}: ${escapeHtml(a.name)}</strong>
                    <div class="asset-meta">Date: ${escapeHtml(a.expiryDate)} • ${escapeHtml(a.locationPath)}</div>
                </div>
                <button class="btn btn-sm btn-secondary" onclick="openHistoryModal(${a.id})">View</button>
            </div>
        `);
    });
    alertsBox.innerHTML = alerts.length
        ? alerts.join('')
        : '<div class="empty-state">All clear! No expiring documents or overdue items.</div>';

    const catBox = document.getElementById('dashboard-categories');
    const entries = Object.entries(summary.categoryBreakdown || {});
    if (!entries.length) {
        catBox.innerHTML = '<div class="empty-state">No category data yet.</div>';
    } else {
        const total = Math.max(summary.totalAssets, 1);
        catBox.innerHTML = entries.map(([cat, count]) => {
            const pct = Math.round((count / total) * 100);
            return `
                <div class="cat-bar-row">
                    <div class="cat-bar-label">
                        <span>${escapeHtml(formatEnum(cat))}</span>
                        <span>${count} (${pct}%)</span>
                    </div>
                    <div class="cat-bar-track">
                        <div class="cat-bar-fill" style="width: ${pct}%"></div>
                    </div>
                </div>
            `;
        }).join('');
    }

    renderTimeline(document.getElementById('dashboard-recent-history'), summary.recentActivity || [], true);
}

function renderAssetsTable(assets) {
    const tbody = document.getElementById('assets-table-body');
    const empty = document.getElementById('assets-empty');

    if (!assets.length) {
        tbody.innerHTML = '';
        empty.classList.remove('hidden');
        return;
    }

    empty.classList.add('hidden');
    tbody.innerHTML = assets.map((a) => {
        const statusBadge = renderStatusBadge(a.status);
        const locationDisplay = a.status === 'LENT_OUT' && a.borrowerName
            ? `With ${escapeHtml(a.borrowerName)}<div class="asset-meta">Home spot: ${escapeHtml(a.locationPath)}</div>`
            : `<span>${escapeHtml(a.locationPath)}</span>`;

        const dueParts = [];
        if (a.expiryDate) {
            const cls = a.expired ? 'badge-missing' : (a.expiringSoon ? 'badge-lent' : 'badge-neutral');
            dueParts.push(`<span class="badge ${cls}">Exp: ${escapeHtml(a.expiryDate)}</span>`);
        }
        if (a.status === 'LENT_OUT' && a.expectedReturnDate) {
            const cls = a.overdue ? 'badge-missing' : 'badge-lent';
            dueParts.push(`<span class="badge ${cls}">Due: ${escapeHtml(a.expectedReturnDate)}</span>`);
        }

        const lendOrReturnBtn = a.status === 'LENT_OUT'
            ? `<button class="btn btn-sm btn-secondary" onclick="openReturnModal(${a.id})">Return</button>`
            : `<button class="btn btn-sm btn-ghost" onclick="openLendModal(${a.id})">Lend</button>`;

        return `
            <tr>
                <td>
                    <div class="asset-title">${escapeHtml(a.name)}</div>
                    <div class="asset-meta">
                        ${a.serialOrDocNumber ? `#${escapeHtml(a.serialOrDocNumber)}` : 'No ID'}
                        ${a.tags ? ` • ${escapeHtml(a.tags)}` : ''}
                    </div>
                </td>
                <td><span class="badge badge-primary">${escapeHtml(formatEnum(a.category))}</span></td>
                <td>${locationDisplay}</td>
                <td>${statusBadge}</td>
                <td>${dueParts.length ? dueParts.join(' ') : '<span class="muted">—</span>'}</td>
                <td class="text-right">
                    <div class="action-group">
                        <button class="btn btn-sm btn-secondary" onclick="openMoveModal(${a.id})">Move</button>
                        ${lendOrReturnBtn}
                        <button class="btn btn-sm btn-ghost" onclick="openHistoryModal(${a.id})">History</button>
                        <button class="btn btn-sm btn-ghost" onclick="openLabelModalForAsset(${a.id})">Label</button>
                        <button class="btn btn-sm btn-ghost" onclick="openAssetModal(${a.id})">Edit</button>
                        <button class="btn btn-sm btn-danger" onclick="deleteAsset(${a.id})">Del</button>
                    </div>
                </td>
            </tr>
        `;
    }).join('');
}

function renderLocationsTree(locations) {
    const container = document.getElementById('locations-tree');
    const empty = document.getElementById('locations-empty');

    if (!locations.length) {
        container.innerHTML = '';
        empty.classList.remove('hidden');
        return;
    }

    empty.classList.add('hidden');
    const byParent = new Map();
    locations.forEach((loc) => {
        const key = loc.parentId || 0;
        if (!byParent.has(key)) byParent.set(key, []);
        byParent.get(key).push(loc);
    });

    const renderBranch = (parentId) => {
        const nodes = byParent.get(parentId) || [];
        return nodes.map((loc) => {
            const childrenHtml = renderBranch(loc.id);
            return `
                <div class="tree-node">
                    <div class="tree-node-header">
                        <div class="tree-node-info">
                            <strong>${escapeHtml(loc.name)}</strong>
                            <span class="badge badge-neutral">${escapeHtml(formatEnum(loc.type))}</span>
                            <span class="badge badge-primary">${loc.assetCount} item(s)</span>
                            ${loc.description ? `<span class="muted">${escapeHtml(loc.description)}</span>` : ''}
                        </div>
                        <div class="action-group">
                            <button class="btn btn-sm btn-secondary" onclick="viewLocationAssets(${loc.id})">View Items</button>
                            <button class="btn btn-sm btn-ghost" onclick="openLocationModal(null, ${loc.id})">+ Sub-location</button>
                            <button class="btn btn-sm btn-ghost" onclick="openLabelModalForLocation(${loc.id})">Label</button>
                            <button class="btn btn-sm btn-ghost" onclick="openLocationModal(${loc.id})">Edit</button>
                            <button class="btn btn-sm btn-danger" onclick="deleteLocation(${loc.id})">Delete</button>
                        </div>
                    </div>
                    ${childrenHtml ? `<div class="tree-children">${childrenHtml}</div>` : ''}
                </div>
            `;
        }).join('');
    };

    container.innerHTML = renderBranch(0);
}

function renderTimeline(container, logs, includeAssetName) {
    if (!logs.length) {
        container.innerHTML = '<div class="empty-state">No movement logs recorded yet.</div>';
        return;
    }

    container.innerHTML = logs.map((log) => {
        const pathInfo = log.fromLocationPath && log.toLocationPath && log.fromLocationPath !== log.toLocationPath
            ? `${escapeHtml(log.fromLocationPath)} &rarr; <strong>${escapeHtml(log.toLocationPath)}</strong>`
            : `<strong>${escapeHtml(log.toLocationPath || log.fromLocationPath || 'Unassigned')}</strong>`;

        const statusDiff = log.previousStatus && log.newStatus && log.previousStatus !== log.newStatus
            ? ` (${escapeHtml(formatEnum(log.previousStatus))} &rarr; ${escapeHtml(formatEnum(log.newStatus))})`
            : '';

        return `
            <div class="timeline-item">
                <div class="timeline-top">
                    <div>
                        <span class="badge badge-primary">${escapeHtml(formatEnum(log.eventType))}</span>
                        ${includeAssetName ? `<strong>${escapeHtml(log.assetName)}</strong>` : ''}
                        <span class="muted">${statusDiff}</span>
                    </div>
                    <span class="muted">${formatDateTime(log.loggedAt)}</span>
                </div>
                <div class="timeline-path">${pathInfo}</div>
                ${log.actorOrBorrower ? `<div class="timeline-note">Person: ${escapeHtml(log.actorOrBorrower)}</div>` : ''}
                ${log.note ? `<div class="timeline-note">Note: ${escapeHtml(log.note)}</div>` : ''}
            </div>
        `;
    }).join('');
}

/* Modal Openers & Actions */
function openAssetModal(assetId = null) {
    const form = document.getElementById('form-asset');
    form.reset();
    document.getElementById('asset-id').value = '';
    document.getElementById('modal-asset-title').textContent = assetId ? 'Edit Asset' : 'Add Asset';

    if (assetId) {
        const asset = state.assets.find((a) => a.id === assetId);
        if (!asset) return;
        document.getElementById('asset-id').value = asset.id;
        document.getElementById('asset-name').value = asset.name || '';
        document.getElementById('asset-category').value = asset.category || 'OTHER';
        document.getElementById('asset-status').value = asset.status === 'LENT_OUT' ? 'STORED' : asset.status;
        document.getElementById('asset-serial').value = asset.serialOrDocNumber || '';
        document.getElementById('asset-location').value = asset.locationId || '';
        document.getElementById('asset-issue-date').value = asset.purchaseOrIssueDate || '';
        document.getElementById('asset-expiry-date').value = asset.expiryDate || '';
        document.getElementById('asset-value').value = asset.estimatedValue ?? '';
        document.getElementById('asset-tags').value = asset.tags || '';
        document.getElementById('asset-notes').value = asset.notes || '';
    }
    openModal('modal-asset');
}

function openMoveModal(assetId) {
    const asset = findKnownAsset(assetId);
    if (!asset) return;
    document.getElementById('form-move').reset();
    document.getElementById('move-asset-id').value = asset.id;
    document.getElementById('move-asset-name').textContent = asset.name;
    if (asset.locationId) {
        document.getElementById('move-location').value = asset.locationId;
    }
    document.getElementById('move-status').value = asset.status === 'IN_USE' ? 'IN_USE' : 'STORED';
    openModal('modal-move');
}

function openLendModal(assetId) {
    const asset = findKnownAsset(assetId);
    if (!asset) return;
    document.getElementById('form-lend').reset();
    document.getElementById('lend-asset-id').value = asset.id;
    document.getElementById('lend-asset-name').textContent = asset.name;
    openModal('modal-lend');
}

function openReturnModal(assetId) {
    const asset = findKnownAsset(assetId);
    if (!asset) return;
    document.getElementById('form-return').reset();
    document.getElementById('return-asset-id').value = asset.id;
    document.getElementById('return-asset-name').textContent = asset.name;
    if (asset.locationId) {
        document.getElementById('return-location').value = asset.locationId;
    }
    openModal('modal-return');
}

function openLocationModal(locationId = null, defaultParentId = null) {
    const form = document.getElementById('form-location');
    form.reset();
    document.getElementById('location-id').value = '';
    document.getElementById('modal-location-title').textContent = locationId ? 'Edit Location' : 'Add Location';

    if (locationId) {
        const loc = state.locations.find((l) => l.id === locationId);
        if (!loc) return;
        document.getElementById('location-id').value = loc.id;
        document.getElementById('location-name').value = loc.name || '';
        document.getElementById('location-type').value = loc.type || 'OTHER';
        document.getElementById('location-parent').value = loc.parentId || '';
        document.getElementById('location-description').value = loc.description || '';
    } else if (defaultParentId) {
        document.getElementById('location-parent').value = defaultParentId;
    }
    openModal('modal-location');
}

async function openHistoryModal(assetId) {
    try {
        const [asset, logs] = await Promise.all([
            api(`/api/assets/${assetId}`),
            api(`/api/assets/${assetId}/history`),
        ]);
        document.getElementById('history-asset-title').textContent = asset.name;
        document.getElementById('history-asset-summary').innerHTML = `
            <div><strong>Category:</strong> ${escapeHtml(formatEnum(asset.category))}</div>
            <div><strong>Status:</strong> ${renderStatusBadge(asset.status)}</div>
            <div><strong>Current Location:</strong> ${escapeHtml(asset.locationPath)}</div>
            <div><strong>Serial / Doc #:</strong> ${escapeHtml(asset.serialOrDocNumber || '—')}</div>
            <div><strong>Expiry Date:</strong> ${escapeHtml(asset.expiryDate || '—')}</div>
            <div><strong>Borrower:</strong> ${escapeHtml(asset.borrowerName || '—')}</div>
        `;

        const quickActions = document.getElementById('history-quick-actions');
        const buttons = [];
        if (asset.status !== 'MISSING') {
            buttons.push(`<button class="btn btn-sm btn-danger" onclick="quickStatusChange(${asset.id}, 'MISSING')">Mark Missing</button>`);
        } else {
            buttons.push(`<button class="btn btn-sm btn-primary" onclick="quickStatusChange(${asset.id}, 'STORED')">Mark Found</button>`);
        }
        if (asset.status === 'STORED') {
            buttons.push(`<button class="btn btn-sm btn-secondary" onclick="quickStatusChange(${asset.id}, 'IN_USE')">Check Out (In Use)</button>`);
        } else if (asset.status === 'IN_USE') {
            buttons.push(`<button class="btn btn-sm btn-secondary" onclick="quickStatusChange(${asset.id}, 'STORED')">Check In (Stored)</button>`);
        }
        quickActions.innerHTML = buttons.join('');

        renderTimeline(document.getElementById('asset-history-timeline'), logs, false);
        openModal('modal-history');
    } catch (err) {
        showToast(err.message, 'error');
    }
}

async function quickStatusChange(assetId, status) {
    try {
        await api(`/api/assets/${assetId}/status`, {
            method: 'POST',
            body: JSON.stringify({ status, note: `Quick status update to ${formatEnum(status)}` }),
        });
        showToast('Status updated', 'success');
        await loadAll();
        await openHistoryModal(assetId);
    } catch (err) {
        showToast(err.message, 'error');
    }
}

function openLabelModalForAsset(assetId) {
    const asset = findKnownAsset(assetId);
    if (!asset) return;
    document.getElementById('printable-label-card').innerHTML = `
        <div class="print-label-brand">Locate Mate • Asset Tag #A-${asset.id}</div>
        <h4>${escapeHtml(asset.name)}</h4>
        <div><strong>Category:</strong> ${escapeHtml(formatEnum(asset.category))}</div>
        <div><strong>Home Location:</strong> ${escapeHtml(asset.locationPath)}</div>
        ${asset.serialOrDocNumber ? `<div><strong>ID / Serial:</strong> ${escapeHtml(asset.serialOrDocNumber)}</div>` : ''}
        ${asset.expiryDate ? `<div><strong>Expiry:</strong> ${escapeHtml(asset.expiryDate)}</div>` : ''}
    `;
    openModal('modal-label');
}

function openLabelModalForLocation(locationId) {
    const loc = state.locations.find((l) => l.id === locationId);
    if (!loc) return;
    document.getElementById('printable-label-card').innerHTML = `
        <div class="print-label-brand">Locate Mate • Storage Container #L-${loc.id}</div>
        <h4>${escapeHtml(loc.name)}</h4>
        <div><strong>Type:</strong> ${escapeHtml(formatEnum(loc.type))}</div>
        <div><strong>Full Path:</strong> ${escapeHtml(loc.fullPath)}</div>
        <div><strong>Tracked Items:</strong> ${loc.assetCount}</div>
    `;
    openModal('modal-label');
}

async function deleteAsset(assetId) {
    if (!confirm('Delete this asset and its movement history?')) return;
    try {
        await api(`/api/assets/${assetId}`, { method: 'DELETE' });
        showToast('Asset deleted', 'success');
        await loadAll();
    } catch (err) {
        showToast(err.message, 'error');
    }
}

async function deleteLocation(locationId) {
    if (!confirm('Delete this storage location?')) return;
    try {
        await api(`/api/locations/${locationId}`, { method: 'DELETE' });
        showToast('Location deleted', 'success');
        await loadAll();
    } catch (err) {
        showToast(err.message, 'error');
    }
}

function viewLocationAssets(locationId) {
    document.getElementById('filter-location').value = String(locationId);
    switchView('assets');
    loadAssets().catch((err) => showToast(err.message, 'error'));
}

function findKnownAsset(assetId) {
    const fromAssets = state.assets.find((a) => a.id === assetId);
    if (fromAssets) return fromAssets;
    if (state.summary) {
        const fromAlerts = [...(state.summary.expiringAssets || []), ...(state.summary.overdueAssets || [])]
            .find((a) => a.id === assetId);
        if (fromAlerts) return fromAlerts;
    }
    return null;
}

function renderStatusBadge(status) {
    const map = {
        STORED: { cls: 'badge-stored', text: 'Stored' },
        IN_USE: { cls: 'badge-inuse', text: 'In Use' },
        LENT_OUT: { cls: 'badge-lent', text: 'Lent Out' },
        MISSING: { cls: 'badge-missing', text: 'Missing' },
    };
    const info = map[status] || { cls: 'badge-neutral', text: status };
    return `<span class="badge ${info.cls}">${info.text}</span>`;
}

function formatEnum(value) {
    if (!value) return '';
    return value
        .toLowerCase()
        .split('_')
        .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
        .join(' ');
}

function formatDateTime(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

function escapeHtml(value) {
    if (value === null || value === undefined) return '';
    return String(value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 3500);
}
