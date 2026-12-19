// app.js — LAN File Server 主应用逻辑
// 依赖：i18n 语言文件 → i18n.js → utils.js → app.js
// 将原先 index.html 中所有应用逻辑提取至此文件

// ================================================================
// 全局状态
// ================================================================
let currentPath = '/';
let parentPath = '/';
let fileList = [];
let filteredList = [];
let viewMode = localStorage.getItem('fserver_viewMode') || 'details';
let theme = localStorage.getItem('fserver_theme') || 'auto';
let typeFilter = 'all';
let showHidden = localStorage.getItem('fserver_showHidden') !== 'false';
let showSystem = localStorage.getItem('fserver_showSystem') === 'true';   // 系统文件默认隐藏
let iconStyle = localStorage.getItem('fserver_iconStyle') || 'vivid';     // 文件图标主题
window.iconStyle = iconStyle;
let recentDirs = JSON.parse(localStorage.getItem('fserver_recentDirs') || '[]');
let lang = localStorage.getItem('fserver_lang')
    || (window.SERVER_CONFIG && window.SERVER_CONFIG.defaultLang)
    || 'zh';
let treeCache = {};
let expandedNodes = { '/': true };  // 根节点默认展开，直接看到第一层
let treeShowFiles = localStorage.getItem('fserver_treeShowFiles') === 'true';
let historyStack = [];
let historyIdx = -1;
let selectedFile = null;
let serverInfo = null;
let currentSortKey = 'name-asc';
let zipEncodedPath = '';
let zipInnerPath = '';
let selectedRowIndex = -1;

// ================================================================
// 主题系统
// ================================================================
function applyTheme() {
    const isDark = theme === 'dark' || (theme === 'auto' && window.matchMedia('(prefers-color-scheme: dark)').matches);
    document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
    document.getElementById('btnTheme').innerHTML = isDark
        ? '<i class="fas fa-sun"></i>'
        : '<i class="fas fa-moon"></i>';
}
function toggleTheme() {
    theme = theme === 'dark' ? 'light' : theme === 'light' ? 'auto' : 'dark';
    localStorage.setItem('fserver_theme', theme);
    applyTheme();
}
applyTheme();
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyTheme);

// ================================================================
// Hash 路由导航
// ================================================================
function pathFromHash() {
    const h = location.hash;
    if (h.startsWith('#/')) return normalizePath(decodeURIComponent(h.slice(1)));
    return '/';
}
function updateHash(path) {
    // 用 replaceState 而不是 pushState：目录导航只是页面内状态变化，
    // 不应在浏览器历史里留下一条条记录（否则进十个目录就多十条历史）。
    // 应用内前进/后退由 historyBack/historyForward 与 Alt+←/→ 承担。
    const newUrl = '#' + path;
    if (location.hash === newUrl) return;
    try {
        history.replaceState(null, '', newUrl);
    } catch (e) {
        location.replace(newUrl);
    }
}
async function navigateTo(path) {
    if (typeof path === 'string' && path.includes('%')) {
        try { path = decodeURIComponent(path); } catch (e) {}
    }
    path = normalizePath(path);
    if (path === currentPath) return;
    currentPath = path;
    updateHash(path);
    if (historyIdx < historyStack.length - 1) historyStack = historyStack.slice(0, historyIdx + 1);
    historyStack.push(path);
    historyIdx = historyStack.length - 1;
    updateHistoryButtons();
    recentDirs = [path, ...recentDirs.filter(d => d !== path)].slice(0, 10);
    localStorage.setItem('fserver_recentDirs', JSON.stringify(recentDirs));
    await loadFiles(path);
    await expandPathInTree(path);
    connectSSE();
}
async function refreshCurrent() {
    await loadFiles(currentPath);
    await loadTree(currentPath.split('/').filter(Boolean).reduce((acc, seg) => {
        const p = acc + '/' + seg;
        if (expandedNodes[normalizePath(p)]) loadTreeNode(normalizePath(p));
        return p;
    }, '') || '/', true);
}
function navigateUp() {
    if (parentPath !== currentPath) navigateTo(parentPath);
}

// ================================================================
// 导航历史
// ================================================================
function updateHistoryButtons() {
    document.getElementById('btnHistoryBack').disabled = historyIdx <= 0;
    document.getElementById('btnHistoryForward').disabled = historyIdx >= historyStack.length - 1;
}
function historyBack() {
    if (historyIdx > 0) {
        historyIdx--;
        const path = historyStack[historyIdx];
        currentPath = path;
        updateHash(path);
        updateHistoryButtons();
        loadFiles(path);
    }
}
function historyForward() {
    if (historyIdx < historyStack.length - 1) {
        historyIdx++;
        const path = historyStack[historyIdx];
        currentPath = path;
        updateHash(path);
        updateHistoryButtons();
        loadFiles(path);
    }
}

// ================================================================
// SSR 目录变更监听
// ================================================================
let _sseSource = null;
let _sseTimer = null;
function connectSSE() {
    if (_sseSource) { _sseSource.close(); _sseSource = null; }
    if (_sseTimer) { clearTimeout(_sseTimer); _sseTimer = null; }
    try {
        const src = new EventSource('/api/watch?path=' + encodeURIComponent(currentPath));
        _sseSource = src;
        src.onmessage = function(e) {
            try {
                const msg = JSON.parse(e.data);
                if (msg.changed) refreshCurrent();
                if (msg.reconnect) { src.close(); scheduleSSE(); }
            } catch (_) {}
        };
        src.onerror = function() {
            src.close();
            if (_sseSource === src) _sseSource = null;
            scheduleSSE();
        };
    } catch (_) {}
}
// 服务端流是有界的（约 30 秒一收），这里延迟重连，保持目录变更自动刷新
function scheduleSSE() {
    if (_sseTimer) return;
    _sseTimer = setTimeout(function() {
        _sseTimer = null;
        if (!document.hidden) connectSSE();
    }, 3000);
}

// ================================================================
// 数据加载
// ================================================================
async function loadFiles(path) {
    const encoded = encodeURIComponent(path);
    try {
        const resp = await fetch('/api/list?path=' + encoded);
        if (!resp.ok) throw new Error('HTTP ' + resp.status);
        const data = await resp.json();
        fileList = data.files || [];
        parentPath = data.parent_path || '/';
        sortFiles('name-asc');
        renderBreadcrumb(data.current_path);
        document.getElementById('btnBack').disabled = (data.current_path === '/');
        checkReadme(data.files, path);
        updateDirSize(path);
    } catch (e) {
        console.error('加载失败:', e);
        document.getElementById('file-area').innerHTML =
            '<div class="empty-state"><i class="fas fa-exclamation-triangle"></i><p>' + t('loadFail') + '</p></div>';
    }
}

async function loadTree(path, forceRefresh) {
    if (!forceRefresh && treeCache[path]) return treeCache[path];
    const encoded = encodeURIComponent(path);
    const filesArg = treeShowFiles ? '&files=1' : '';
    try {
        const resp = await fetch('/api/tree?path=' + encoded + filesArg);
        if (!resp.ok) return [];
        const data = await resp.json();
        let children = data.children || [];
        // 目录树同样遵循「隐藏文件 / 系统文件」开关
        children = children.filter(c => {
            const a = c.attrs || {};
            if (!showSystem && a.system) return false;
            if (!showHidden && (a.hidden || String(c.name).startsWith('.'))) return false;
            return true;
        });
        treeCache[path] = children;
        return treeCache[path];
    } catch (e) { return []; }
}

async function loadTreeNode(path) {
    const children = await loadTree(path);
    expandedNodes[path] = true;
    renderTreeNodes(path, children);
}

// ================================================================
// 排序与搜索
// ================================================================
function sortFiles(sortKey) {
    let list = [...fileList];
    const dirs = list.filter(f => f.is_dir);
    const files = list.filter(f => !f.is_dir);
    const [field, order] = sortKey.split('-');
    const cmp = (a, b) => {
        let va, vb;
        if (field === 'name') { va = a.name.toLowerCase(); vb = b.name.toLowerCase(); }
        else if (field === 'size') { va = a.size; vb = b.size; }
        else { va = a.modified; vb = b.modified; }
        if (va < vb) return order === 'asc' ? -1 : 1;
        if (va > vb) return order === 'asc' ? 1 : -1;
        return 0;
    };
    dirs.sort(cmp);
    files.sort(cmp);
    filteredList = [...dirs, ...files];
    applySearchFilter();
}

