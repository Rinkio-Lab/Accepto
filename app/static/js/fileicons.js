// fileicons.js — 文件图标主题（File Icon Vectors + Font Awesome 兜底）
// 图标资源在 /static/vendor/file-icon-vectors/，纯本地，离线可用。
window.FIV_ICON_NAMES = new Set(['3g2','3ga','3gp','7z','aa','aac','ac','accdb','accdt','adn','ai','aif','aifc','aiff','ait','amr','ani','apk','app','applescript','asax','asc','ascx','asf','ash','ashx','asmx','asp','aspx','asx','au','aup','avi','axd','aze','bak','bash','bat','bin','blank','bmp','bowerrc','bpg','browser','bz2','c','cab','cad','caf','cal','catalog','cd','cer','cfg','cfm','cfml','cgi','class','cmd','codekit','coffee','coffeelintignore','com','compile','conf','config','cpp','cptx','cr2','crdownload','crt','crypt','cs','csh','cson','csproj','css','csv','cue','dat','db','dbf','deb','dgn','dist','diz','dll','dmg','dng','doc','docb','docm','docx','dot','dotm','dotx','download','dpj','ds_store','dtd','dwg','dxf','editorconfig','el','enc','eot','eps','epub','eslintignore','exe','f4v','fax','fb2','fla','flac','flv','folder','gadget','gdp','gem','gif','gitattributes','gitignore','go','gpg','gz','h','handlebars','hbs','heic','hs','hsl','htm','html','ibooks','icns','ico','ics','idx','iff','ifo','image','img','in','indd','inf','ini','iso','j2','jar','java','jpe','jpeg','jpg','js','json','jsp','jsx','key','kf8','kmk','ksh','kup','less','lex','licx','lisp','lit','lnk','lock','log','lua','m','m2v','m3u','m3u8','m4','m4a','m4r','m4v','map','master','mc','md','mdb','mdf','me','mi','mid','midi','mk','mkv','mm','mo','mobi','mod','mov','mp2','mp3','mp4','mpa','mpd','mpe','mpeg','mpg','mpga','mpp','mpt','msi','msu','nef','nes','nfo','nix','npmignore','odb','ods','odt','ogg','ogv','ost','otf','ott','ova','ovf','p12','p7b','pages','part','pcd','pdb','pdf','pem','pfx','pgp','ph','phar','php','pkg','pl','plist','pm','png','po','pom','pot','potx','pps','ppsx','ppt','pptm','pptx','prop','ps','ps1','psd','psp','pst','pub','py','pyc','qt','ra','ram','rar','raw','rb','rdf','resx','retry','rm','rom','rpm','rsa','rss','rtf','ru','rub','sass','scss','sdf','sed','sh','sitemap','skin','sldm','sldx','sln','sol','sql','sqlite','step','stl','svg','swd','swf','swift','sys','tar','tcsh','tex','tfignore','tga','tgz','tif','tiff','tmp','torrent','ts','tsv','ttf','twig','txt','udf','vb','vbproj','vbs','vcd','vcs','vdi','vdx','vmdk','vob','vscodeignore','vsd','vss','vst','vsx','vtx','war','wav','wbk','webinfo','webm','webp','wma','wmf','wmv','woff','woff2','wps','wsf','xaml','xcf','xlm','xls','xlsm','xlsx','xlt','xltm','xltx','xml','xpi','xps','xrb','xsd','xsl','xspf','xz','yaml','yml','z','zip','zsh']);

(function () {
    // 图标主题：fa = Font Awesome（内置矢量字体，兜底），其余为 File Icon Vectors 的三套彩色图标
    const STYLE_CLASS = { classic: 'fiv-cla', vivid: 'fiv-viv', 'square-o': 'fiv-sqo' };

    // 文件名到图标名的兼容映射（图标库里没有的，走别名或 Font Awesome）
    const ALIAS = {
        htm: 'html', markdown: 'md', mjs: 'js', cjs: 'js', jsx: 'js', tsx: 'js', ts: 'js',
        jpeg: 'jpg', tif: 'tiff', yml: 'yaml', toml: 'txt', lock: 'txt', log: 'txt',
        woff2: 'woff', otf: 'ttf', ttf: 'ttf', heic: 'jpg', webp: 'webp'
    };

    function iconName(ext, isDir) {
        if (isDir) return 'folder';
        const e = String(ext || '').toLowerCase();
        if (!e) return '';
        const name = ALIAS[e] || e;
        return (window.FIV_ICON_NAMES && window.FIV_ICON_NAMES.has(name)) ? name : '';
    }

    /**
     * 生成文件图标 HTML
     * @param {string} ext 扩展名（不含点）
     * @param {boolean} isDir 是否目录
     * @param {string} extraClass 追加的 class
     */
    window.fileIconHtml = function (ext, isDir, extraClass) {
        const style = (window.iconStyle || 'vivid');
        const cls = STYLE_CLASS[style];
        const name = cls ? iconName(ext, isDir) : '';
        if (cls && name) {
            return '<span class="fiv ' + cls + ' fiv-icon-' + name + ' file-icon ' + (extraClass || '') + '" aria-hidden="true"></span>';
        }
        // Font Awesome 兜底（含未知扩展名、空扩展名）
        return '<i class="fas ' + getFileIcon(ext, isDir) + ' ' + (extraClass || '') + '"></i>';
    };
})();
