// utils.js — 工具函数集
// 纯函数，无 DOM 依赖，可被 app.js 安全调用

// ---------- 文件大小格式化 ----------
function formatSize(bytes) {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const units = ['B', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + units[i];
}

// ---------- 时间格式化（多 locale）----------
function formatTime(ts) {
    const d = new Date(ts * 1000);
    const localeMap = { zh: 'zh-CN', en: 'en-US', ja: 'ja-JP' };
    return d.toLocaleString(localeMap[lang] || 'zh-CN', {
        year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit', hour12: false
    });
}

// ---------- 文件图标映射 ----------
function getFileIcon(ext, isDir) {
    if (isDir) return 'fa-folder';
    if (!ext) return 'fa-file';
    const map = {
        'txt': 'fa-file-lines', 'md': 'fa-markdown', 'json': 'fa-code',
        'py': 'fa-python', 'js': 'fa-js', 'html': 'fa-html5', 'css': 'fa-css3',
        'jpg': 'fa-image', 'jpeg': 'fa-image', 'png': 'fa-image', 'gif': 'fa-image', 'webp': 'fa-image', 'svg': 'fa-image',
        'mp4': 'fa-video', 'mkv': 'fa-video', 'webm': 'fa-video',
        'mp3': 'fa-music', 'wav': 'fa-music', 'ogg': 'fa-music', 'flac': 'fa-music',
        'pdf': 'fa-file-pdf', 'zip': 'fa-file-zipper', 'rar': 'fa-file-zipper', '7z': 'fa-file-zipper',
        'doc': 'fa-file-word', 'docx': 'fa-file-word',
        'xls': 'fa-file-excel', 'xlsx': 'fa-file-excel',
        'ppt': 'fa-file-powerpoint', 'pptx': 'fa-file-powerpoint'
    };
    return map[ext.toLowerCase()] || 'fa-file';
}

// ---------- 文件类型分类 ----------
function getFileCategory(ext, isDir) {
    if (isDir) return 'folder';
    if (!ext) return 'other';
    const imgExts = ['jpg','jpeg','png','gif','webp','bmp','svg','ico'];
    const videoExts = ['mp4','webm','mkv','avi','mov','flv','wmv'];
    const audioExts = ['mp3','wav','ogg','aac','flac','wma'];
    const docExts = ['pdf','doc','docx','xls','xlsx','ppt','pptx','txt','md','csv','json','xml','html','css','js','py','log','yaml','yml'];
    const archiveExts = ['zip','rar','7z','tar','gz','bz2'];
    if (imgExts.includes(ext)) return 'image';
    if (videoExts.includes(ext)) return 'video';
    if (audioExts.includes(ext)) return 'audio';
    if (docExts.includes(ext)) return 'document';
    if (archiveExts.includes(ext)) return 'archive';
    return 'other';
}

// ---------- HTML 转义（防 XSS）----------
function escapeHtml(unsafe) {
    if (!unsafe) return '';
    return unsafe.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;').replace(/'/g, '&#039;')
        .replace(/`/g, '&#96;').replace(/\$\{/g, '&#36;{');
}

// ---------- 路径规范化 ----------
function normalizePath(path) {
    if (!path || path === '') return '/';
    let n = '/' + path.replace(/\\/g, '/').replace(/\/+/g, '/').replace(/^\/+|\/+$/g, '');
    return n || '/';
}

// ---------- 防抖 ----------
function debounce(fn, ms) {
    let t;
    return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}