function applySearchFilter() {
    const kw = (document.getElementById('searchInput').value || '').toLowerCase();
    let filtered = kw ? filteredList.filter(f => f.name.toLowerCase().includes(kw)) : [...filteredList];
    if (typeFilter !== 'all') {
        filtered = filtered.filter(f => getFileCategory(f.ext, f.is_dir) === typeFilter);
    }
    // 按文件属性过滤：隐藏文件（Windows 隐藏位 / Unix 点文件）、系统文件
    filtered = filtered.filter(f => {
        const a = f.attrs || {};
        if (!showSystem && a.system) return false;
        if (!showHidden && (a.hidden || String(f.name).startsWith('.'))) return false;
        return true;
    });
    selectedRowIndex = -1;
    renderFiles(filtered);
    updateStatusBar({ files: filtered });
}

// ================================================================
// 渲染 — 详情列表
// ================================================================
function buildItemPath(name) {
    if (currentPath === '/') return '/' + name;
    return currentPath + '/' + name;
}

/**
 * 把后端返回的 attrs（hidden / system / readonly）整理成展示用信息
 */
function attrInfo(f) {
    const a = (f && f.attrs) || {};
    // Unix 下没有隐藏属性位，按点文件惯例判定；Windows 上两者取并集
    const isDotfile = String((f && f.name) || '').startsWith('.');
    const hidden = !!a.hidden || isDotfile;
    const parts = [];
    if (hidden) parts.push(t('attrHidden'));
    if (a.system) parts.push(t('attrSystem'));
    if (a.readonly) parts.push(t('attrReadonly'));
    return {
        hidden: hidden,
        system: !!a.system,
        readonly: !!a.readonly,
        title: parts.join(' · ')
    };
}

/**
 * 生成名称装饰：隐藏文件灰显并加 (*)，系统文件加 SYS 徽标，只读加锁
 */
function nameFlags(f) {
    const ai = attrInfo(f);
    const cls = [];
    let prefix = '';
    if (ai.hidden) { cls.push('is-hidden'); prefix = '(*) '; }
    if (ai.system) cls.push('is-system');
    let badge = '';
    if (ai.system) badge += `<span class="attr-badge" title="${escapeHtml(t('attrSystem'))}">SYS</span>`;
    if (ai.readonly) badge += `<i class="fas fa-lock attr-lock" title="${escapeHtml(t('attrReadonly'))}"></i>`;
    return { cls: cls.join(' '), prefix, badge, title: ai.title };
}

function renderDetailTable(files) {
    const headers = [
        { key: 'name', label: t('name'), cls: 'col-name' },
        { key: 'modified', label: t('date'), cls: 'col-date' },
        { key: 'ext', label: t('type'), cls: 'col-type' },
        { key: 'size', label: t('size'), cls: 'col-size' }
    ];
    let html = '<table class="detail-table"><thead><tr>';
    headers.forEach(h => {
        const sorted = currentSortKey.startsWith(h.key) ? ' sorted' : '';
        const arrow = currentSortKey === h.key + '-asc' ? '▲' : currentSortKey === h.key + '-desc' ? '▼' : '';
        html += `<th class="${h.cls}${sorted}" data-sort="${h.key}">${h.label}<span class="sort-arrow">${arrow}</span></th>`;
    });
    html += '<th class="col-actions"></th></tr></thead><tbody>';

    files.forEach(f => {
        const itemPath = buildItemPath(f.name);
        const encodedPath = encodeURIComponent(itemPath);
        const flags = nameFlags(f);
        const sizeStr = f.is_dir ? '' : formatSize(f.size);
        const typeStr = f.is_dir ? t('folder') : (f.ext ? t('fileType', {ext: f.ext.toUpperCase()}) : t('file'));
        const downloadLink = f.is_dir ? '' : `/api/download?path=${encodedPath}`;
        const imgThumbExts = ['jpg','jpeg','png','gif','webp','svg'];
        const isImageThumb = !f.is_dir && f.ext && imgThumbExts.includes(f.ext.toLowerCase());
        const iconHtml = isImageThumb
            ? `<img src="/files${encodeURI(itemPath)}" loading="lazy" style="width:20px;height:20px;object-fit:cover;border-radius:3px;vertical-align:middle;" alt="">`
            : fileIconHtml(f.ext, f.is_dir);
        const rowCls = [f.access_denied ? 'denied' : '', flags.cls].filter(Boolean).join(' ');
        html += `<tr data-path="${escapeHtml(itemPath)}" data-isdir="${f.is_dir ? '1' : '0'}" data-ext="${escapeHtml(f.ext || '')}"${rowCls ? ` class="${rowCls}"` : ''}>
            <td><div class="name-cell">${iconHtml}<span class="fname"${flags.title ? ` title="${escapeHtml(flags.title)}"` : ''}>${flags.prefix}${escapeHtml(f.name)}</span>${flags.badge}${f.access_denied ? ' <i class="fas fa-lock" style="color:var(--warning);"></i>' : ''}</div></td>
            <td>${f.modified ? formatTime(f.modified) : '—'}</td>
            <td>${typeStr}</td>
            <td style="text-align:right;">${sizeStr}</td>
            <td style="text-align:center;">${downloadLink ? `<a href="${downloadLink}" class="dl-link" data-download="1" title="${t('download')}"><i class="fas fa-download"></i></a><button class="dl-link copy-link" data-copy="${downloadLink}" title="${t('copyLink')}" style="border:none;background:none;cursor:pointer;color:var(--text-secondary);padding:4px 8px;border-radius:4px;"><i class="fas fa-link"></i></button>` : ''}</td>
        </tr>`;
    });
    html += '</tbody></table>';
    return html;
}

function toggleSort(key) {
    const newOrder = (currentSortKey === key + '-asc') ? 'desc' : 'asc';
    currentSortKey = key + '-' + newOrder;
    sortFiles(currentSortKey);
}

// ================================================================
// 渲染 — 图标网格
// ================================================================
function renderIconGrid(files) {
    let html = '<div class="icon-grid">';
    files.forEach(f => {
        const itemPath = buildItemPath(f.name);
        const flags = nameFlags(f);
        const encodedItemPath = encodeURIComponent(itemPath);
        const cardDownloadLink = f.is_dir ? '' : `/api/download?path=${encodedItemPath}`;
        const isImgCard = !f.is_dir && f.ext && ['jpg','jpeg','png','gif','webp','svg'].includes(f.ext.toLowerCase());
        const cardIconHtml = isImgCard
            ? `<img src="/files${encodeURI(itemPath)}" loading="lazy" style="width:100%;height:120px;object-fit:cover;border-radius:6px;" alt="">`
            : `<div class="card-icon">${fileIconHtml(f.ext, f.is_dir)}</div>`;
        const cardCls = flags.cls ? ` ${flags.cls}` : '';
        html += `<div class="icon-card${cardCls}" data-path="${escapeHtml(itemPath)}" data-isdir="${f.is_dir ? '1' : '0'}" data-ext="${escapeHtml(f.ext || '')}">
            ${cardIconHtml}
            <div class="card-name"${flags.title ? ` title="${escapeHtml(flags.title)}"` : ''}>${flags.prefix}${escapeHtml(f.name)}${flags.badge}</div>
            <div class="card-meta">
                ${f.is_dir ? '' : `<span>${formatSize(f.size)}</span>`}
                ${f.modified ? `<span>${formatTime(f.modified).slice(0,10)}</span>` : ''}
            </div>
            ${cardDownloadLink ? `<button class="dl-link copy-link" data-copy="${cardDownloadLink}" title="${t('copyLink')}" style="border:1px solid var(--border);background:var(--bg-hover);color:var(--text-secondary);cursor:pointer;padding:3px 10px;border-radius:12px;font-size:12px;margin-top:4px;"><i class="fas fa-link"></i> ${t('copyLink')}</button>` : ''}
        </div>`;
    });
    html += '</div>';
    return html;
}

// ================================================================
// 渲染 — 文件列表分发
// ================================================================
function renderFiles(files) {
    const area = document.getElementById('file-area');
    if (!files || files.length === 0) {
        const kw = document.getElementById('searchInput').value;
        area.innerHTML = `<div class="empty-state"><i class="fas fa-folder-open"></i><p>${kw ? t('noMatch') : t('empty')}</p></div>`;
        return;
    }
    area.innerHTML = viewMode === 'details' ? renderDetailTable(files) : renderIconGrid(files);
}

// ================================================================
// 渲染 — 面包屑
// ================================================================
function renderBreadcrumb(cPath) {
    const el = document.getElementById('breadcrumb');
    const parts = cPath.split('/').filter(p => p.length > 0);
    let html = `<a href="#" data-nav="/"><i class="fas fa-home"></i></a>`;
    let acc = '';
    parts.forEach((p, i) => {
        acc += '/' + p;
        const isLast = i === parts.length - 1;
        html += ` <span class="sep"><i class="fas fa-chevron-right"></i></span> `;
        html += `<a href="#" data-nav="${escapeHtml(acc)}"${isLast ? ' class="current"' : ''}>${escapeHtml(p)}</a>`;
    });
    el.innerHTML = html;
}

