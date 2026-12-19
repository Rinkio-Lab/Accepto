// i18n.js — 国际化运行时
// 依赖：三个语言文件 (zh.js, en.js, ja.js) 必须先加载
// 提供：i18n 对象、t() 翻译函数、语言切换、静态文本注入

// ---------- 合并语言包 ----------
const i18n = {
    zh: window.I18N_ZH || {},
    en: window.I18N_EN || {},
    ja: window.I18N_JA || {}
};

// ---------- 语言切换常量 ----------
const LANG_CYCLE = ['zh', 'en', 'ja'];
const LANG_LABELS = { zh: '中', en: 'EN', ja: '日' };

// ---------- 翻译函数（支持 {key} 参数插值）----------
function t(key, params) {
    let s = (i18n[lang] && i18n[lang][key]) || i18n.zh[key] || key;
    if (params) {
        Object.keys(params).forEach(k => {
            s = s.replace(new RegExp('\\{' + k + '\\}', 'g'), String(params[k]));
        });
    }
    return s;
}

// ---------- 语言切换（三语循环：zh → en → ja → zh）----------
function toggleLang() {
    const idx = LANG_CYCLE.indexOf(lang);
    lang = LANG_CYCLE[(idx + 1) % LANG_CYCLE.length];
    localStorage.setItem('fserver_lang', lang);
    applyLanguage();
}

// ---------- 无刷新应用语言 ----------
function applyLanguage() {
    // 更新 HTML lang 属性
    document.documentElement.lang = { zh: 'zh-CN', en: 'en', ja: 'ja' }[lang] || 'zh-CN';
    // 更新页面标题
    document.title = t('title');
    // 更新语言按钮标签
    const langBtn = document.getElementById('btnLang');
    if (langBtn) langBtn.innerHTML = `<i class="fas fa-language"></i> ${LANG_LABELS[lang] || lang}`;
    // 注入静态 HTML 元素的翻译
    injectI18n();
    // 重新渲染动态内容
    if (typeof fileList !== 'undefined' && fileList.length > 0) {
        sortFiles(currentSortKey);  // 重新排序 + 渲染文件列表
        renderBreadcrumb(currentPath);
    }
    if (typeof updateStatusBarForI18n === 'function') {
        updateStatusBarForI18n();
    }
    // 更新目录树（如果有展开节点）
    if (typeof expandedNodes !== 'undefined' && Object.keys(expandedNodes).length > 0) {
        renderFullTree(currentPath);
    }
    // 更新信息面板（如果打开）
    if (typeof serverInfo !== 'undefined' && serverInfo) {
        renderAccessUrls(serverInfo.access_urls);
        fillHostSelect(serverInfo.host, serverInfo.local_ips);
    }
}

// ---------- 静态 HTML 文本注入 ----------
function injectI18n() {
    document.querySelectorAll('[data-i18n]').forEach(el => {
        const key = el.getAttribute('data-i18n');
        const text = t(key);
        if (el.placeholder !== undefined) {
            el.placeholder = text;
        } else if (el.tagName === 'INPUT') {
            el.value = text;
        } else {
            el.textContent = text;
        }
    });
    // 更新 data-i18n-title 元素
    document.querySelectorAll('[data-i18n-title]').forEach(el => {
        el.textContent = t(el.getAttribute('data-i18n-title'));
    });
}