// ================================================================
// 渲染 — 目录树
// ================================================================
async function renderFullTree(path) {
    path = normalizePath(path);
    const container = document.getElementById('tree-container');
    expandAllAncestors(path);
    const rootChildren = await loadTree('/', true);
    container.innerHTML = '';
    renderTreeNodeDOM(container, '/', 'Root', rootChildren, 0, true);
    await expandPathInTree(path);
}

/**
 * 确保 path 所在的一整条链路在树里都展开，并高亮当前目录
 *
 * 逐级 loadTreeNode，渲染时子节点才真正带上 has_children 与层级缩进，
 * 解决「只能展开一层、更深的层级点不开」的问题。
 */
async function expandPathInTree(path) {
    const container = document.getElementById('tree-container');
    if (!container) return;
    expandedNodes['/'] = true;

    const segs = normalizePath(path).split('/').filter(Boolean);
    let nodePath = '';
    for (const seg of segs) {
        nodePath += '/' + seg;
        const np = normalizePath(nodePath);
        const node = container.querySelector(`[data-treepath="${CSS.escape(np)}"]`);
        if (!node) break;  // 父级还没渲染出来，等下次刷新
        await loadTreeNode(np);
        const childrenDiv = node.nextElementSibling;
        if (childrenDiv && childrenDiv.classList.contains('tree-children')) {
            childrenDiv.classList.remove('collapsed');
        }
        const chevron = node.querySelector('.chevron');
        if (chevron) {
            chevron.classList.add('expanded');
            chevron.style.visibility = '';
        }
    }

    // 高亮当前目录
    const activePath = normalizePath(path);
    container.querySelectorAll('.tree-node').forEach(n => {
        const on = n.getAttribute('data-treepath') === activePath;
        n.classList.toggle('active', on);
        if (n.getAttribute('data-treeisdir') !== '0') {
            const icon = n.querySelector('.node-icon i');
            // 只有 Font Awesome 图标有「打开」变体，FIV 的 SVG 图标不切换
            if (icon && /fa-folder/.test(icon.className)) {
                icon.className = 'fas fa-folder' + (on ? '-open' : '');
            }
        }
    });
}

function expandAllAncestors(path) {
    const segs = path.split('/').filter(Boolean);
    let p = '';
    segs.forEach(s => {
        p += '/' + s;
        expandedNodes[normalizePath(p)] = true;
    });
}

function renderTreeNodeDOM(parent, nodePath, name, children, depth, mayHaveKids, isDir = true, ext = '', attrs = null) {
    const hasKids = isDir && ((children && children.length > 0) || mayHaveKids === true);
    const isExpanded = isDir && !!expandedNodes[nodePath];
    const isActive = currentPath === nodePath || (nodePath === '/' && currentPath === '/');
    const a0 = attrs || {};
    // 与列表保持一致：点文件在 Windows 上没有隐藏位也算隐藏
    const a = {
        hidden: !!a0.hidden || String(name).startsWith('.'),
        system: !!a0.system,
        readonly: !!a0.readonly
    };
    const flagCls = [a.hidden ? 'is-hidden' : '', a.system ? 'is-system' : ''].filter(Boolean).join(' ');

    const nodeDiv = document.createElement('div');
    nodeDiv.className = 'tree-node' + (isActive ? ' active' : '') + (isDir ? '' : ' tree-file') + (flagCls ? ' ' + flagCls : '');
    nodeDiv.style.paddingLeft = (12 + depth * 16) + 'px';
    nodeDiv.setAttribute('data-treepath', nodePath);
    if (!isDir) {
        nodeDiv.setAttribute('data-treeisdir', '0');
        nodeDiv.setAttribute('data-treeext', ext || '');
    }
    if (a.hidden || a.system || a.readonly) {
        const tips = [];
        if (a.hidden) tips.push(t('attrHidden'));
        if (a.system) tips.push(t('attrSystem'));
        if (a.readonly) tips.push(t('attrReadonly'));
        nodeDiv.title = tips.join(' · ');
    }

    const iconHtml = fileIconHtml(ext, isDir);

    nodeDiv.innerHTML = `
        <span class="chevron${isExpanded ? ' expanded' : ''}"${hasKids ? '' : ' style="visibility:hidden;"'}>
            <i class="fas fa-chevron-right"></i>
        </span>
        <span class="node-icon">${iconHtml}</span>
        <span class="node-name">${escapeHtml(nodePath === '/' ? t('rootDir') : name)}</span>
    `;

    parent.appendChild(nodeDiv);

    const childrenDiv = document.createElement('div');
    childrenDiv.className = 'tree-children' + (isExpanded ? '' : ' collapsed');
    if (isExpanded && children && children.length > 0) {
        children.forEach(c => {
            const childIsDir = c.is_dir !== false;
            renderTreeNodeDOM(childrenDiv, normalizePath(c.path), c.name, [], depth + 1,
                c.has_children, childIsDir, c.ext, c.attrs);
        });
    }
    parent.appendChild(childrenDiv);
}

function renderTreeNodes(path, children) {
    const container = document.getElementById('tree-container');
    const existing = container.querySelector(`[data-treepath="${CSS.escape(path)}"]`);
    if (!existing) return;
    let childrenDiv = existing.nextElementSibling;
    if (!childrenDiv || !childrenDiv.classList.contains('tree-children')) {
        childrenDiv = document.createElement('div');
        childrenDiv.className = 'tree-children';
        existing.parentNode.insertBefore(childrenDiv, existing.nextElementSibling);
    }
    childrenDiv.innerHTML = '';
    children.forEach(c => {
        const childIsDir = c.is_dir !== false;
        renderTreeNodeDOM(childrenDiv, normalizePath(c.path), c.name, [], _getNodeDepth(existing) + 1,
            c.has_children, childIsDir, c.ext, c.attrs);
    });
    childrenDiv.classList.remove('collapsed');
    const chevron = existing.querySelector('.chevron');
    if (chevron) {
        chevron.classList.add('expanded');
        chevron.style.visibility = children.length > 0 ? '' : 'hidden';
    }
}

function _getNodeDepth(node) {
    const m = (node.style.paddingLeft || '').match(/\d+/);
    return m ? Math.floor((parseInt(m[0]) - 12) / 16) : 0;
}

// ================================================================
// README 自动渲染
// ================================================================
async function checkReadme(files, path) {
    const readmeFile = files.find(f => f.name.toLowerCase() === 'readme.md' && !f.is_dir);
    const existing = document.getElementById('readme-panel');
    if (!readmeFile) { if (existing) existing.remove(); return; }
    try {
        const encoded = encodeURIComponent(path === '/' ? '/README.md' : path + '/README.md');
        const resp = await fetch('/api/preview?path=' + encoded);
        if (!resp.ok) return;
        const text = await resp.text();
        if (typeof marked !== 'undefined' && !marked._sanitizeConfigured) {
            marked.use({ renderer: { html: () => '' } });
            marked._sanitizeConfigured = true;
        }
        const mdHtml = typeof marked !== 'undefined' ? marked.parse(text) : '<pre>' + escapeHtml(text) + '</pre>';
        const panel = document.createElement('div');
        panel.id = 'readme-panel';
        panel.style.cssText = 'margin:8px 4px;padding:16px;background:var(--bg-surface);border:1px solid var(--border);border-radius:8px;';
        panel.innerHTML = '<details open><summary style="cursor:pointer;font-weight:600;margin-bottom:8px;color:var(--text-secondary);"><i class="fas fa-markdown"></i> README.md</summary><div class="markdown-body" style="max-width:900px;">' + mdHtml + '</div></details>';
        if (existing) existing.remove();
        document.getElementById('file-area').appendChild(panel);
    } catch (e) { /* 静默忽略 */ }
}

async function updateDirSize(path) {
    try {
        const resp = await fetch('/api/dirsize?path=' + encodeURIComponent(path));
        if (!resp.ok) return;
        const data = await resp.json();
        const el = document.getElementById('dirSizeText');
        if (el) el.textContent = formatSize(data.size);
    } catch (e) {}
}

// ================================================================
// 状态栏
// ================================================================
function updateStatusBar(data) {
    const files = data.files || [];
    const dirCount = files.filter(f => f.is_dir).length;
    const fileCount = files.filter(f => !f.is_dir).length;
    document.getElementById('statusText').textContent =
        t('statusCount', {count: files.length, dirs: dirCount, files: fileCount});
    document.getElementById('statusPathText').textContent = currentPath;
}

function updateStatusBarForI18n() {
    const files = filteredList;
    const dirCount = files.filter(f => f.is_dir).length;
    const fileCount = files.filter(f => !f.is_dir).length;
    document.getElementById('statusText').textContent =
        t('statusCount', {count: files.length, dirs: dirCount, files: fileCount});
    document.getElementById('statusPathText').textContent = currentPath;
}

// ================================================================
// 预览
// ================================================================
// ---------- HTML 文件预览（渲染 / 源码 / 新标签页） ----------

/**
 * 把虚拟路径转成 /files/ 直链。
 * 逐个路径段编码，保证中文、空格、# 等字符不会破坏 URL，
 * 同时保留目录层级，让页面里的相对资源（css/js/img）能正常加载。
 */
function filesUrl(path) {
    const segs = String(path).split('/').filter(s => s !== '');
    return '/files/' + segs.map(encodeURIComponent).join('/');
}

async function renderHtmlPreview(encodedPath, path, mode) {
    const previewDiv = document.getElementById('previewContent');
    const fileUrl = filesUrl(path);
    mode = mode === 'source' ? 'source' : 'render';

    previewDiv.innerHTML = '<div class="html-preview">'
        + '<div class="preview-toolbar">'
        + '<button class="seg-btn' + (mode === 'render' ? ' active' : '') + '" data-html-mode="render"><i class="fas fa-eye"></i> ' + t('renderMode') + '</button>'
        + '<button class="seg-btn' + (mode === 'source' ? ' active' : '') + '" data-html-mode="source"><i class="fas fa-code"></i> ' + t('sourceMode') + '</button>'
        + '<button class="seg-btn" data-html-refresh title="' + t('refresh') + '"><i class="fas fa-rotate"></i></button>'
        + '<a class="seg-btn" href="' + fileUrl + '" target="_blank" rel="noopener"><i class="fas fa-up-right-from-square"></i> ' + t('openInNewTab') + '</a>'
        + '<span class="preview-note">' + t('htmlNote') + '</span>'
        + '</div>'
        + (mode === 'render'
            ? '<iframe class="html-frame" id="htmlFrame" src="' + fileUrl + '" referrerpolicy="no-referrer"></iframe>'
            : '<div id="htmlSource"><p style="padding:16px;color:var(--text-muted);"><i class="fas fa-spinner fa-pulse"></i></p></div>')
        + '</div>';

    // 切换渲染 / 源码
    previewDiv.querySelectorAll('[data-html-mode]').forEach(btn => {
        btn.onclick = () => renderHtmlPreview(encodedPath, path, btn.dataset.htmlMode);
    });

    // 重新加载（绕过浏览器缓存）
    const refreshBtn = previewDiv.querySelector('[data-html-refresh]');
    if (refreshBtn) {
        refreshBtn.onclick = () => {
            const frame = document.getElementById('htmlFrame');
            if (frame) {
                frame.src = fileUrl + (fileUrl.includes('?') ? '&' : '?') + '_t=' + Date.now();
            } else {
                renderHtmlPreview(encodedPath, path, 'source');
            }
        };
    }

    if (mode === 'source') {
        const box = document.getElementById('htmlSource');
        try {
            const resp = await fetch('/api/preview?path=' + encodedPath);
            if (!resp.ok) throw new Error('读取失败');
            const text = await resp.text();
            const code = (typeof hljs !== 'undefined')
                ? hljs.highlight(text, { language: 'xml' }).value
                : escapeHtml(text);
            box.innerHTML = '<pre style="padding:16px;"><code>' + code + '</code></pre>';
        } catch (e) {
            box.innerHTML = '<p style="color:var(--danger);padding:16px;">' + t('codeFail') + '</p>';
        }
    }
}

async function previewFile(encodedPath, ext) {
    const path = decodeURIComponent(encodedPath);
    selectedFile = { path, encodedPath, ext };
    document.getElementById('previewTitle').innerText = path.split('/').pop() || t('preview');
    document.getElementById('downloadBtn').href = '/api/download?path=' + encodedPath;
    const copyBtn = document.getElementById('previewCopyBtn');
    copyBtn.onclick = (e) => { e.preventDefault(); copyDownloadLink(encodedPath); };
    const previewDiv = document.getElementById('previewContent');
    previewDiv.innerHTML = '<i class="fas fa-spinner fa-pulse" style="font-size:2rem;"></i>';

    const codeExts = ['py','js','ts','jsx','tsx','json','css','xml','yaml','yml','conf','ini','sh','bat','cmd','sql','java','c','cpp','h','rs','go','rb','php'];
    const textExts = ['txt','log','csv','md'];
    const imgExts = ['jpg','jpeg','png','gif','webp','bmp','svg'];
    const videoExts = ['mp4','webm','mkv','avi','mov','flv'];
    const audioExts = ['mp3','wav','ogg','aac','flac'];
    ext = (ext || '').toLowerCase();

    if (ext === 'zip' || ext === 'rar' || ext === '7z') {
        if (ext !== 'zip') {
            previewDiv.innerHTML = '<div style="text-align:center;color:var(--text-muted);"><i class="fas fa-file-zipper" style="font-size:3rem;"></i><p style="margin-top:1rem;">' + t('zipOnly') + '</p></div>';
            document.getElementById('previewModal').classList.add('active');
            return;
        }
        try {
            const resp = await fetch('/api/zip?path=' + encodedPath);
            if (!resp.ok) throw new Error('ZIP 读取失败');
            const data = await resp.json();
            renderZipBrowser(data, encodedPath, '');
        } catch (e) {
            previewDiv.innerHTML = '<p style="color:var(--danger);">' + t('zipFail') + '</p>';
        }
    } else if (ext === 'pdf') {
        previewDiv.innerHTML = '<iframe src="/api/preview?path=' + encodedPath + '" style="width:100%;height:70vh;border:none;border-radius:8px;"></iframe>';
    } else if (ext === 'md') {
        try {
            const resp = await fetch('/api/preview?path=' + encodedPath);
            if (!resp.ok) throw new Error('预览失败');
            const text = await resp.text();
            if (typeof marked !== 'undefined' && !marked._sanitizeConfigured) {
                marked.use({ renderer: { html: () => '' } });
                marked._sanitizeConfigured = true;
            }
            const mdHtml = typeof marked !== 'undefined' ? marked.parse(text) : '<pre>' + escapeHtml(text) + '</pre>';
            previewDiv.innerHTML = '<div class="markdown-body" style="max-width:900px;margin:0 auto;padding:16px;">' + mdHtml + '</div>';
        } catch (e) {
            previewDiv.innerHTML = '<p style="color:var(--danger);">' + t('mdFail') + '</p>';
        }
    } else if (ext === 'html' || ext === 'htm') {
        renderHtmlPreview(encodedPath, path, 'render');
    } else if (codeExts.includes(ext)) {
        try {
            const resp = await fetch('/api/preview?path=' + encodedPath);
            if (!resp.ok) throw new Error('预览失败');
            const text = await resp.text();
            let highlighted;
            if (typeof hljs !== 'undefined') {
                const langMap = { py:'python', js:'javascript', ts:'typescript', jsx:'javascript', tsx:'typescript',
                    sh:'bash', bat:'dos', cmd:'dos', yml:'yaml', conf:'ini', rs:'rust', rb:'ruby' };
                const lang = langMap[ext] || ext;
                highlighted = hljs.highlight(text, { language: lang }).value;
            } else {
                highlighted = escapeHtml(text);
            }
            previewDiv.innerHTML = '<pre style="padding:16px;"><code>' + highlighted + '</code></pre>';
        } catch (e) {
            previewDiv.innerHTML = '<p style="color:var(--danger);">' + t('codeFail') + '</p>';
        }
    } else if (textExts.includes(ext)) {
        try {
            const resp = await fetch('/api/preview?path=' + encodedPath);
            if (!resp.ok) throw new Error('预览失败');
            const text = await resp.text();
            previewDiv.innerHTML = '<pre>' + escapeHtml(text) + '</pre>';
        } catch (e) {
            previewDiv.innerHTML = '<p style="color:var(--danger);">' + t('textFail') + '</p>';
        }
    } else if (imgExts.includes(ext)) {
        // SVG 走 /files/ 直链（/api/preview 为防 XSS 会把 SVG 当附件下载）
        const imgSrc = ext === 'svg' ? filesUrl(path) : '/api/preview?path=' + encodedPath;
        previewDiv.innerHTML = '<img src="' + imgSrc + '" alt="preview">';
    } else if (videoExts.includes(ext)) {
        previewDiv.innerHTML = '<video controls><source src="/api/preview?path=' + encodedPath + '" type="video/' + (ext === 'mkv' ? 'mp4' : ext) + '"></video>';
    } else if (audioExts.includes(ext)) {
        const audioFiles = fileList.filter(f => !f.is_dir && f.ext && audioExts.includes(f.ext.toLowerCase()));
        const curIdx = audioFiles.findIndex(f => (currentPath === '/' ? '/' + f.name : currentPath + '/' + f.name) === path);
        let playlistHtml = '';
        if (audioFiles.length > 1) {
            playlistHtml = '<div style="margin-top:12px;padding:8px;background:var(--bg-app);border-radius:8px;font-size:12px;">'
                + '<div style="font-weight:600;margin-bottom:6px;color:var(--text-secondary);"><i class="fas fa-list"></i> ' + t('playlist', {count: audioFiles.length}) + '</div>';
            audioFiles.forEach((af, i) => {
                const afPath = (currentPath === '/' ? '/' + af.name : currentPath + '/' + af.name);
                const afEncoded = encodeURIComponent(afPath);
                playlistHtml += '<div style="padding:3px 8px;cursor:pointer;border-radius:4px;' + (i === curIdx ? 'background:var(--accent-dim);color:var(--accent);' : '') + '" onclick="previewFile(\'' + afEncoded + '\', \'' + (af.ext || '') + '\')">'
                    + (i === curIdx ? '<i class="fas fa-play"></i> ' : '') + escapeHtml(af.name) + '</div>';
            });
            playlistHtml += '</div>';
        }
        previewDiv.innerHTML = '<audio controls autoplay><source src="/api/preview?path=' + encodedPath + '" type="audio/' + ext + '"></audio>' + playlistHtml;
    } else {
        previewDiv.innerHTML = '<div style="text-align:center;color:var(--text-muted);">'
            + '<i class="fas fa-file" style="font-size:3rem;"></i>'
            + '<p style="margin-top:1rem;">' + t('unsupported') + '</p>'
            + '<p style="margin-top:0.5rem;font-size:13px;">' + t('forcePreviewHint') + '</p>'
            + '<div style="margin-top:14px;display:flex;gap:8px;justify-content:center;flex-wrap:wrap;">'
            + '<button class="force-preview-btn" data-force="text"><i class="fas fa-file-lines"></i> ' + t('previewAsText') + '</button>'
            + '<button class="force-preview-btn" data-force="video"><i class="fas fa-video"></i> ' + t('previewAsVideo') + '</button>'
            + '<button class="force-preview-btn" data-force="audio"><i class="fas fa-music"></i> ' + t('previewAsAudio') + '</button>'
            + '<button class="force-preview-btn" data-force="image"><i class="fas fa-image"></i> ' + t('previewAsImage') + '</button>'
            + '</div></div>';
    }
    document.getElementById('previewModal').classList.add('active');
}

// ---------- ZIP 压缩包浏览器 ----------
async function navigateZip(encodedPath, innerPath) {
    zipInnerPath = innerPath;
    const previewDiv = document.getElementById('previewContent');
    previewDiv.innerHTML = '<i class="fas fa-spinner fa-pulse" style="font-size:2rem;"></i>';
    try {
        const params = '/api/zip?path=' + encodedPath + (innerPath ? '&inner=' + encodeURIComponent(innerPath) : '');
        const resp = await fetch(params);
        if (!resp.ok) throw new Error('ZIP 读取失败');
        const data = await resp.json();
        renderZipBrowser(data, encodedPath, innerPath);
    } catch (e) {
        previewDiv.innerHTML = '<p style="color:var(--danger);">' + t('zipBrowseFail') + '</p>';
    }
}

function renderZipBrowser(data, encodedPath, innerPath) {
    zipEncodedPath = encodedPath;
    zipInnerPath = innerPath;
    const previewDiv = document.getElementById('previewContent');
    const zipName = decodeURIComponent(encodedPath).split('/').pop();

    let breadcrumbHtml = `<span style="font-size:13px;color:var(--text-secondary);"><i class="fas fa-file-zipper"></i> ${escapeHtml(zipName)}</span>`;
    if (innerPath) {
        const parts = innerPath.split('/');
        let acc = '';
        parts.forEach((p, i) => {
            acc += (acc ? '/' : '') + p;
            breadcrumbHtml += ` <span style="color:var(--text-muted);">/</span> `;
            if (i < parts.length - 1) {
                breadcrumbHtml += `<a href="#" data-zip-nav="${escapeHtml(acc)}" style="font-size:13px;">${escapeHtml(p)}</a>`;
            } else {
                breadcrumbHtml += `<span style="font-size:13px;color:var(--text-primary);">${escapeHtml(p)}</span>`;
            }
        });
    }
    if (innerPath) {
        const parentInner = innerPath.split('/').slice(0, -1).join('/');
        breadcrumbHtml += ` <button data-zip-parent="${escapeHtml(parentInner)}" style="background:none;border:1px solid var(--border);color:var(--text-secondary);padding:2px 8px;border-radius:4px;cursor:pointer;margin-left:8px;font-size:12px;"><i class="fas fa-level-up-alt fa-rotate-90"></i> ${t('zipParentUp')}</button>`;
    }

    const children = data.children || [];
    let tableHtml = `<table class="zip-table" style="width:100%;border-collapse:collapse;margin-top:12px;"><thead><tr style="border-bottom:2px solid var(--border);">
        <th style="text-align:left;padding:6px 12px;font-size:12px;color:var(--text-secondary);">${t('name')}</th>
        <th style="text-align:right;padding:6px 12px;font-size:12px;color:var(--text-secondary);width:100px;">${t('zipSizeLabel')}</th>
        <th style="text-align:center;padding:6px 12px;font-size:12px;color:var(--text-secondary);width:80px;">${t('actions')}</th>
    </tr></thead><tbody>`;

    children.forEach(c => {
        const itemInner = innerPath ? innerPath + '/' + c.name : c.name;
        const icon = c.is_dir ? 'fa-folder' : getFileIcon((c.name.split('.').pop() || '').toLowerCase(), false);
        tableHtml += `<tr class="zip-row" data-zip-nav="${escapeHtml(itemInner)}">
            <td style="padding:6px 12px;">
                <i class="fas ${icon}" style="width:18px;color:var(--text-secondary);"></i> ${escapeHtml(c.name)}
            </td>
            <td style="text-align:right;padding:6px 12px;font-size:12px;color:var(--text-secondary);">${c.is_dir ? '—' : formatSize(c.size)}</td>
            <td style="text-align:center;padding:6px 12px;">
                ${!c.is_dir ? `<a href="/api/zip-download?path=${encodedPath}&inner=${encodeURIComponent(itemInner)}" data-zip-dl="1" style="color:var(--accent);"><i class="fas fa-download"></i></a>` : ''}
            </td>
        </tr>`;
    });
    tableHtml += '</tbody></table>';

    if (children.length === 0) {
        tableHtml += '<p style="text-align:center;color:var(--text-muted);padding:20px;">' + t('zipEmpty') + '</p>';
    }

    previewDiv.innerHTML = `
        <div class="zip-browser" style="width:100%;">
            <div style="margin-bottom:12px;display:flex;align-items:center;gap:8px;flex-wrap:wrap;">${breadcrumbHtml}</div>
            ${tableHtml}
        </div>`;
}

function closePreview() {
    document.getElementById('previewModal').classList.remove('active');
    document.getElementById('previewContent').innerHTML = '';
    selectedFile = null;
    zipEncodedPath = '';
    zipInnerPath = '';
}

async function forcePreviewAs(encodedPath, mode) {
    const previewDiv = document.getElementById('previewContent');
    previewDiv.innerHTML = '<i class="fas fa-spinner fa-pulse" style="font-size:2rem;"></i>';

    switch (mode) {
        case 'text':
            try {
                const resp = await fetch('/api/preview?path=' + encodedPath);
                if (!resp.ok) throw new Error('预览失败');
                const text = await resp.text();
                previewDiv.innerHTML = '<pre>' + escapeHtml(text) + '</pre>';
            } catch (e) {
                previewDiv.innerHTML = '<p style="color:var(--danger);">' + t('textFail') + '</p>';
            }
            break;
        case 'video':
            previewDiv.innerHTML = '<video controls autoplay><source src="/api/preview?path=' + encodedPath + '" type="video/mp4"></video>';
            break;
        case 'audio':
            previewDiv.innerHTML = '<audio controls autoplay><source src="/api/preview?path=' + encodedPath + '"></audio>';
            break;
        case 'image':
            previewDiv.innerHTML = '<img src="/api/preview?path=' + encodedPath + '" alt="preview">';
            break;
    }
}

async function copyDownloadLink(encodedPath) {
    const url = location.origin + '/api/download?path=' + encodedPath;
    try {
        await navigator.clipboard.writeText(url);
        const btn = document.getElementById('previewCopyBtn');
        const orig = btn.innerHTML;
        btn.innerHTML = '<i class="fas fa-check"></i> ' + t('copied');
        setTimeout(() => { btn.innerHTML = orig; }, 1500);
    } catch (e) {
        const input = document.createElement('input');
        input.value = url;
        document.body.appendChild(input);
        input.select();
        document.execCommand('copy');
        document.body.removeChild(input);
    }
}

// ================================================================
// 视图切换
// ================================================================
function toggleView() {
    viewMode = viewMode === 'details' ? 'icons' : 'details';
    localStorage.setItem('fserver_viewMode', viewMode);
    updateViewButton();
    applySearchFilter();
}
function updateViewButton() {
    const btn = document.getElementById('btnViewToggle');
    btn.innerHTML = viewMode === 'details'
        ? '<i class="fas fa-th-large"></i><span class="ribbon-label">' + t('viewIcons') + '</span>'
        : '<i class="fas fa-th-list"></i><span class="ribbon-label">' + t('viewList') + '</span>';
}
updateViewButton();

// ================================================================
// 侧边栏切换
// ================================================================
function toggleSidebar() {
    document.getElementById('sidebar').classList.toggle('collapsed');
    if (window.innerWidth <= 768) {
        document.getElementById('mobile-overlay').classList.toggle('active');
    }
}

// ================================================================
// 服务器信息面板
// ================================================================
function openInfoPanel() {
    loadServerInfo();
    document.getElementById('info-panel').classList.add('open');
    document.getElementById('info-overlay').classList.add('active');
}
function closeInfoPanel() {
    document.getElementById('info-panel').classList.remove('open');
    document.getElementById('info-overlay').classList.remove('active');
}

/** 设置面板在「折叠（只有选项）/展开（左导航 + 右选项）」之间切换 */
function toggleInfoExpand(forceExpanded) {
    const panel = document.getElementById('info-panel');
    const expand = forceExpanded === undefined ? !panel.classList.contains('expanded') : forceExpanded;
    panel.classList.toggle('expanded', expand);
    localStorage.setItem('fserver_infoExpanded', expand);
}

/** 展开态下点击左侧导航：只显示对应分组 */
function showInfoPane(paneId) {
    document.querySelectorAll('#info-nav .nav-item').forEach(item => {
        item.classList.toggle('active', item.dataset.pane === paneId);
    });
    document.querySelectorAll('#info-body .info-pane').forEach(pane => {
        pane.classList.toggle('active', pane.id === paneId);
    });
    const body = document.getElementById('info-body');
    if (body) body.scrollTop = 0;
}

async function loadServerInfo() {
    try {
        const resp = await fetch('/api/server-info');
        if (!resp.ok) throw new Error('HTTP ' + resp.status);
        serverInfo = await resp.json();
        document.getElementById('qrImage').src = '/api/qr?url=' + encodeURIComponent(serverInfo.qr_url);
        document.getElementById('qrUrlText').textContent = serverInfo.qr_url;
        renderAccessUrls(serverInfo.access_urls, serverInfo.qr_url);
        document.getElementById('cfgPort').value = serverInfo.port;
        fillHostSelect(serverInfo.host, serverInfo.local_ips);
        document.getElementById('cfgNotice').style.display = 'none';
        const langSelect = document.getElementById('cfgLang');
        if (langSelect) langSelect.value = lang;
        const themeSelect = document.getElementById('cfgTheme');
        if (themeSelect) themeSelect.value = theme;
        const hiddenSelect = document.getElementById('cfgShowHidden');
        if (hiddenSelect) hiddenSelect.value = showHidden ? '1' : '0';
        const systemSelect = document.getElementById('cfgShowSystem');
        if (systemSelect) systemSelect.value = showSystem ? '1' : '0';
        const iconSelect = document.getElementById('cfgIconStyle');
        if (iconSelect) iconSelect.value = iconStyle;
        const treeFilesSelect = document.getElementById('cfgTreeFiles');
        if (treeFilesSelect) treeFilesSelect.value = treeShowFiles ? '1' : '0';
        const aboutVersion = document.getElementById('aboutVersion');
        if (aboutVersion && serverInfo.version) {
            aboutVersion.textContent = 'LAN File Server v' + serverInfo.version;
        }
        document.getElementById('prefsNotice').style.display = 'none';
    } catch (e) {
        console.error('加载服务器信息失败:', e);
    }
}

function renderAccessUrls(urls, activeUrl) {
    const container = document.getElementById('accessUrlList');
    let html = '';
    urls.forEach(u => {
        const active = u === activeUrl;
        html += `<div class="url-row${active ? ' active' : ''}" data-qr-url="${escapeHtml(u)}">
            <i class="fas fa-globe" style="font-size:12px;flex-shrink:0;"></i>
            <span class="url-ip">${escapeHtml(u)}</span>
            ${active ? '<i class="fas fa-qrcode url-badge" title="当前二维码地址"></i>' : ''}
            <button class="url-copy-btn" data-copy="${escapeHtml(u)}" title="${t('copy')}"><i class="fas fa-copy"></i></button>
        </div>`;
    });
    container.innerHTML = html;
}

function fillHostSelect(currentHost, ips) {
    const select = document.getElementById('cfgHost');
    let html = `<option value="0.0.0.0"${currentHost === '0.0.0.0' ? ' selected' : ''}>${t('allInterfaces')}</option>`;
    ips.forEach(ip => {
        const label = ip === currentHost ? ' selected' : '';
        html += `<option value="${escapeHtml(ip)}"${label}>${escapeHtml(ip)}（${t('onlyThisAddr')}）</option>`;
    });
    if (currentHost !== '0.0.0.0' && !ips.includes(currentHost)) {
        html += `<option value="${escapeHtml(currentHost)}" selected>${escapeHtml(currentHost)}</option>`;
    }
    select.innerHTML = html;
}

function showCfgNotice(msg, isError) {
    const el = document.getElementById('cfgNotice');
    el.textContent = msg;
    el.className = 'notice-box' + (isError ? ' error' : '');
    el.style.display = 'block';
    if (!isError) {
        setTimeout(() => { el.style.display = 'none'; }, 8000);
    }
}

async function saveServerConfig() {
    const port = parseInt(document.getElementById('cfgPort').value, 10);
    const host = document.getElementById('cfgHost').value;

    if (!Number.isInteger(port) || port < 1 || port > 65535) {
        showCfgNotice(t('invalidPort'), true); return;
    }
    try {
        const resp = await fetch('/api/server-config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ host, port })
        });
        const data = await resp.json();
        if (!resp.ok) {
            showCfgNotice(data.error || t('saveFail'), true);
            return;
        }
        showCfgNotice(t('savedRestart'), false);
    } catch (e) {
        showCfgNotice(t('saveFail'), true);
    }
}

// ---------- 客户端偏好保存（立即生效，无需重启）----------
function showPrefsNotice(msg, isError) {
    const el = document.getElementById('prefsNotice');
    el.textContent = msg;
    el.className = 'notice-box' + (isError ? ' error' : '');
    el.style.display = 'block';
    if (!isError) {
        setTimeout(() => { el.style.display = 'none'; }, 3000);
    }
}

function saveLocalPrefs() {
    const newLang = document.getElementById('cfgLang').value;
    const newTheme = document.getElementById('cfgTheme').value;
    const newIconStyle = document.getElementById('cfgIconStyle').value;
    const newShowHidden = document.getElementById('cfgShowHidden').value === '1';
    const newShowSystem = document.getElementById('cfgShowSystem').value === '1';
    const newTreeFiles = document.getElementById('cfgTreeFiles').value === '1';

    localStorage.setItem('fserver_lang', newLang);
    localStorage.setItem('fserver_theme', newTheme);
    localStorage.setItem('fserver_iconStyle', newIconStyle);
    localStorage.setItem('fserver_showHidden', newShowHidden);
    localStorage.setItem('fserver_showSystem', newShowSystem);
    localStorage.setItem('fserver_treeShowFiles', newTreeFiles);

    if (newLang !== lang) {
        lang = newLang;
        applyLanguage();
    }
    if (newTheme !== theme) {
        theme = newTheme;
        applyTheme();
    }

    const iconChanged = newIconStyle !== iconStyle;
    const visibilityChanged = newShowHidden !== showHidden || newShowSystem !== showSystem;

    if (iconChanged) {
        iconStyle = newIconStyle;
        window.iconStyle = iconStyle;
    }
    if (newShowHidden !== showHidden) {
        showHidden = newShowHidden;
        const hiddenBtn = document.getElementById('btnHiddenToggle');
        if (hiddenBtn) {
            hiddenBtn.innerHTML = showHidden
                ? '<i class="fas fa-eye"></i><span class="ribbon-label">' + t('hide') + '</span>'
                : '<i class="fas fa-eye-slash"></i><span class="ribbon-label">' + t('hide') + '</span>';
        }
    }
    showSystem = newShowSystem;

    // 图标风格或可见性变化：列表重绘 + 目录树重建
    if (iconChanged || visibilityChanged) {
        applySearchFilter();
        treeCache = {};
        renderFullTree(currentPath);
    }

    if (newTreeFiles !== treeShowFiles) {
        treeShowFiles = newTreeFiles;
        // 缓存里只有目录结构，切换后必须整棵树重建
        treeCache = {};
        renderFullTree(currentPath);
    }

    showPrefsNotice(t('prefsSaved'), false);
}

// ================================================================
// 文件上传（由 window.SERVER_CONFIG.allowUpload 控制）
// ================================================================
function initUpload() {
    const ribbon = document.getElementById('ribbon');
    const uploadGroup = document.createElement('div');
    uploadGroup.className = 'ribbon-group';
    uploadGroup.innerHTML = '<button id="btnUpload" title="' + t('upload') + '"><i class="fas fa-upload"></i><span class="ribbon-label">' + t('upload') + '</span></button>';
    ribbon.insertBefore(uploadGroup, ribbon.firstChild);

    const fileInput = document.createElement('input');
    fileInput.type = 'file';
    fileInput.multiple = true;
    fileInput.style.display = 'none';
    document.body.appendChild(fileInput);

    document.getElementById('btnUpload').addEventListener('click', () => fileInput.click());
    fileInput.addEventListener('change', () => {
        for (const file of fileInput.files) uploadFile(file);
        fileInput.value = '';
    });

    const fileArea = document.getElementById('file-area');
    fileArea.addEventListener('dragover', e => { e.preventDefault(); fileArea.style.outline = '2px dashed var(--accent)'; });
    fileArea.addEventListener('dragleave', () => { fileArea.style.outline = ''; });
    fileArea.addEventListener('drop', e => {
        e.preventDefault();
        fileArea.style.outline = '';
        for (const file of e.dataTransfer.files) uploadFile(file);
    });
}

async function uploadFile(file) {
    const formData = new FormData();
    formData.append('file', file);
    const toast = document.createElement('div');
    toast.style.cssText = 'position:fixed;bottom:20px;right:20px;background:var(--bg-elevated);border:1px solid var(--border);border-radius:8px;padding:12px 20px;z-index:2000;box-shadow:var(--shadow);';
    toast.textContent = t('uploading', {name: file.name});
    document.body.appendChild(toast);
    try {
        const resp = await fetch('/api/upload?path=' + encodeURIComponent(currentPath), { method: 'POST', body: formData });
        if (resp.ok) {
            toast.innerHTML = '<i class="fas fa-check" style="color:var(--success);"></i> ' + t('uploadSuccess');
        } else {
            const err = await resp.json();
            toast.innerHTML = '<i class="fas fa-times" style="color:var(--danger);"></i> ' + (err.error || t('uploadFail'));
        }
    } catch (e) {
        toast.innerHTML = '<i class="fas fa-times" style="color:var(--danger);"></i> ' + t('uploadFail');
    }
    setTimeout(() => toast.remove(), 3000);
    refreshCurrent();
}

// ================================================================
// 事件绑定（DOM 就绪后执行）
// ================================================================
function bindAllEvents() {
    document.getElementById('btnLang').addEventListener('click', toggleLang);
    document.getElementById('btnTheme').addEventListener('click', toggleTheme);
    document.getElementById('btnRefresh').addEventListener('click', refreshCurrent);
    document.getElementById('btnBack').addEventListener('click', navigateUp);
    document.getElementById('btnHistoryBack').addEventListener('click', historyBack);
    document.getElementById('btnHistoryForward').addEventListener('click', historyForward);
    document.getElementById('btnViewToggle').addEventListener('click', toggleView);
    document.getElementById('btnSidebarToggle').addEventListener('click', toggleSidebar);
    document.getElementById('btnCollapseTree').addEventListener('click', () => {
        expandedNodes = { '/': true };  // 折叠全部后仍保留根节点展开
        treeCache = {};
        renderFullTree(currentPath);
    });
    // 服务器信息面板
    document.getElementById('btnInfo').addEventListener('click', openInfoPanel);
    document.getElementById('btnCloseInfo').addEventListener('click', closeInfoPanel);
    document.getElementById('info-overlay').addEventListener('click', closeInfoPanel);
    // 设置面板：展开/收起左侧导航 + 导航切换分组
    document.getElementById('btnInfoExpand').addEventListener('click', () => toggleInfoExpand());
    document.getElementById('info-nav').addEventListener('click', (e) => {
        const item = e.target.closest('.nav-item');
        if (item && item.dataset.pane) showInfoPane(item.dataset.pane);
    });
    if (localStorage.getItem('fserver_infoExpanded') === 'true') toggleInfoExpand(true);
    document.getElementById('btnSaveConfig').addEventListener('click', saveServerConfig);
    document.getElementById('btnSavePrefs').addEventListener('click', saveLocalPrefs);
    document.getElementById('btnCopyQrUrl').addEventListener('click', () => {
        const url = document.getElementById('qrUrlText').textContent;
        if (url && url !== '—') {
            navigator.clipboard.writeText(url).then(() => {
                const btn = document.getElementById('btnCopyQrUrl');
                const orig = btn.innerHTML;
                btn.innerHTML = '<i class="fas fa-check"></i> ' + t('copied');
                setTimeout(() => { btn.innerHTML = orig; }, 1500);
            }).catch(() => {});
        }
    });
    // 访问地址列表委托
    document.getElementById('accessUrlList').addEventListener('click', function(e) {
        const copyBtn = e.target.closest('[data-copy]');
        if (copyBtn) {
            e.stopPropagation();
            const url = copyBtn.getAttribute('data-copy');
            navigator.clipboard.writeText(url).then(() => {
                const orig = copyBtn.innerHTML;
                copyBtn.innerHTML = '<i class="fas fa-check"></i>';
                setTimeout(() => { copyBtn.innerHTML = orig; }, 1200);
            }).catch(() => {});
            return;
        }
        const row = e.target.closest('[data-qr-url]');
        if (row) {
            const qrUrl = row.getAttribute('data-qr-url');
            document.getElementById('qrImage').src = '/api/qr?url=' + encodeURIComponent(qrUrl);
            document.getElementById('qrUrlText').textContent = qrUrl;
            // 切换高亮，标出当前二维码指向的地址
            document.querySelectorAll('#accessUrlList .url-row').forEach(r => {
                const on = r === row;
                r.classList.toggle('active', on);
                const old = r.querySelector('.url-badge');
                if (on && !old) {
                    const i = document.createElement('i');
                    i.className = 'fas fa-qrcode url-badge';
                    i.title = '当前二维码地址';
                    r.insertBefore(i, r.querySelector('.url-copy-btn'));
                } else if (!on && old) {
                    old.remove();
                }
            });
        }
    });
    // 复制当前页链接
    document.getElementById('btnCopyLink').addEventListener('click', () => {
        const url = location.origin + location.pathname + '#' + currentPath;
        navigator.clipboard.writeText(url).then(() => {
            const btn = document.getElementById('btnCopyLink');
            const orig = btn.innerHTML;
            btn.innerHTML = '<i class="fas fa-check"></i> ' + t('copied');
            setTimeout(() => { btn.innerHTML = orig; }, 1500);
        }).catch(() => {});
    });
    // 类型过滤
    document.getElementById('typeFilterGroup').addEventListener('click', function(e) {
        const chip = e.target.closest('.type-chip');
        if (!chip) return;
        this.querySelectorAll('.type-chip').forEach(c => c.classList.remove('active'));
        chip.classList.add('active');
        typeFilter = chip.getAttribute('data-type');
        applySearchFilter();
    });
    // 隐藏文件切换
    document.getElementById('btnHiddenToggle').addEventListener('click', function() {
        showHidden = !showHidden;
        localStorage.setItem('fserver_showHidden', showHidden);
        this.innerHTML = showHidden
            ? '<i class="fas fa-eye"></i><span class="ribbon-label">' + t('hide') + '</span>'
            : '<i class="fas fa-eye-slash"></i><span class="ribbon-label">' + t('hide') + '</span>';
        applySearchFilter();
    });
    // 最近访问
    document.getElementById('btnRecentDirs').addEventListener('click', function(e) {
        e.stopPropagation();
        const dd = document.getElementById('recentDropdown');
        if (dd.style.display === 'block') { dd.style.display = 'none'; return; }
        let html = '';
        if (recentDirs.length === 0) {
            html = '<div style="padding:12px;color:var(--text-muted);font-size:12px;">' + t('noHistory') + '</div>';
        } else {
            recentDirs.forEach(d => {
                html += `<div data-nav="${escapeHtml(d)}" style="padding:8px 12px;cursor:pointer;font-size:13px;border-bottom:1px solid var(--border);" onmouseover="this.style.background='var(--bg-hover)'" onmouseout="this.style.background=''"><i class="fas fa-folder" style="color:var(--accent);margin-right:6px;"></i>${escapeHtml(d)}</div>`;
            });
        }
        dd.innerHTML = html;
        dd.style.display = 'block';
    });
    document.getElementById('recentDirsGroup').addEventListener('click', function(e) {
        const navItem = e.target.closest('[data-nav]');
        if (navItem) {
            document.getElementById('recentDropdown').style.display = 'none';
            navigateTo(navItem.getAttribute('data-nav'));
        }
    });
    document.addEventListener('click', function() {
        document.getElementById('recentDropdown').style.display = 'none';
    });
    // 搜索
    document.getElementById('searchInput').addEventListener('input', debounce(applySearchFilter, 200));
    // 文件区域点击委托
    document.getElementById('file-area').addEventListener('click', function(e) {
        const copyBtn = e.target.closest('[data-copy]');
        if (copyBtn) {
            e.stopPropagation();
            const url = location.origin + copyBtn.getAttribute('data-copy');
            navigator.clipboard.writeText(url).then(() => {
                const orig = copyBtn.innerHTML;
                copyBtn.innerHTML = '<i class="fas fa-check"></i>';
                setTimeout(() => { copyBtn.innerHTML = orig; }, 1200);
            }).catch(() => {});
            return;
        }
        const th = e.target.closest('[data-sort]');
        if (th) {
            toggleSort(th.getAttribute('data-sort'));
            return;
        }
        if (e.target.closest('[data-download]')) return;
        const row = e.target.closest('[data-path]');
        if (!row) return;
        const path = row.getAttribute('data-path');
        const isDir = row.getAttribute('data-isdir') === '1';
        if (isDir) {
            navigateTo(path);
        } else {
            previewFile(encodeURIComponent(path), row.getAttribute('data-ext') || '');
        }
    });
    // 面包屑点击委托
    document.getElementById('breadcrumb').addEventListener('click', function(e) {
        const link = e.target.closest('[data-nav]');
        if (!link) return;
        e.preventDefault();
        navigateTo(link.getAttribute('data-nav'));
    });
    // 目录树点击委托
    document.getElementById('tree-container').addEventListener('click', async function(e) {
        const node = e.target.closest('.tree-node');
        if (!node) return;
        const nodePath = node.getAttribute('data-treepath');
        if (!nodePath) return;
        if (e.target.closest('.chevron')) {
            const chevron = node.querySelector('.chevron');
            const childrenDiv = node.nextElementSibling;
            if (!childrenDiv || !childrenDiv.classList.contains('tree-children')) return;
            const isCollapsed = childrenDiv.classList.contains('collapsed');
            if (isCollapsed) {
                await loadTreeNode(nodePath);
                childrenDiv.classList.remove('collapsed');
                chevron.classList.add('expanded');
                chevron.style.visibility = '';
            } else {
                childrenDiv.classList.add('collapsed');
                chevron.classList.remove('expanded');
                delete expandedNodes[nodePath];
            }
            return;
        }
        // 树里的文件节点：直接预览
        if (node.getAttribute('data-treeisdir') === '0') {
            previewFile(encodeURIComponent(nodePath), node.getAttribute('data-treeext') || '');
            if (window.innerWidth <= 768) toggleSidebar();
            return;
        }
        navigateTo(nodePath);
        if (window.innerWidth <= 768) toggleSidebar();
    });
    // 预览模态框委托
    document.getElementById('previewContent').addEventListener('click', function(e) {
        const forceBtn = e.target.closest('[data-force]');
        if (forceBtn && selectedFile) {
            e.preventDefault();
            forcePreviewAs(selectedFile.encodedPath, forceBtn.getAttribute('data-force'));
            return;
        }
        if (e.target.closest('[data-zip-dl]')) return;
        const navEl = e.target.closest('[data-zip-nav]');
        if (navEl && zipEncodedPath) {
            e.preventDefault();
            navigateZip(zipEncodedPath, navEl.getAttribute('data-zip-nav'));
            return;
        }
        const parentBtn = e.target.closest('[data-zip-parent]');
        if (parentBtn && zipEncodedPath) {
            navigateZip(zipEncodedPath, parentBtn.getAttribute('data-zip-parent'));
            return;
        }
    });
    // 预览模态框关闭
    document.getElementById('previewModal').addEventListener('click', function(e) {
        if (e.target === this) closePreview();
    });
    // 移动端遮罩
    document.getElementById('mobile-overlay').addEventListener('click', toggleSidebar);
    // 浏览器前进/后退
    window.addEventListener('popstate', function() {
        const path = pathFromHash();
        if (path !== currentPath) {
            currentPath = path;
            const existingIdx = historyStack.lastIndexOf(path);
            if (existingIdx >= 0) {
                historyIdx = existingIdx;
            } else {
                historyStack.push(path);
                historyIdx = historyStack.length - 1;
            }
            updateHistoryButtons();
            loadFiles(path);
        }
    });
    // 侧边栏拖拽调节
    const resizer = document.getElementById('sidebar-resizer');
    let resizing = false;
    resizer.addEventListener('mousedown', (e) => {
        resizing = true;
        resizer.classList.add('resizing');
        document.body.style.cursor = 'col-resize';
    });
    document.addEventListener('mousemove', (e) => {
        if (!resizing) return;
        const newWidth = Math.max(180, Math.min(500, e.clientX));
        document.getElementById('sidebar').style.width = newWidth + 'px';
    });
    document.addEventListener('mouseup', () => {
        if (resizing) {
            resizing = false;
            resizer.classList.remove('resizing');
            document.body.style.cursor = '';
        }
    });
    // 键盘快捷键
    document.addEventListener('keydown', function(e) {
        if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;
        // Alt+← / Alt+→ 走应用内历史（浏览器历史不再记录目录层级，避免刷满历史）
        if (e.altKey && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
            e.preventDefault();
            if (e.key === 'ArrowLeft') historyBack(); else historyForward();
            return;
        }
        const area = document.getElementById('file-area');
        const rows = area.querySelectorAll('[data-path]');
        switch (e.key) {
            case 'Backspace': navigateUp(); break;
            case 'F5': e.preventDefault(); refreshCurrent(); break;
            case 'Escape': closePreview(); closeInfoPanel(); selectedRowIndex = -1; updateRowSelection(); break;
            case 'ArrowUp':
                e.preventDefault();
                if (rows.length === 0) break;
                selectedRowIndex = selectedRowIndex <= 0 ? rows.length - 1 : selectedRowIndex - 1;
                updateRowSelection();
                break;
            case 'ArrowDown':
                e.preventDefault();
                if (rows.length === 0) break;
                selectedRowIndex = selectedRowIndex >= rows.length - 1 ? 0 : selectedRowIndex + 1;
                updateRowSelection();
                break;
            case 'ArrowLeft':
                e.preventDefault();
                navigateUp();
                break;
            case 'Enter':
                if (selectedRowIndex >= 0 && selectedRowIndex < rows.length) {
                    const row = rows[selectedRowIndex];
                    const path = row.getAttribute('data-path');
                    const isDir = row.getAttribute('data-isdir') === '1';
                    if (isDir) { navigateTo(path); }
                    else { previewFile(encodeURIComponent(path), row.getAttribute('data-ext') || ''); }
                }
                break;
            case 'f': case 'F': if (e.ctrlKey || e.metaKey) {
                e.preventDefault();
                document.getElementById('searchInput').focus();
            } break;
            case 'b': case 'B': if (e.ctrlKey || e.metaKey) {
                e.preventDefault(); toggleSidebar();
            } break;
        }
    });
}

function updateRowSelection() {
    const area = document.getElementById('file-area');
    area.querySelectorAll('.selected').forEach(el => el.classList.remove('selected'));
    if (selectedRowIndex < 0) return;
    const rows = area.querySelectorAll('[data-path]');
    if (selectedRowIndex >= rows.length) { selectedRowIndex = rows.length - 1; }
    if (selectedRowIndex < rows.length) {
        rows[selectedRowIndex].classList.add('selected');
        rows[selectedRowIndex].scrollIntoView({ block: 'nearest' });
    }
}

// ================================================================
// 初始化
// ================================================================
window.onload = async function() {
    const startPath = pathFromHash();
    currentPath = startPath;
    historyStack = [startPath];
    historyIdx = 0;
    updateHistoryButtons();

    // 绑定所有事件
    bindAllEvents();

    await loadFiles(startPath);
    await renderFullTree(startPath);
    injectI18n();

    // 初始化语言按钮标签和 HTML lang 属性
    const langBtn = document.getElementById('btnLang');
    if (langBtn) langBtn.innerHTML = `<i class="fas fa-language"></i> ${LANG_LABELS[lang] || lang}`;
    document.documentElement.lang = { zh: 'zh-CN', en: 'en', ja: 'ja' }[lang] || 'zh-CN';

    // PWA Service Worker（每次加载主动检查更新，避免旧 JS/CSS 被缓存住）
    if ('serviceWorker' in navigator) {
        navigator.serviceWorker.register('/static/sw.js')
            .then((reg) => { reg.update().catch(() => {}); })
            .catch(() => {});
    }

    connectSSE();

    // 文件上传（运行时检查服务端配置）
    if (window.SERVER_CONFIG && window.SERVER_CONFIG.allowUpload) {
        initUpload();
    }
};
