'use strict';
(() => {
  const STORAGE_LANG_KEY = 'omm.language';

  function readStoredLanguage() {
    try {
      const saved = window.localStorage.getItem(STORAGE_LANG_KEY);
      if (saved === 'en' || saved === 'zh-CN') return saved;
    } catch (_) {
      // Ignore storage failures
    }
    return 'zh-CN';
  }

  function writeStoredLanguage(lang) {
    try {
      window.localStorage.setItem(STORAGE_LANG_KEY, lang);
    } catch (_) {
      // Ignore storage failures
    }
  }

  const I18N = {
    'zh-CN': {
      'lang.aria': '界面语言',
      'lang.switchTip': '切换界面语言 (中文 / English)',
      'rail.targetGame': '目标游戏',
      'rail.switchGameAria': '切换目标游戏',
      'rail.workspace': '工作区',
      'rail.mainNavAria': '主导航',
      'rail.status': '运行状态',
      'rail.activeGame': '当前游戏',
      'rail.clientVerify': '客户端校验',
      'rail.stagedFiles': '已部署文件',
      'rail.footer': 'Offline MOD Manager · 狗屁王',
      'nav.mods': 'MOD 序列',
      'nav.paths': '路径与配置',
      'nav.about': '适配器与关于',
      'status.pendingDetect': '待检测',
      'status.pendingConfig': '待配置',
      'status.ready': '就绪',
      'status.verified': '已校验',
      'status.error': '异常',
      'status.pathReady': '路径就绪',
      'status.verifyFailed': '校验未通过',
      'status.noExe': '未配置主程序',
      'status.hookReady': '{rev} · {count} Hook 就绪',
      'profile.label': '配置方案',
      'profile.defaultName': '默认配置',
      'profile.newTip': '新建或另存配置方案',
      'profile.delTip': '删除当前配置方案',
      'profile.promptTitle': '新建 / 另存配置方案',
      'profile.promptPlaceholder': '例如：蕾雯测试套 / 纯净对比',
      'cmd.noTargetDir': '未配置部署目录',
      'cmd.stagedPrefix': '已部署',
      'cmd.stagedSuffix': '项',
      'cmd.hookAria': '挂载模式',
      'hook.off': '关闭',
      'hook.observe': '观察',
      'hook.apply': '精确挂载',
      'cmd.importBtn': '导入包/文件',
      'cmd.openDirBtn': '打开 MOD 目录',
      'cmd.restoreBtn': '清空还原原装',
      'cmd.restoreTip': '清理管理器已部署的 MOD 文件',
      'cmd.applyBtn': '应用部署',
      'cmd.launchBtn': '启动游戏',
      'cmd.stopBtn': '结束本局',
      'lib.title': '加载序列',
      'lib.priorityHint': '从上到下 · 优先级递减',
      'lib.searchPlaceholder': '搜索名称、包名、角色或作者',
      'lib.searchAria': '搜索 MOD',
      'lib.statusFilterAria': '状态筛选',
      'lib.categoryAria': 'MOD 分类',
      'lib.modListAria': 'MOD 加载顺序',
      'lib.dragHint': '拖动手柄调整顺序并自动保存，也可直接拖入文件导入。',
      'filter.all': '全部',
      'filter.enabled': '已启用',
      'filter.conflict': '有冲突',
      'cat.all': '全部',
      'cat.newBtn': '+ 新建分类',
      'cat.promptTitle': '新建分类标签',
      'cat.promptPlaceholder': '输入分类名，如：特效 / 语音',
      'empty.noMatchTitle': '没有匹配的 MOD',
      'empty.noMatchDesc': '尝试更换搜索关键词、分类或启用状态。',
      'empty.clearFilter': '清除筛选',
      'empty.repoTitle': 'MOD 仓库为空',
      'empty.repoDesc': '将 ZIP、RAR、7Z 压缩包、文件夹或完整三件套拖入窗口，即可开始导入。',
      'empty.importAction': '导入 MOD',
      'mod.dragTip': '按住拖动调整加载优先级',
      'mod.toggleTip': '启用或停用',
      'mod.enabled': '已启用',
      'mod.disabled': '未启用',
      'mod.enableAction': '启用',
      'mod.disableAction': '停用',
      'mod.badgeConflict': '冲突',
      'mod.badgeOverride': '覆盖',
      'mod.hashOk': 'SHA256 核验通过',
      'mod.hashErr': '文件异常',
      'conflicts.title': '冲突与覆盖',
      'conflicts.prefixBlock': '阻塞 · ',
      'conflicts.prefixWarn': '覆盖 · ',
      'insp.titleDefault': 'MOD 详情',
      'insp.openDirTip': '打开此 MOD 的仓库目录',
      'insp.deleteTip': '删除此 MOD',
      'insp.emptyTitle': '尚未选择 MOD',
      'insp.emptyDesc': '从加载序列中选择一个 MOD，即可查看预览与编辑信息。',
      'insp.previewAlt': 'MOD 预览图',
      'insp.previewAltNamed': '{name} 预览图',
      'insp.noPreview': '暂无预览图',
      'insp.loadingPreview': '正在载入预览图…',
      'insp.badPreview': '预览图不可用',
      'insp.changePreview': '更换预览图',
      'insp.saveBtn': '保存信息',
      'insp.filesHeading': '文件与 SHA256 校验',
      'insp.noHash': '未提供哈希',
      'field.displayName': '显示名称',
      'field.category': '分类',
      'field.author': '作者',
      'field.authorPlaceholder': '未填写',
      'field.version': '版本',
      'field.targetChar': '目标角色',
      'field.charPlaceholder': '如：蕾雯',
      'field.targetSlot': '目标槽位',
      'field.slotPlaceholder': '如：056',
      'field.notes': '简介与备注',
      'field.notesShort': '简介',
      'field.notesPlaceholder': '记录安装说明、适配版本或其他备注…',
      'field.optCharPlaceholder': '可选，如：蕾雯',
      'field.optSlotPlaceholder': '可选，如：056',
      'cfg.gameHeading': '{game} 路径与部署设置',
      'cfg.exeLabel': '游戏主程序',
      'cfg.pickExe': '选择主程序',
      'cfg.targetLabel': 'MOD 部署目录',
      'cfg.pickDir': '选择目录',
      'cfg.openDir': '打开',
      'cfg.libLabel': '本地 MOD 仓库',
      'cfg.openLib': '打开仓库',
      'cfg.launchEntryLabel': '隔离启动入口（选启动器根目录后将自动识别主程序与 UserDir\\Saved\\Paks）',
      'cfg.pickEntry': '选择入口',
      'cfg.orderPrefixTitle': '部署文件优先级前缀',
      'cfg.orderPrefixDesc': '根据加载顺序添加 <code>999_</code> 至 <code>001_</code> 前缀，适用于按文件名排序加载的游戏。',
      'cfg.appearanceTitle': '外观与缩放',
      'cfg.langTitle': '界面语言 / Language',
      'cfg.langDesc': '切换简体中文或 English 界面，右上角也可随时一键切换。',
      'cfg.themeTitle': '界面主题',
      'cfg.themeDesc': '选择适合当前环境的界面配色。',
      'cfg.themeDark': '深色',
      'cfg.themeLight': '浅色',
      'cfg.zoomTitle': '界面缩放',
      'cfg.zoomDesc': '调整文字、控件与整体布局大小。',
      'cfg.unselected': '未选择',
      'cfg.unconfigured': '未配置',
      'about.author': '狗屁王',
      'about.adaptersTitle': '游戏适配器',
      'update.title': '软件更新',
      'update.current': '当前版本',
      'update.latest': '最新版本',
      'update.notes': '更新内容',
      'update.check': '检查更新',
      'update.apply': '一键更新并重启',
      'update.idle': '尚未检查',
      'update.checking': '正在检查更新…',
      'update.currentStatus': '已是最新版本',
      'update.available': '发现新版本 v{version}',
      'update.preparing': '正在下载并验证更新…',
      'update.restarting': '正在重启管理器…',
      'update.offline': '暂时无法检查更新',
      'update.gameRunning': '请先退出游戏再更新',
      'update.invalid': '更新包验证失败',
      'update.changed': '发布版本已变化，请重新检查',
      'update.failed': '更新失败，请稍后重试',
      'update.success': '已成功更新至 v{version}！',
      'update.rollback': '更新失败，已恢复原版本',
      'update.recovery': '更新未完成，需要恢复',
      'update.readOnly': '当前安装目录不可写',
      'update.noSpace': '磁盘空间不足',
      'update.dev': '开发目录仅支持检查更新',
      'drop.title': '释放以导入 MOD',
      'drop.desc': '支持 ZIP、RAR、7Z、文件夹及完整三件套文件',
      'import.title': '确认导入 MOD',
      'import.discard': '放弃',
      'import.commit': '确认入库',
      'import.manifest': '自带清单',
      'import.auto': '自动识别',
      'prompt.defaultTitle': '新建',
      'prompt.defaultPlaceholder': '请输入名称…',
      'common.cancel': '取消',
      'common.confirm': '确定',
      'common.unknownGame': '未知游戏',
      'common.noGameSelected': '未选择游戏',
      'launch.notRunning': '未运行',
      'launch.starting': '启动中…',
      'launch.hostStarted': '宿主已拉起 PID {pid}',
      'launch.gameStarted': '游戏运行中 PID {pid}',
      'launch.observerReady': '10/10 Hook 已注入，等待游戏读包',
      'launch.mountAccepted': '已放行挂载: {modId}',
      'launch.mountRejected': '挂载未通过: {modId}',
      'launch.stopping': '正在结束本局…',
      'launch.failed': '启动失败',
      'launch.exited': '已退出 (码 {code})',
      'toast.useImportBtn': '请使用“导入包/文件”按钮选择文件',
    },
    en: {
      'lang.aria': 'Language',
      'lang.switchTip': 'Switch UI Language (中文 / English)',
      'rail.targetGame': 'Target Game',
      'rail.switchGameAria': 'Switch target game',
      'rail.workspace': 'Workspace',
      'rail.mainNavAria': 'Primary navigation',
      'rail.status': 'Status',
      'rail.activeGame': 'Active Game',
      'rail.clientVerify': 'Client Check',
      'rail.stagedFiles': 'Staged Files',
      'rail.footer': 'Offline MOD Manager · Auth3r',
      'nav.mods': 'MOD Order',
      'nav.paths': 'Paths & Config',
      'nav.about': 'Adapters & About',
      'status.pendingDetect': 'Pending Check',
      'status.pendingConfig': 'Unconfigured',
      'status.ready': 'Ready',
      'status.verified': 'Verified',
      'status.error': 'Error',
      'status.pathReady': 'Path ready',
      'status.verifyFailed': 'Verification failed',
      'status.noExe': 'Executable not configured',
      'status.hookReady': '{rev} · {count} Hooks Ready',
      'profile.label': 'Profile',
      'profile.defaultName': 'Default',
      'profile.newTip': 'Create or save new profile',
      'profile.delTip': 'Delete current profile',
      'profile.promptTitle': 'Create / Save Profile',
      'profile.promptPlaceholder': 'e.g. Bunny Fix / Vanilla Baseline',
      'cmd.noTargetDir': 'Deploy directory not set',
      'cmd.stagedPrefix': 'Staged',
      'cmd.stagedSuffix': 'items',
      'cmd.hookAria': 'Hook Mode',
      'hook.off': 'Off',
      'hook.observe': 'Observe',
      'hook.apply': 'Mount Hook',
      'cmd.importBtn': 'Import Pack / Files',
      'cmd.openDirBtn': 'Open MOD Dir',
      'cmd.restoreBtn': 'Restore Clean',
      'cmd.restoreTip': 'Remove manager-deployed MOD files',
      'cmd.applyBtn': 'Apply & Deploy',
      'cmd.launchBtn': 'Launch Game',
      'cmd.stopBtn': 'Stop Session',
      'lib.title': 'Load Order',
      'lib.priorityHint': 'Top to Bottom · Higher Priority First',
      'lib.searchPlaceholder': 'Search name, package, character, or author',
      'lib.searchAria': 'Search MODs',
      'lib.statusFilterAria': 'Status filter',
      'lib.categoryAria': 'MOD categories',
      'lib.modListAria': 'MOD load order',
      'lib.dragHint': 'Drag handles to reorder and auto-save, or drop files anywhere to import.',
      'filter.all': 'All',
      'filter.enabled': 'Enabled',
      'filter.conflict': 'Conflicts',
      'cat.all': 'All',
      'cat.newBtn': '+ New Category',
      'cat.promptTitle': 'New Category Tag',
      'cat.promptPlaceholder': 'Enter category name, e.g. VFX / Audio',
      'empty.noMatchTitle': 'No Matching MODs',
      'empty.noMatchDesc': 'Try changing your search query, category, or status filter.',
      'empty.clearFilter': 'Clear Filters',
      'empty.repoTitle': 'MOD Library Is Empty',
      'empty.repoDesc': 'Drop a ZIP, RAR, 7Z archive, folder, or .pak/.utoc/.ucas set to import.',
      'empty.importAction': 'Import MOD',
      'mod.dragTip': 'Drag to reorder load priority',
      'mod.toggleTip': 'Enable or disable',
      'mod.enabled': 'Enabled',
      'mod.disabled': 'Disabled',
      'mod.enableAction': 'Enable',
      'mod.disableAction': 'Disable',
      'mod.badgeConflict': 'Conflict',
      'mod.badgeOverride': 'Override',
      'mod.hashOk': 'SHA256 verified',
      'mod.hashErr': 'File check failed',
      'conflicts.title': 'Conflicts & Overrides',
      'conflicts.prefixBlock': 'Blocking · ',
      'conflicts.prefixWarn': 'Override · ',
      'insp.titleDefault': 'MOD Details',
      'insp.openDirTip': 'Open this MOD folder in library',
      'insp.deleteTip': 'Delete this MOD',
      'insp.emptyTitle': 'No MOD Selected',
      'insp.emptyDesc': 'Select a MOD from the load order to preview and edit metadata.',
      'insp.previewAlt': 'MOD Preview',
      'insp.previewAltNamed': '{name} Preview',
      'insp.noPreview': 'No preview image',
      'insp.loadingPreview': 'Loading preview…',
      'insp.badPreview': 'Preview unavailable',
      'insp.changePreview': 'Change Preview',
      'insp.saveBtn': 'Save Metadata',
      'insp.filesHeading': 'Files & SHA256 Checksums',
      'insp.noHash': 'No hash',
      'field.displayName': 'Display Name',
      'field.category': 'Category',
      'field.author': 'Author',
      'field.authorPlaceholder': 'Unspecified',
      'field.version': 'Version',
      'field.targetChar': 'Character',
      'field.charPlaceholder': 'e.g. Serena',
      'field.targetSlot': 'Target Slot',
      'field.slotPlaceholder': 'e.g. 056',
      'field.notes': 'Description & Notes',
      'field.notesShort': 'Notes',
      'field.notesPlaceholder': 'Install notes, supported client builds, or comments…',
      'field.optCharPlaceholder': 'Optional, e.g. Serena',
      'field.optSlotPlaceholder': 'Optional, e.g. 056',
      'cfg.gameHeading': '{game} Paths & Deployment',
      'cfg.exeLabel': 'Game Executable',
      'cfg.pickExe': 'Select Executable',
      'cfg.targetLabel': 'MOD Deploy Directory',
      'cfg.pickDir': 'Select Folder',
      'cfg.openDir': 'Open',
      'cfg.libLabel': 'Local MOD Library',
      'cfg.openLib': 'Open Library',
      'cfg.launchEntryLabel': 'Isolated Launch Entry (Selecting launcher root auto-detects EXE & UserDir\\Saved\\Paks)',
      'cfg.pickEntry': 'Select Entry',
      'cfg.orderPrefixTitle': 'Load Order Filename Prefix',
      'cfg.orderPrefixDesc': 'Prepends <code>999_</code> to <code>001_</code> prefixes based on load order for filename-sorted games.',
      'cfg.appearanceTitle': 'Appearance & Scale',
      'cfg.langTitle': 'Interface Language / 界面语言',
      'cfg.langDesc': 'Switch between English and Simplified Chinese. Also accessible from the top bar.',
      'cfg.themeTitle': 'Theme',
      'cfg.themeDesc': 'Choose the color palette for your environment.',
      'cfg.themeDark': 'Dark',
      'cfg.themeLight': 'Light',
      'cfg.zoomTitle': 'UI Scale',
      'cfg.zoomDesc': 'Adjust text, controls, and overall interface density.',
      'cfg.unselected': 'Not selected',
      'cfg.unconfigured': 'Not configured',
      'about.author': 'Auth3r',
      'about.adaptersTitle': 'Game Adapters',
      'update.title': 'Updates',
      'update.current': 'Current version',
      'update.latest': 'Latest version',
      'update.notes': "What's new",
      'update.check': 'Check for Updates',
      'update.apply': 'Update & Restart',
      'update.idle': 'Not checked yet',
      'update.checking': 'Checking for updates…',
      'update.currentStatus': "You're up to date",
      'update.available': 'v{version} available',
      'update.preparing': 'Downloading and verifying…',
      'update.restarting': 'Restarting manager…',
      'update.offline': 'Unable to check for updates',
      'update.gameRunning': 'Close the game before updating',
      'update.invalid': 'Update verification failed',
      'update.changed': 'Release changed. Check again.',
      'update.failed': 'Update failed. Try again later.',
      'update.success': 'Updated to v{version}!',
      'update.rollback': 'Update failed. Previous version restored.',
      'update.recovery': 'Update incomplete. Recovery required.',
      'update.readOnly': 'Installation directory is read-only',
      'update.noSpace': 'Insufficient disk space',
      'update.dev': 'Development builds support update checks only',
      'drop.title': 'Drop to Import MOD',
      'drop.desc': 'Supports ZIP, RAR, 7Z archives, folders, and .pak/.utoc/.ucas triads',
      'import.title': 'Confirm MOD Import',
      'import.discard': 'Discard',
      'import.commit': 'Import to Library',
      'import.manifest': 'Manifest',
      'import.auto': 'Auto-Detected',
      'prompt.defaultTitle': 'New',
      'prompt.defaultPlaceholder': 'Enter a name…',
      'common.cancel': 'Cancel',
      'common.confirm': 'Confirm',
      'common.unknownGame': 'Unknown Game',
      'common.noGameSelected': 'No Game Selected',
      'launch.notRunning': 'Idle',
      'launch.starting': 'Launching…',
      'launch.hostStarted': 'Host launched PID {pid}',
      'launch.gameStarted': 'Game running PID {pid}',
      'launch.observerReady': '10/10 Hooks active, awaiting pak mount',
      'launch.mountAccepted': 'Mount allowed: {modId}',
      'launch.mountRejected': 'Mount rejected: {modId}',
      'launch.stopping': 'Stopping session…',
      'launch.failed': 'Launch Failed',
      'launch.exited': 'Exited (code {code})',
      'toast.useImportBtn': 'Please use the "Import Pack / Files" button to choose files.',
    },
  };

  const CAT_LABELS_EN = {
    服装: 'Outfits',
    贴图: 'Textures',
    角色: 'Characters',
    武器: 'Weapons',
    界面: 'UI',
    动作: 'Animations',
    功能: 'Features',
    工具: 'Tools',
    其他: 'Other',
  };

  const GAME_TEXT_EN = {
    'tfd-offline': {
      subtitle: 'The First Descendant · Offline Pak Mount',
      notes: '10-site PE signature verification (773919 / 782063 supported) with isolated UserDir/Saved/Paks deployment. Never modifies original game files.',
    },
    'vd-offline': {
      subtitle: 'Reserved Adapter · Generic Package Mount',
      notes: 'Reserved multi-game adapter framework: custom paths, isolated directory deployment, optional priority prefixes, and one-click clean restore.',
    },
  };

  const MESSAGE_MAP_EN = {
    '未配置游戏主程序': 'Game executable not configured',
    '未选择游戏主程序': 'Game executable not selected',
    '未选择 M1-Win64-Shipping.exe': 'M1-Win64-Shipping.exe not selected',
    '请选择 M1\\Binaries\\Win64\\M1-Win64-Shipping.exe': 'Please select M1\\Binaries\\Win64\\M1-Win64-Shipping.exe',
    '未配置游戏路径（已预留独立路径配置）': 'Game path not configured (adapter reserved)',
    '路径就绪': 'Path ready',
    '操作失败': 'Operation failed',
    '启动失败': 'Launch failed',
  };

  const MESSAGE_PATTERNS_EN = [
    [/^找不到客户端程序:\s*(.+)$/, 'Client executable not found: $1'],
    [/^找不到目标程序:\s*(.+)$/, 'Target executable not found: $1'],
    [/^未登记的客户端指纹:\s*(.+)$/, 'Unregistered client hash: $1'],
    [/^(.+?)\s*未映射到 PE 节$/, '$1 is not mapped to a PE section'],
    [/^(.+?)\s*字节签名不匹配$/, '$1 byte signature mismatch'],
    [/^已通过\s*(\S+)（Build\s*([^）]*)）(\d+\/\d+)\s*Hook\s*校验$/, '$1 (Build $2) · $3 Hooks verified'],
    [/^已就绪（([^，]+)，通用目录挂载模式）$/, 'Ready ($1, generic directory mount)'],
    [/^与 (.+?) 的 pak_stem \((.+?)\) 重名撞车$/, 'Duplicate pak_stem ($2) conflicts with $1'],
    [/^仅声明适配 (.+?)，与当前客户端 (.+?) 不匹配$/, 'Targets build $1, incompatible with active client $2'],
    [/^同槽位 \((.+?)\) 存在多个启用 MOD，按当前拖拽顺序由「(.+?)」优先（(.+?)）$/, 'Multiple active MODs target ($1); "$2" takes priority ($3)'],
  ];

  const state = {
    data: null,
    language: readStoredLanguage(),
    currentPage: 'mods',
    selectedModId: null,
    activeCategory: 'ALL',
    statusFilter: 'all',
    searchQuery: '',
    importSession: null,
    promptCallback: null,
    launchRunning: false,
    launchLastStatus: null,
    update: {
      status: 'idle',
      candidate: null,
      latestVersion: null,
      errorCode: null,
      manual: false,
      busy: false,
    },
  };

  function normalizeLang(lang) {
    return lang === 'en' ? 'en' : 'zh-CN';
  }

  function t(key, vars = null) {
    const lang = state.language;
    const dict = I18N[lang] || I18N['zh-CN'];
    let text = Object.prototype.hasOwnProperty.call(dict, key)
      ? dict[key]
      : (I18N['zh-CN'][key] ?? key);
    if (vars) {
      for (const [k, v] of Object.entries(vars)) {
        text = text.replaceAll(`{${k}}`, String(v ?? ''));
      }
    }
    return text;
  }

  function displayCategory(cat) {
    if (!cat) return t('field.category');
    if (state.language === 'en' && Object.prototype.hasOwnProperty.call(CAT_LABELS_EN, cat)) {
      return CAT_LABELS_EN[cat];
    }
    return cat;
  }

  function gameDisplaySubtitle(g) {
    if (state.language === 'en' && g && g.game_id && GAME_TEXT_EN[g.game_id]?.subtitle) {
      return GAME_TEXT_EN[g.game_id].subtitle;
    }
    return String(g?.subtitle || '');
  }

  function gameDisplayNotes(g) {
    if (state.language === 'en' && g && g.game_id && GAME_TEXT_EN[g.game_id]?.notes) {
      return GAME_TEXT_EN[g.game_id].notes;
    }
    return String(g?.notes || '');
  }

  function localizeMessage(msg) {
    const raw = String(msg || '');
    if (!raw || state.language !== 'en') return raw;
    if (Object.prototype.hasOwnProperty.call(MESSAGE_MAP_EN, raw)) {
      return MESSAGE_MAP_EN[raw];
    }
    for (const [pattern, replacement] of MESSAGE_PATTERNS_EN) {
      if (pattern.test(raw)) {
        return raw.replace(pattern, replacement);
      }
    }
    return raw;
  }

  function applyStaticI18n() {
    document.documentElement.lang = state.language;

    document.querySelectorAll('[data-i18n]').forEach((el) => {
      el.textContent = t(el.dataset.i18n);
    });
    document.querySelectorAll('[data-i18n-html]').forEach((el) => {
      el.innerHTML = t(el.dataset.i18nHtml);
    });
    document.querySelectorAll('[data-i18n-placeholder]').forEach((el) => {
      el.placeholder = t(el.dataset.i18nPlaceholder);
    });
    document.querySelectorAll('[data-i18n-title]').forEach((el) => {
      el.title = t(el.dataset.i18nTitle);
    });
    document.querySelectorAll('[data-i18n-aria]').forEach((el) => {
      el.setAttribute('aria-label', t(el.dataset.i18nAria));
    });
    document.querySelectorAll('[data-i18n-alt]').forEach((el) => {
      el.setAttribute('alt', t(el.dataset.i18nAlt));
    });

    ['topbar-lang-picker', 'lang-picker'].forEach((id) => {
      const picker = $(id);
      if (!picker) return;
      picker.querySelectorAll('button').forEach((b) => {
        b.setAttribute('aria-pressed', b.dataset.lang === state.language ? 'true' : 'false');
      });
    });

    const titleMap = {
      mods: t('nav.mods'),
      paths: t('nav.paths'),
      about: t('nav.about'),
    };
    const titleEl = $('page-title');
    if (titleEl && titleMap[state.currentPage]) {
      titleEl.textContent = titleMap[state.currentPage];
    }
  }

  function refreshImportModalLanguage() {
    const modal = $('import-modal');
    if (!modal || modal.hidden || !state.importSession) return;
    modal.querySelectorAll('.import-item').forEach((card, idx) => {
      const cand = state.importSession.candidates?.[idx];
      const tag = card.querySelector('.tag-src');
      if (tag && cand) {
        tag.textContent = cand.has_manifest ? t('import.manifest') : t('import.auto');
      }
      const lName = card.querySelector('.l-name');
      const lCat = card.querySelector('.l-cat');
      const lChar = card.querySelector('.l-char');
      const lSlot = card.querySelector('.l-slot');
      const lNotes = card.querySelector('.l-notes');
      if (lName) lName.textContent = t('field.displayName');
      if (lCat) lCat.textContent = t('field.category');
      if (lChar) lChar.textContent = t('field.targetChar');
      if (lSlot) lSlot.textContent = t('field.targetSlot');
      if (lNotes) lNotes.textContent = t('field.notesShort');
      const fChar = card.querySelector('.f-char');
      const fSlot = card.querySelector('.f-slot');
      if (fChar) fChar.placeholder = t('field.optCharPlaceholder');
      if (fSlot) fSlot.placeholder = t('field.optSlotPlaceholder');
      card.querySelectorAll('.f-cat option').forEach((opt) => {
        opt.textContent = displayCategory(opt.value);
      });
    });
  }

  function setLanguage(lang, persist = true) {
    const next = normalizeLang(lang);
    const changed = state.language !== next;
    state.language = next;
    writeStoredLanguage(next);
    applyStaticI18n();
    if (changed && state.data) {
      currentPreviewKey = null;
      renderAll(state.data);
      if (state.launchLastStatus) {
        renderLaunchStatus(state.launchLastStatus);
      }
    }
    renderUpdateCard();
    refreshImportModalLanguage();
    if (persist) {
      post('set-ui-prefs', { language: next });
    }
  }

  const $ = (id) => document.getElementById(id);

  function post(action, payload = {}) {
    if (window.chrome && window.chrome.webview) {
      window.chrome.webview.postMessage({ action, payload });
    }
  }

  function toast(msg, isError = false) {
    const el = document.createElement('div');
    el.className = 'toast' + (isError ? ' err' : '');
    el.textContent = localizeMessage(msg);
    $('toast-host').appendChild(el);
    setTimeout(() => el.remove(), 3400);
  }

  function formatBytes(n) {
    if (typeof n !== 'number' || n <= 0) return '0 B';
    if (n < 1024) return n + ' B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
    return (n / (1024 * 1024)).toFixed(2) + ' MB';
  }

  function switchPage(page) {
    const titles = {
      mods: t('nav.mods'),
      paths: t('nav.paths'),
      about: t('nav.about')
    };

    if (!Object.prototype.hasOwnProperty.call(titles, page)) {
      return;
    }

    state.currentPage = page;

    document.querySelectorAll('.nav-item').forEach((btn) => {
      btn.setAttribute(
        'aria-current',
        btn.dataset.page === page ? 'page' : 'false'
      );
    });

    document.querySelectorAll('.page').forEach((section) => {
      section.hidden = section.id !== 'page-' + page;
    });

    $('page-title').textContent = titles[page];

    $('view').scrollTop = 0;
  }

  function openPrompt(title, placeholder, cb) {
    $('prompt-title').textContent = title;
    $('prompt-input').value = '';
    $('prompt-input').placeholder = placeholder || '';
    state.promptCallback = cb;
    $('prompt-modal').hidden = false;
    $('prompt-input').focus();
  }

  function renderGameSwitcher(data) {
    const host = $('game-switcher');

    host.replaceChildren();

    for (const g of data.games || []) {
      const active = g.game_id === data.active_game_id;

      const btn = document.createElement('button');

      btn.type = 'button';
      btn.className = 'game-pill';

      btn.setAttribute(
        'aria-current',
        active ? 'true' : 'false'
      );

      const displayName = String(
        g.display_name || g.game_id || t('common.unknownGame')
      );

      const shortName = String(
        g.short_name || g.game_id || 'MOD'
      );

      const subtitle = gameDisplaySubtitle(g) || String(g.game_id || '');

      const badge = document.createElement('span');

      badge.className = 'game-badge';
      badge.textContent = shortName;
      badge.title = shortName;

      const info = document.createElement('span');

      info.className = 'game-pill-info';

      const name = document.createElement('strong');

      name.textContent = displayName;
      name.title = displayName;

      const sub = document.createElement('span');

      sub.className = 'game-sub';
      sub.textContent = subtitle;
      sub.title = subtitle;
      sub.hidden = !subtitle;

      info.append(name, sub);
      btn.append(badge, info);

      btn.title = [displayName, subtitle]
        .filter(Boolean)
        .join('\n');

      btn.setAttribute(
        'aria-label',
        [displayName, subtitle]
          .filter(Boolean)
          .join(state.language === 'en' ? ', ' : '，')
      );

      btn.addEventListener('click', () => {
        if (active) return;

        state.selectedModId = null;
        state.activeCategory = 'ALL';

        post('select-game', {
          game_id: g.game_id
        });
      });

      host.appendChild(btn);
    }
  }

  function renderTopAndSidebar(data) {
    const games = data.games || [];

    const game =
      games.find((g) => g.game_id === data.active_game_id) ||
      games[0] ||
      {
        game_id: '',
        display_name: t('common.noGameSelected'),
        short_name: '—',
        subtitle: '',
        supports_runtime_hook: false
      };

    const cs = data.client_status || {};
    const ms = data.managed_status || {};
    const gs = data.game_state || {};

    const gameName = String(
      game.display_name || game.game_id || t('common.noGameSelected')
    );

    const subtitle = gameDisplaySubtitle(game);

    const targetPath =
      gs.target_mod_dir || t('cmd.noTargetDir');

    $('topbar-game-crumb').textContent =
      gameName.toUpperCase();

    $('topbar-game-crumb').title = gameName;

    $('cmd-game-title').textContent = gameName;
    $('cmd-game-title').title = gameName;

    $('cmd-game-subtitle').textContent = subtitle;
    $('cmd-game-subtitle').title = subtitle;

    $('cmd-target-path').textContent = targetPath;
    $('cmd-target-path').title = targetPath;

    $('cmd-managed-count').textContent =
      String(ms.managed_count || 0);

    $('rail-game-name').textContent = game.short_name;
    $('rail-staged-count').textContent = String(ms.managed_count || 0);
    $('rail-staged-count').className = (ms.managed_count || 0) > 0 ? 'ok' : 'dim';

    const chip = $('client-chip');
    const dot = chip.querySelector('.dot');
    const txt = $('client-chip-text');
    const railState = $('rail-client-state');
    if (cs.verified) {
      chip.className = 'chip ok';
      dot.className = 'dot ok';
      txt.textContent = cs.revision
        ? t('status.hookReady', { rev: cs.revision, count: cs.hook_count || 0 })
        : t('status.pathReady');
      railState.textContent = cs.revision || t('status.verified');
      railState.className = 'ok';
    } else if (cs.configured) {
      chip.className = 'chip err';
      dot.className = 'dot err';
      txt.textContent = localizeMessage(cs.message) || t('status.verifyFailed');
      railState.textContent = t('status.error');
      railState.className = 'warn';
    } else {
      chip.className = 'chip off';
      dot.className = 'dot';
      txt.textContent = localizeMessage(cs.message) || t('status.noExe');
      railState.textContent = t('status.pendingConfig');
      railState.className = 'dim';
    }

    chip.title = txt.textContent;

    $('rail-game-name').title =
      gameName;

    $('rail-client-state').title =
      localizeMessage(cs.message) || railState.textContent;

    // Hook mode picker
    const hookPicker = $('hook-mode-picker');
    hookPicker.hidden = !game.supports_runtime_hook;
    hookPicker.querySelectorAll('button').forEach((b) => {
      b.setAttribute('aria-pressed', b.dataset.mode === gs.hook_mode ? 'true' : 'false');
    });

    // Profiles dropdown
    const sel = $('profile-select');
    sel.innerHTML = '';
    for (const p of data.profiles || []) {
      const opt = document.createElement('option');
      opt.value = p.id;
      const profileName = (p.id === 'default' && p.name === '默认配置')
        ? t('profile.defaultName')
        : p.name;
      opt.textContent = `${profileName} (${p.enabled_count}/${p.entry_count})`;
      if (data.active_profile && p.id === data.active_profile.id) opt.selected = true;
      sel.appendChild(opt);
    }
    $('btn-del-profile').disabled = !data.active_profile || data.active_profile.id === 'default';

    // Footer
    $('footer-dot').className = 'dot ' + (cs.verified ? 'ok' : 'idle');
    $('footer-status').textContent = localizeMessage(cs.message) || t('status.ready');
    const footerPath =
      gs.target_mod_dir || gs.mod_library_dir || '—';

    $('footer-path').textContent = footerPath;
    $('footer-path').title = footerPath;

    $('footer-status').title =
      $('footer-status').textContent;

    $('footer-right').textContent = '';

    // Theme & zoom
    document.documentElement.setAttribute('data-theme', data.theme || 'dark');
    $('theme-picker').querySelectorAll('button').forEach((b) => {
      b.setAttribute('aria-pressed', b.dataset.theme === (data.theme || 'dark') ? 'true' : 'false');
    });
    $('zoom-picker').querySelectorAll('button').forEach((b) => {
      b.setAttribute('aria-pressed', Number(b.dataset.zoom) === Number(data.zoom || 1) ? 'true' : 'false');
    });

    // Settings page
    $('cfg-game-heading').textContent = t('cfg.gameHeading', { game: gameName });
    $('cfg-exe-path').textContent = gs.game_exe || t('cfg.unselected');
    $('cfg-target-path').textContent = gs.target_mod_dir || t('cfg.unconfigured');
    $('cfg-lib-path').textContent = gs.mod_library_dir || '—';
    $('cfg-launch-entry').textContent = gs.launch_entry_dir || t('cfg.unconfigured');
    $('cfg-launch-entry-row').hidden = !game.supports_launch;
    $('sw-order-prefix').setAttribute('aria-checked', gs.order_prefix_mode ? 'true' : 'false');
    updateLaunchControls(game);

    // Adapters page
    const adHost = $('adapter-list');
    adHost.innerHTML = '';
    for (const g of games) {
      const row = document.createElement('div');
      row.className = 'adapter-row';
      row.innerHTML = `<div class="flex"><strong></strong><span class="tag"></span></div><p class="tiny muted"></p>`;
      row.querySelector('strong').textContent = g.display_name;
      row.querySelector('.tag').textContent = (g.mod_formats || []).join(' / ');
      row.querySelector('p').textContent = gameDisplayNotes(g);
      adHost.appendChild(row);
    }
  }

  function updateLaunchControls(game) {
    const canLaunch = Boolean(game && game.supports_launch);
    $('btn-launch-game').hidden = !canLaunch || state.launchRunning;
    $('btn-stop-game').hidden = !canLaunch || !state.launchRunning;
    renderUpdateCard();
  }

  function renderLaunchStatus(status) {
    if (!status || typeof status !== 'object') return;
    state.launchLastStatus = status;
    const badge = $('launch-status-badge');
    const text = $('launch-status-text');
    const dot = badge.querySelector('.dot');
    const kind = String(status.type || '');
    const game = state.data && (state.data.games || []).find((g) => g.game_id === state.data.active_game_id);

    if (kind === 'running') {
      state.launchRunning = Boolean(status.value);
      $('btn-launch-game').disabled = false;
      updateLaunchControls(game);
      if (state.launchRunning) {
        badge.hidden = false;
        badge.className = 'chip ok';
        dot.className = 'dot ok';
        text.textContent = t('launch.starting');
      } else if (
        text.textContent === I18N['zh-CN']['launch.starting'] ||
        text.textContent === I18N.en['launch.starting']
      ) {
        badge.hidden = true;
      }
      return;
    }

    if (kind === 'launch-started') {
      state.launchRunning = true;
      updateLaunchControls(game);
      badge.hidden = false;
      badge.className = 'chip ok';
      dot.className = 'dot ok';
      text.textContent = t('launch.hostStarted', { pid: status.host_pid || '' });
      return;
    }

    if (kind === 'game-started') {
      badge.hidden = false;
      badge.className = 'chip ok';
      dot.className = 'dot ok';
      text.textContent = t('launch.gameStarted', { pid: status.pid || '' });
      return;
    }

    if (kind === 'mount-event') {
      badge.hidden = false;
      if (status.stage === 'observer_ready') {
        badge.className = 'chip ok';
        dot.className = 'dot ok';
        text.textContent = t('launch.observerReady');
      } else if (status.stage === 'mount_leave' && status.accepted === true) {
        badge.className = 'chip ok';
        dot.className = 'dot ok';
        text.textContent = t('launch.mountAccepted', { modId: status.mod_id || 'MOD' });
      } else if (status.stage === 'mount_leave' && status.accepted === false) {
        badge.className = 'chip err';
        dot.className = 'dot err';
        text.textContent = t('launch.mountRejected', { modId: status.mod_id || 'MOD' });
      }
      return;
    }

    if (kind === 'stop-requested') {
      badge.hidden = false;
      badge.className = 'chip off';
      dot.className = 'dot idle';
      text.textContent = t('launch.stopping');
      return;
    }

    if (kind === 'launch-error') {
      state.launchRunning = false;
      $('btn-launch-game').disabled = false;
      updateLaunchControls(game);
      badge.hidden = false;
      badge.className = 'chip err';
      dot.className = 'dot err';
      text.textContent = t('launch.failed');
      return;
    }

    if (kind === 'exited') {
      state.launchRunning = false;
      $('btn-launch-game').disabled = false;
      updateLaunchControls(game);
      badge.hidden = false;
      badge.className = 'chip off';
      dot.className = 'dot idle';
      text.textContent = t('launch.exited', { code: status.exit_code ?? 0 });
    }
  }

  function renderCategories(data) {
    const bar = $('category-bar');
    bar.innerHTML = '';
    const allBtn = document.createElement('button');
    allBtn.className = 'cat-pill';
    allBtn.textContent = `${t('cat.all')} (${(data.mods || []).length})`;
    allBtn.setAttribute('aria-pressed', state.activeCategory === 'ALL' ? 'true' : 'false');
    allBtn.addEventListener('click', () => { state.activeCategory = 'ALL'; renderModList(state.data); renderCategories(state.data); });
    bar.appendChild(allBtn);

    for (const cat of data.categories || []) {
      const count = (data.mods || []).filter((m) => (m.category || '其他') === cat).length;
      const label = displayCategory(cat);
      const btn = document.createElement('button');
      btn.className = 'cat-pill';
      btn.textContent = count > 0 ? `${label} (${count})` : label;
      btn.setAttribute('aria-pressed', state.activeCategory === cat ? 'true' : 'false');
      btn.addEventListener('click', () => { state.activeCategory = cat; renderModList(state.data); renderCategories(state.data); });
      bar.appendChild(btn);
    }

    const addBtn = document.createElement('button');
    addBtn.className = 'cat-pill';
    addBtn.textContent = t('cat.newBtn');
    addBtn.addEventListener('click', () => {
      openPrompt(t('cat.promptTitle'), t('cat.promptPlaceholder'), (val) => {
        if (val) post('add-category', { category: val });
      });
    });
    bar.appendChild(addBtn);
  }

  function filteredMods(data) {
    const q = state.searchQuery.trim().toLowerCase();
    return (data.mods || []).filter((m) => {
      if (state.activeCategory !== 'ALL' && (m.category || '其他') !== state.activeCategory) return false;
      if (state.statusFilter === 'enabled' && !m.enabled) return false;
      if (state.statusFilter === 'conflict' && !(m.conflicts && m.conflicts.length)) return false;
      if (q) {
        const hay = `${m.name} ${m.pak_stem} ${m.author} ${m.target_character} ${m.target_slot} ${m.category}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function setupPointerDragReorder(listEl) {
    let activeDrag = null;

    function clearMarkers() {
      listEl.querySelectorAll(
        '.dragging, .drop-before, .drop-after'
      ).forEach((row) => {
        row.classList.remove(
          'dragging',
          'drop-before',
          'drop-after'
        );
      });
    }

    listEl.querySelectorAll('.drag-handle').forEach((handle) => {
      handle.addEventListener('pointerdown', (event) => {
        if (event.button !== 0) return;
        if (event.isPrimary === false) return;
        if (activeDrag) return;
        if (!state.data) return;

        const row = handle.closest('.mod-row');

        if (!row) return;

        event.preventDefault();
        event.stopPropagation();

        const pointerId = event.pointerId;

        const drag = {
          id: row.dataset.id,
          targetId: null,
          placeAfter: false,
          startY: event.clientY,
          clientY: event.clientY,
          clientX: event.clientX,
          moved: false,
          frame: 0,
          finished: false,
          gameId: state.data.active_game_id,
          snapshot: state.data
        };

        activeDrag = drag;

        try {
          handle.setPointerCapture(pointerId);
        } catch {
          activeDrag = null;
          return;
        }

        function updateTarget() {
          if (drag.finished || !drag.moved) return;

          if (!row.isConnected) {
            finish(false);
            return;
          }

          clearMarkers();

          row.classList.add('dragging');

          drag.targetId = null;

          const listRect = listEl.getBoundingClientRect();

          const inside =
            drag.clientX >= listRect.left &&
            drag.clientX <= listRect.right &&
            drag.clientY >= listRect.top &&
            drag.clientY <= listRect.bottom;

          if (!inside) return;

          const rows = Array.from(
            listEl.querySelectorAll('.mod-row')
          );

          let closest = null;
          let bestDistance = Infinity;

          for (const item of rows) {
            const rect = item.getBoundingClientRect();

            if (
              rect.bottom < listRect.top ||
              rect.top > listRect.bottom
            ) {
              continue;
            }

            const middle = rect.top + rect.height / 2;
            const distance = Math.abs(drag.clientY - middle);

            if (distance < bestDistance) {
              bestDistance = distance;
              closest = item;
            }
          }

          if (!closest || closest === row) return;

          const rect = closest.getBoundingClientRect();

          drag.targetId = closest.dataset.id;

          drag.placeAfter =
            drag.clientY > rect.top + rect.height / 2;

          closest.classList.add(
            drag.placeAfter
              ? 'drop-after'
              : 'drop-before'
          );
        }

        function autoScroll() {
          if (drag.finished) return;

          if (!row.isConnected) {
            finish(false);
            return;
          }

          if (drag.moved) {
            const rect = listEl.getBoundingClientRect();

            const edge = 46;

            const insideX =
              drag.clientX >= rect.left &&
              drag.clientX <= rect.right;

            let delta = 0;

            if (insideX) {
              if (
                drag.clientY >= rect.top &&
                drag.clientY < rect.top + edge
              ) {
                const ratio =
                  (rect.top + edge - drag.clientY) / edge;

                delta = -Math.ceil(13 * ratio);
              } else if (
                drag.clientY <= rect.bottom &&
                drag.clientY > rect.bottom - edge
              ) {
                const ratio =
                  (drag.clientY - rect.bottom + edge) / edge;

                delta = Math.ceil(13 * ratio);
              }
            }

            if (delta !== 0) {
              const before = listEl.scrollTop;

              listEl.scrollTop += delta;

              if (before !== listEl.scrollTop) {
                updateTarget();
              }
            }
          }

          if (!drag.finished) {
            drag.frame = requestAnimationFrame(autoScroll);
          }
        }

        function onMove(ev) {
          if (ev.pointerId !== pointerId) return;

          drag.clientX = ev.clientX;
          drag.clientY = ev.clientY;

          if (!drag.moved) {
            if (Math.abs(ev.clientY - drag.startY) < 4) {
              return;
            }

            drag.moved = true;

            document.body.classList.add('is-reordering');
          }

          updateTarget();
        }

        function finish(commit) {
          if (drag.finished) return;

          drag.finished = true;

          cancelAnimationFrame(drag.frame);

          handle.removeEventListener('pointermove', onMove);
          handle.removeEventListener('pointerup', onUp);

          handle.removeEventListener(
            'pointercancel',
            onCancel
          );

          handle.removeEventListener(
            'lostpointercapture',
            onCancel
          );

          window.removeEventListener('blur', onCancel);
          window.removeEventListener('keydown', onKeyDown);

          if (handle.hasPointerCapture(pointerId)) {
            handle.releasePointerCapture(pointerId);
          }

          clearMarkers();

          document.body.classList.remove('is-reordering');

          activeDrag = null;

          if (!commit || !drag.moved) return;

          if (!state.data || state.data !== drag.snapshot) {
            return;
          }

          if (state.data.active_game_id !== drag.gameId) {
            return;
          }

          if (!drag.targetId || drag.id === drag.targetId) {
            return;
          }

          const original = (state.data.mods || []).map(
            (mod) => mod.id
          );

          const full = original.slice();

          const fromIndex = full.findIndex(
            (id) => String(id) === drag.id
          );

          if (fromIndex < 0) return;

          const [movedId] = full.splice(fromIndex, 1);

          let toIndex = full.findIndex(
            (id) => String(id) === drag.targetId
          );

          if (toIndex < 0) return;

          if (drag.placeAfter) {
            toIndex += 1;
          }

          full.splice(toIndex, 0, movedId);

          const changed = full.some(
            (id, index) => id !== original[index]
          );

          if (!changed) return;

          post('reorder-mods', {
            ordered_ids: full
          });
        }

        function onUp(ev) {
          if (ev.pointerId !== pointerId) return;

          drag.clientX = ev.clientX;
          drag.clientY = ev.clientY;

          updateTarget();

          finish(true);
        }

        function onCancel() {
          finish(false);
        }

        function onKeyDown(ev) {
          if (ev.key === 'Escape') {
            ev.preventDefault();
            finish(false);
          }
        }

        handle.addEventListener('pointermove', onMove);
        handle.addEventListener('pointerup', onUp);

        handle.addEventListener(
          'pointercancel',
          onCancel
        );

        handle.addEventListener(
          'lostpointercapture',
          onCancel
        );

        window.addEventListener('blur', onCancel);
        window.addEventListener('keydown', onKeyDown);

        drag.frame = requestAnimationFrame(autoScroll);
      });
    });
  }

  function renderModList(data) {
    const list = $('mod-list');

    const previousScrollTop = list.scrollTop;

    const rows = filteredMods(data);
    const allMods = data.mods || [];

    list.replaceChildren();

    $('mod-count').textContent =
      rows.length === allMods.length
        ? String(allMods.length)
        : `${rows.length} / ${allMods.length}`;

    if (!rows.length) {
      const empty = document.createElement('div');

      empty.className = 'empty-box';

      const icon = document.createElement('div');

      icon.className = 'empty-icon';

      icon.innerHTML = allMods.length
        ? '<svg aria-hidden="true"><use href="#i-search"/></svg>'
        : '<svg aria-hidden="true"><use href="#i-upload"/></svg>';

      const title = document.createElement('strong');
      const description = document.createElement('p');

      if (allMods.length) {
        title.textContent = t('empty.noMatchTitle');

        description.textContent = t('empty.noMatchDesc');
      } else {
        title.textContent = t('empty.repoTitle');

        description.textContent = t('empty.repoDesc');
      }

      empty.append(icon, title, description);

      const action = document.createElement('button');

      action.type = 'button';
      action.className = 'btn ghost sm';

      if (allMods.length) {
        action.textContent = t('empty.clearFilter');

        action.addEventListener('click', () => {
          state.searchQuery = '';
          state.activeCategory = 'ALL';
          state.statusFilter = 'all';

          $('search-input').value = '';

          $('status-filter')
            .querySelectorAll('button')
            .forEach((button) => {
              button.setAttribute(
                'aria-pressed',
                button.dataset.filter === 'all'
                  ? 'true'
                  : 'false'
              );
            });

          renderCategories(state.data);
          renderModList(state.data);
        });
      } else {
        action.innerHTML = `
          <svg aria-hidden="true">
            <use href="#i-upload"/>
          </svg>
        `;
        action.append(document.createTextNode(t('empty.importAction')));

        action.addEventListener('click', () => {
          post('pick-import-files');
        });
      }

      empty.appendChild(action);
      list.appendChild(empty);

      return;
    }

    const fragment = document.createDocumentFragment();

    for (const mod of rows) {
      const row = document.createElement('div');

      const hasErr = (mod.conflicts || []).some(
        (c) => c.level === 'error'
      );

      const hasWarn = (mod.conflicts || []).some(
        (c) => c.level === 'warn'
      );

      const selected = mod.id === state.selectedModId;

      row.className =
        'mod-row' +
        (selected ? ' selected' : '') +
        (mod.enabled ? '' : ' disabled');

      row.dataset.id = String(mod.id);

      row.tabIndex = 0;

      row.setAttribute('role', 'group');

      row.setAttribute(
        'aria-label',
        `${mod.name || mod.id}${state.language === 'en' ? ', ' : '，'}${
          mod.enabled ? t('mod.enabled') : t('mod.disabled')
        }`
      );

      row.setAttribute(
        'aria-current',
        selected ? 'true' : 'false'
      );

      row.innerHTML = `
        <span
          class="drag-handle"
          aria-hidden="true"
        >
          <svg>
            <use href="#i-grip"/>
          </svg>
        </span>

        <span class="rank-badge"></span>

        <button
          type="button"
          class="switch"
          role="switch"
          aria-checked="false"
        ></button>

        <div class="mod-main">

          <div class="mod-title-line">
            <strong></strong>
            <span class="tag cat-tag"></span>
          </div>

          <div class="mod-sub">
            <span class="mono stem-span"></span>
            <span class="slot-span"></span>
            <span class="size-span"></span>
          </div>

        </div>

        <div class="mod-badges"></div>
      `;

      row.querySelector('.drag-handle').title = t('mod.dragTip');

      const rank = row.querySelector('.rank-badge');
      const toggle = row.querySelector('.switch');
      toggle.title = t('mod.toggleTip');

      const name = row.querySelector('.mod-title-line strong');
      const category = row.querySelector('.cat-tag');

      const stem = row.querySelector('.stem-span');
      const slot = row.querySelector('.slot-span');
      const size = row.querySelector('.size-span');

      rank.textContent =
        '#' + (mod.priority_rank ?? '—');

      toggle.setAttribute(
        'aria-checked',
        mod.enabled ? 'true' : 'false'
      );

      toggle.setAttribute(
        'aria-label',
        `${mod.enabled ? t('mod.disableAction') : t('mod.enableAction')} ${
          mod.name || mod.id
        }`
      );

      name.textContent = mod.name || mod.pak_stem || mod.id;
      name.title = name.textContent;

      category.textContent = displayCategory(mod.category || '其他');
      category.title = category.textContent;

      stem.textContent = mod.pak_stem || mod.id;
      stem.title = stem.textContent;

      const slotBits = [
        mod.target_character,
        mod.target_slot
      ].filter(Boolean).join(' · ');

      slot.textContent = slotBits;
      slot.title = slotBits;

      size.textContent = formatBytes(mod.total_bytes || 0);

      const badges = row.querySelector('.mod-badges');

      if (hasErr || hasWarn) {
        const badge = document.createElement('span');

        badge.className = hasErr
          ? 'tag err'
          : 'tag warn';

        badge.textContent = hasErr
          ? t('mod.badgeConflict')
          : t('mod.badgeOverride');

        badges.appendChild(badge);
      }

      const dot = document.createElement('span');

      dot.className =
        'dot ' + (mod.hashes_verified ? 'ok' : 'err');

      dot.title = mod.hashes_verified
        ? t('mod.hashOk')
        : t('mod.hashErr');

      badges.appendChild(dot);

      toggle.addEventListener('click', (event) => {
        event.stopPropagation();

        post('toggle-mod', {
          id: mod.id,
          enabled: !mod.enabled
        });
      });

      function selectCurrentMod() {
        if (state.selectedModId === mod.id) return;

        state.selectedModId = mod.id;

        list.querySelectorAll('.mod-row').forEach((item) => {
          const active = item === row;

          item.classList.toggle('selected', active);

          item.setAttribute(
            'aria-current',
            active ? 'true' : 'false'
          );
        });

        renderInspector(state.data);

        const inspector = document.querySelector(
          '.inspector-stack'
        );

        if (inspector) {
          inspector.scrollTop = 0;
        }
      }

      row.addEventListener('click', (event) => {
        if (event.target.closest('.drag-handle')) return;
        if (event.target.closest('button')) return;

        selectCurrentMod();
      });

      row.addEventListener('keydown', (event) => {
        if (event.target !== row) return;

        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          selectCurrentMod();
        }
      });

      fragment.appendChild(row);
    }

    list.appendChild(fragment);

    setupPointerDragReorder(list);

    list.scrollTop = previousScrollTop;
  }

  function renderConflicts(data) {
    const blocking = data.conflicts?.blocking || [];
    const warnings = data.conflicts?.warnings || [];

    const card = $('conflict-card');
    const list = $('conflict-list');

    const count = blocking.length + warnings.length;

    list.replaceChildren();

    $('conflict-count').textContent = String(count);

    card.hidden = count === 0;

    if (count === 0) return;

    const fragment = document.createDocumentFragment();

    function appendMessage(message, level, prefix) {
      const item = document.createElement('li');

      item.className = 'conflict-item ' + level;
      item.textContent = prefix + localizeMessage(String(message));

      fragment.appendChild(item);
    }

    for (const message of blocking) {
      appendMessage(message, 'err', t('conflicts.prefixBlock'));
    }

    for (const message of warnings) {
      appendMessage(message, 'warn', t('conflicts.prefixWarn'));
    }

    list.appendChild(fragment);
  }

  let previewRequestId = 0;

  let currentPreviewKey = null;

  let currentPreviewLoader = null;

  let lastInspectedModId = null;

  function renderModPreview(mod) {
    const img = $('insp-preview-img');

    const placeholder = $('insp-preview-empty');
    const message = $('insp-preview-message');
    const box = $('insp-preview-box');

    const url = String(mod?.preview_url || '').trim();

    const previewKey = mod
      ? JSON.stringify([
          state.data?.active_game_id,
          mod.id,
          url
        ])
      : null;

    if (
      previewKey !== null &&
      previewKey === currentPreviewKey &&
      (
        currentPreviewLoader ||
        (!img.hidden && img.complete && img.naturalWidth > 0)
      )
    ) {
      return;
    }

    currentPreviewKey = previewKey;

    const requestId = ++previewRequestId;

    if (currentPreviewLoader) {
      currentPreviewLoader.onload = null;
      currentPreviewLoader.onerror = null;

      currentPreviewLoader = null;
    }

    img.onload = null;
    img.onerror = null;

    img.hidden = true;
    img.removeAttribute('src');

    placeholder.hidden = false;

    box.setAttribute('aria-busy', 'false');

    message.textContent = t('insp.noPreview');

    if (!mod || !url) return;

    message.textContent = t('insp.loadingPreview');

    box.setAttribute('aria-busy', 'true');

    const loader = new Image();

    currentPreviewLoader = loader;

    function showFallback() {
      if (requestId !== previewRequestId) return;

      currentPreviewLoader = null;

      img.onload = null;
      img.onerror = null;

      img.hidden = true;
      img.removeAttribute('src');

      placeholder.hidden = false;

      message.textContent = t('insp.badPreview');

      box.setAttribute('aria-busy', 'false');
    }

    loader.onload = () => {
      if (requestId !== previewRequestId) return;

      if (!loader.naturalWidth || !loader.naturalHeight) {
        showFallback();
        return;
      }

      img.onload = () => {
        if (requestId !== previewRequestId) return;

        if (!img.naturalWidth || !img.naturalHeight) {
          showFallback();
          return;
        }

        currentPreviewLoader = null;

        img.onload = null;
        img.onerror = null;

        img.hidden = false;
        placeholder.hidden = true;

        box.setAttribute('aria-busy', 'false');
      };

      img.onerror = showFallback;

      img.alt = t('insp.previewAltNamed', { name: mod.name || mod.id });

      img.src = url;
    };

    loader.onerror = showFallback;

    loader.src = url;
  }

  function renderInspector(data) {
    const mod = (data.mods || []).find(
      (item) => item.id === state.selectedModId
    );

    const empty = $('insp-empty');
    const body = $('insp-body');

    const openButton = $('btn-open-lib-item');
    const deleteButton = $('btn-delete-mod');

    const title = $('insp-title');

    const details = $('insp-file-details');
    const filesHost = $('insp-files');

    const hasSelection = Boolean(mod);

    empty.hidden = hasSelection;
    body.hidden = !hasSelection;

    openButton.hidden = !hasSelection;
    deleteButton.hidden = !hasSelection;

    if (!mod) {
      title.textContent = t('insp.titleDefault');
      title.removeAttribute('title');

      lastInspectedModId = null;

      details.open = false;
      details.hidden = true;

      filesHost.replaceChildren();

      $('insp-file-count').textContent = '0';

      renderModPreview(null);

      return;
    }

    const inspectedKey = JSON.stringify([
      data.active_game_id,
      mod.id
    ]);

    if (lastInspectedModId !== inspectedKey) {
      details.open = false;
      lastInspectedModId = inspectedKey;
    }

    const displayName =
      mod.name || mod.pak_stem || String(mod.id);

    title.textContent =
      `#${mod.priority_rank ?? '—'} · ${displayName}`;

    title.title = title.textContent;

    renderModPreview(mod);

    $('insp-name').value = mod.name || '';

    $('insp-author').value = mod.author || '';

    $('insp-version').value = mod.version || '1.0.0';

    $('insp-char').value = mod.target_character || '';

    $('insp-slot').value = mod.target_slot || '';

    $('insp-notes').value = mod.notes || '';

    const catSel = $('insp-category');

    const selectedCategory = mod.category || '其他';

    const categories = Array.from(
      new Set([
        ...(data.categories || []),
        selectedCategory
      ])
    );

    catSel.replaceChildren();

    for (const category of categories) {
      if (!category) continue;

      const option = document.createElement('option');

      option.value = category;
      option.textContent = displayCategory(category);

      option.selected = category === selectedCategory;

      catSel.appendChild(option);
    }

    const revisions = (mod.client_revisions || []).join(', ');

    const stemMeta = [
      mod.pak_stem || String(mod.id),
      revisions
    ].filter(Boolean).join(' · ');

    $('insp-stem-meta').textContent = stemMeta;
    $('insp-stem-meta').title = stemMeta;

    filesHost.replaceChildren();

    const files = Object.entries(mod.files || {});

    $('insp-file-count').textContent = String(files.length);

    details.hidden = files.length === 0;

    if (!files.length) {
      details.open = false;
      return;
    }

    const fragment = document.createDocumentFragment();

    for (const [key, rawMeta] of files) {
      const meta = rawMeta || {};

      const row = document.createElement('div');

      row.className = 'file-row mono';

      const fileName = document.createElement('span');
      const hash = document.createElement('span');

      const path = meta.relative_path || key;

      fileName.textContent =
        `${path} (${formatBytes(meta.bytes || 0)})`;

      fileName.title = path;

      const sha256 = String(meta.sha256 || '');

      if (sha256) {
        hash.textContent = sha256.length > 14
          ? sha256.slice(0, 14) + '…'
          : sha256;

        hash.title = sha256;
      } else {
        hash.textContent = t('insp.noHash');
      }

      row.append(fileName, hash);

      fragment.appendChild(row);
    }

    filesHost.appendChild(fragment);
  }

  function renderImportModal(session) {
    state.importSession = session;
    const host = $('import-items');
    host.innerHTML = '';
    const cats = (state.data && state.data.categories) || ['服装', '贴图', '其他'];

    session.candidates.forEach((cand, idx) => {
      const card = document.createElement('div');
      card.className = 'import-item';
      card.dataset.index = String(idx);
      card.innerHTML = `
        <div class="flex">
          <strong></strong>
          <span class="tag tag-src"></span>
          <span class="mono tiny muted pak-stem"></span>
        </div>
        <div class="form-grid">
          <label class="field"><span class="l-name"></span><input type="text" class="input f-name"></label>
          <label class="field"><span class="l-cat"></span><select class="select f-cat"></select></label>
          <label class="field"><span class="l-char"></span><input type="text" class="input f-char"></label>
          <label class="field"><span class="l-slot"></span><input type="text" class="input f-slot"></label>
        </div>
        <label class="field"><span class="l-notes"></span><textarea class="textarea f-notes" rows="2"></textarea></label>
      `;
      card.querySelector('strong').textContent = cand.name || '';
      card.querySelector('.tag-src').textContent = cand.has_manifest ? t('import.manifest') : t('import.auto');
      card.querySelector('.pak-stem').textContent = cand.pak_stem || '';
      card.querySelector('.l-name').textContent = t('field.displayName');
      card.querySelector('.l-cat').textContent = t('field.category');
      card.querySelector('.l-char').textContent = t('field.targetChar');
      card.querySelector('.l-slot').textContent = t('field.targetSlot');
      card.querySelector('.l-notes').textContent = t('field.notesShort');
      card.querySelector('.f-char').placeholder = t('field.optCharPlaceholder');
      card.querySelector('.f-slot').placeholder = t('field.optSlotPlaceholder');
      card.querySelector('.f-name').value = cand.name || '';
      card.querySelector('.f-char').value = cand.target_character || '';
      card.querySelector('.f-slot').value = cand.target_slot || '';
      card.querySelector('.f-notes').value = cand.notes || '';
      const sel = card.querySelector('.f-cat');
      for (const c of cats) {
        const opt = document.createElement('option');
        opt.value = c; opt.textContent = displayCategory(c);
        if (c === (cand.category || '服装')) opt.selected = true;
        sel.appendChild(opt);
      }
      host.appendChild(card);
    });
    $('import-modal').hidden = false;
  }

  function renderAll(data) {
    if (!data || typeof data !== 'object') return;

    if (data.language === 'en' || data.language === 'zh-CN') {
      if (state.language !== data.language) {
        state.language = data.language;
        writeStoredLanguage(data.language);
      }
      applyStaticI18n();
      refreshImportModalLanguage();
    }

    const previousGameId = state.data?.active_game_id;

    const gameChanged =
      previousGameId != null &&
      previousGameId !== data.active_game_id;

    state.data = data;

    if (gameChanged) {
      state.selectedModId = null;
      state.activeCategory = 'ALL';
      state.statusFilter = 'all';
      state.searchQuery = '';

      $('search-input').value = '';

      $('status-filter')
        .querySelectorAll('button')
        .forEach((button) => {
          button.setAttribute(
            'aria-pressed',
            button.dataset.filter === 'all'
              ? 'true'
              : 'false'
          );
        });

      $('mod-list').scrollTop = 0;

      const inspector = document.querySelector(
        '.inspector-stack'
      );

      if (inspector) {
        inspector.scrollTop = 0;
      }

      currentPreviewKey = null;
      lastInspectedModId = null;
    }

    const mods = data.mods || [];

    if (
      state.selectedModId != null &&
      !mods.some((mod) => mod.id === state.selectedModId)
    ) {
      state.selectedModId = null;
    }

    if (state.selectedModId == null && mods.length > 0) {
      state.selectedModId = mods[0].id;
    }

    if (
      state.activeCategory !== 'ALL' &&
      !(data.categories || []).includes(state.activeCategory)
    ) {
      state.activeCategory = 'ALL';
    }

    renderGameSwitcher(data);

    renderTopAndSidebar(data);

    renderCategories(data);

    renderModList(data);

    renderConflicts(data);

    renderInspector(data);

    renderUpdateCard();
  }

  function updateErrorText(code) {
    if (code === 'game_running') return t('update.gameRunning');
    if (code === 'release_changed') return t('update.changed');
    if (code === 'invalid_patch' || code === 'invalid_signature' || code === 'hash_mismatch' || code === 'invalid_manifest') {
      return t('update.invalid');
    }
    if (code === 'read_only') return t('update.readOnly');
    if (code === 'insufficient_space') return t('update.noSpace');
    if (code === 'dev_workspace') return t('update.dev');
    if (code === 'network_unavailable' || code === 'network_timeout' || code === 'http_status') {
      return t('update.offline');
    }
    return t('update.failed');
  }

  function renderUpdateCard() {
    const version = state.data && state.data.app_version ? String(state.data.app_version) : '';
    const display = version ? `v${version}` : '—';
    const railVer = $('rail-version');
    const aboutVer = $('about-version');
    const curVer = $('update-current');
    if (railVer) railVer.textContent = display;
    if (aboutVer) aboutVer.textContent = display;
    if (curVer) curVer.textContent = display;

    const u = state.update;
    const cand = u.candidate;
    const pill = $('update-pill');
    const pillText = $('update-pill-text');
    const statusEl = $('update-status');
    const latestEl = $('update-latest');
    const sizeEl = $('update-size');
    const changelogEl = $('update-changelog');
    const notesEl = $('update-notes');
    const btnCheck = $('btn-check-update');
    const btnApply = $('btn-apply-update');
    if (!statusEl || !btnCheck || !btnApply) return;

    const hasCand = Boolean(cand && cand.latest_version);
    if (pill && pillText) {
      pill.hidden = !hasCand;
      if (hasCand) {
        pillText.textContent = t('update.available', { version: cand.latest_version });
      }
    }

    if (latestEl) {
      if (hasCand) {
        latestEl.textContent = `v${cand.latest_version}`;
      } else if (u.latestVersion) {
        latestEl.textContent = `v${u.latestVersion}`;
      } else {
        latestEl.textContent = u.status === 'up_to_date' ? display : '—';
      }
    }

    if (sizeEl) {
      sizeEl.textContent = hasCand && cand.patch_bytes ? formatBytes(Number(cand.patch_bytes)) : '';
    }

    if (changelogEl && notesEl) {
      const notes = hasCand
        ? String((state.language === 'en' ? cand.notes_en : cand.notes_zh) || '')
        : '';
      changelogEl.hidden = !notes;
      notesEl.textContent = notes;
    }

    statusEl.dataset.state = u.status;
    if (u.status === 'checking') {
      statusEl.textContent = t('update.checking');
    } else if (u.status === 'up_to_date') {
      statusEl.textContent = t('update.currentStatus');
    } else if (u.status === 'update_available' && hasCand) {
      statusEl.textContent = t('update.available', { version: cand.latest_version });
    } else if (u.status === 'preparing') {
      statusEl.textContent = t('update.preparing');
    } else if (u.status === 'restarting') {
      statusEl.textContent = t('update.restarting');
    } else if (u.status === 'error') {
      statusEl.textContent = updateErrorText(u.errorCode);
    } else {
      statusEl.textContent = t('update.idle');
    }

    const busy = u.status === 'checking' || u.status === 'preparing' || u.status === 'restarting';
    btnCheck.disabled = busy;
    btnApply.hidden = !hasCand;
    btnApply.disabled = busy || state.launchRunning;
    btnApply.title = state.launchRunning ? t('update.gameRunning') : '';
  }

  function handleUpdateStatus(msg) {
    if (!msg || typeof msg !== 'object') return;
    const st = String(msg.status || 'idle');
    state.update.status = st;
    state.update.manual = Boolean(msg.manual);
    state.update.errorCode = msg.error_code || null;
    if (st === 'update_available' && msg.update) {
      state.update.candidate = msg.update;
      state.update.latestVersion = msg.update.latest_version || null;
    } else if (st === 'up_to_date') {
      state.update.candidate = null;
      state.update.latestVersion = (msg.update && msg.update.latest_version) || (state.data && state.data.app_version) || null;
      if (msg.manual) toast(t('update.currentStatus'), false);
    } else if (st === 'error' && msg.manual) {
      toast(updateErrorText(msg.error_code), true);
    }
    renderUpdateCard();
  }

  function handleUpdateResult(result) {
    if (!result || typeof result !== 'object') return;
    if (result.status === 'ok' && result.to_version) {
      toast(t('update.success', { version: result.to_version }), false);
    } else if (result.status === 'rolled_back') {
      toast(t('update.rollback'), true);
    } else if (result.recovery_required || result.status === 'failed') {
      toast(t('update.recovery'), true);
    }
  }

  function openUpdatesPage() {
    switchPage('about');
    const card = $('update-card');
    if (card && typeof card.scrollIntoView === 'function') {
      card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
    const targetBtn = !$('btn-apply-update').hidden && !$('btn-apply-update').disabled
      ? $('btn-apply-update')
      : $('btn-check-update');
    if (targetBtn) targetBtn.focus();
  }

  function requestUpdateCheck() {
    if (state.update.status === 'checking' || state.update.status === 'preparing' || state.update.status === 'restarting') return;
    state.update.status = 'checking';
    state.update.manual = true;
    state.update.errorCode = null;
    renderUpdateCard();
    post('check-update', { manual: true });
  }

  function requestUpdateApply() {
    if (!state.update.candidate || state.launchRunning) {
      if (state.launchRunning) toast(t('update.gameRunning'), true);
      return;
    }
    post('apply-update', {});
  }

  $('btn-check-update').addEventListener('click', requestUpdateCheck);
  $('btn-apply-update').addEventListener('click', requestUpdateApply);
  $('update-pill').addEventListener('click', openUpdatesPage);
  $('btn-update-nexus').addEventListener('click', () => post('open-update-link', { target: 'nexus' }));
  $('btn-update-github').addEventListener('click', () => post('open-update-link', { target: 'github' }));

  // Bind UI events
  document.querySelectorAll('.nav-item').forEach((btn) => {
    btn.addEventListener('click', () => switchPage(btn.dataset.page));
  });

  $('search-input').addEventListener('input', (e) => {
    state.searchQuery = e.target.value;
    if (state.data) renderModList(state.data);
  });

  $('status-filter').querySelectorAll('button').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.statusFilter = btn.dataset.filter;
      $('status-filter').querySelectorAll('button').forEach((b) => {
        b.setAttribute('aria-pressed', b === btn ? 'true' : 'false');
      });
      if (state.data) renderModList(state.data);
    });
  });

  $('hook-mode-picker').querySelectorAll('button').forEach((btn) => {
    btn.addEventListener('click', () => post('set-game-paths', { hook_mode: btn.dataset.mode }));
  });

  $('profile-select').addEventListener('change', (e) => post('switch-profile', { profile_id: e.target.value }));
  $('btn-new-profile').addEventListener('click', () => {
    openPrompt(t('profile.promptTitle'), t('profile.promptPlaceholder'), (name) => {
      if (name) post('create-profile', { name, clone: true });
    });
  });
  $('btn-del-profile').addEventListener('click', () => {
    if (state.data && state.data.active_profile) {
      post('delete-profile', { profile_id: state.data.active_profile.id });
    }
  });

  $('btn-import').addEventListener('click', () => post('pick-import-files'));
  $('btn-open-moddir').addEventListener('click', () => post('open-target-dir'));
  $('btn-open-target').addEventListener('click', () => post('open-target-dir'));
  $('btn-open-lib').addEventListener('click', () => post('open-library-dir'));
  $('btn-open-lib-item').addEventListener('click', () => {
    if (state.selectedModId) post('open-mod-dir', { id: state.selectedModId });
  });

  $('btn-apply').addEventListener('click', () => post('apply-mods'));
  $('btn-launch-game').addEventListener('click', () => {
    $('btn-launch-game').disabled = true;
    post('launch-with-mods');
  });
  $('btn-stop-game').addEventListener('click', () => post('stop-launched-game'));
  $('btn-restore').addEventListener('click', () => post('restore-clean'));

  $('btn-pick-exe').addEventListener('click', () => post('pick-game-exe'));
  $('btn-pick-target').addEventListener('click', () => post('pick-target-dir'));
  $('btn-pick-launch-entry').addEventListener('click', () => post('pick-launch-entry'));
  $('sw-order-prefix').addEventListener('click', () => {
    if (state.data) post('set-game-paths', { order_prefix_mode: !state.data.game_state.order_prefix_mode });
  });

  ['topbar-lang-picker', 'lang-picker'].forEach((id) => {
    const picker = $(id);
    if (!picker) return;
    picker.querySelectorAll('button').forEach((b) => {
      b.addEventListener('click', () => setLanguage(b.dataset.lang, true));
    });
  });

  $('theme-picker').querySelectorAll('button').forEach((b) => {
    b.addEventListener('click', () => post('set-ui-prefs', { theme: b.dataset.theme }));
  });
  $('zoom-picker').querySelectorAll('button').forEach((b) => {
    b.addEventListener('click', () => post('set-ui-prefs', { zoom: Number(b.dataset.zoom) }));
  });

  $('btn-save-mod').addEventListener('click', () => {
    if (!state.selectedModId) return;
    post('update-mod', {
      id: state.selectedModId,
      name: $('insp-name').value,
      category: $('insp-category').value,
      author: $('insp-author').value,
      version: $('insp-version').value,
      target_character: $('insp-char').value,
      target_slot: $('insp-slot').value,
      notes: $('insp-notes').value,
    });
  });

  $('btn-delete-mod').addEventListener('click', () => {
    if (state.selectedModId) post('delete-mod', { id: state.selectedModId });
  });
  $('btn-set-preview').addEventListener('click', () => {
    if (state.selectedModId) post('pick-mod-preview', { id: state.selectedModId });
  });

  $('btn-import-cancel').addEventListener('click', cancelImport);
  $('btn-import-close').addEventListener('click', cancelImport);
  function cancelImport() {
    $('import-modal').hidden = true;
    if (state.importSession && state.importSession.stage_dir) {
      post('cancel-import', { stage_dir: state.importSession.stage_dir });
    }
    state.importSession = null;
  }

  $('btn-import-commit').addEventListener('click', () => {
    if (!state.importSession) return;
    const cards = $('import-items').querySelectorAll('.import-item');
    const items = state.importSession.candidates.map((cand, idx) => {
      const card = cards[idx];
      return {
        ...cand,
        name: card.querySelector('.f-name').value.trim() || cand.name,
        category: card.querySelector('.f-cat').value,
        target_character: card.querySelector('.f-char').value.trim(),
        target_slot: card.querySelector('.f-slot').value.trim(),
        notes: card.querySelector('.f-notes').value.trim(),
      };
    });
    $('import-modal').hidden = true;
    post('commit-import', { stage_dir: state.importSession.stage_dir, items });
    state.importSession = null;
  });

  $('btn-prompt-cancel').addEventListener('click', () => { $('prompt-modal').hidden = true; state.promptCallback = null; });
  $('btn-prompt-ok').addEventListener('click', () => {
    const val = $('prompt-input').value.trim();
    const cb = state.promptCallback;
    $('prompt-modal').hidden = true;
    state.promptCallback = null;
    if (cb) cb(val);
  });
  $('prompt-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') $('btn-prompt-ok').click();
    if (e.key === 'Escape') $('btn-prompt-cancel').click();
  });

  // External OS file drag-and-drop (uses WebView2 postMessageWithAdditionalObjects)
  let dragDepth = 0;
  function hasOsFiles(e) {
    return e.dataTransfer && e.dataTransfer.types && Array.from(e.dataTransfer.types).includes('Files');
  }
  window.addEventListener('dragenter', (e) => {
    if (!hasOsFiles(e)) return;
    e.preventDefault();
    dragDepth += 1;
    $('drop-overlay').hidden = false;
  });
  window.addEventListener('dragover', (e) => {
    if (!hasOsFiles(e)) return;
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
  });
  window.addEventListener('dragleave', (e) => {
    if (!hasOsFiles(e)) return;
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) $('drop-overlay').hidden = true;
  });
  window.addEventListener('drop', (e) => {
    if (!hasOsFiles(e)) return;
    e.preventDefault();
    dragDepth = 0;
    $('drop-overlay').hidden = true;
    const files = e.dataTransfer ? Array.from(e.dataTransfer.files || []) : [];
    if (files.length && window.chrome && window.chrome.webview && typeof window.chrome.webview.postMessageWithAdditionalObjects === 'function') {
      window.chrome.webview.postMessageWithAdditionalObjects({ action: 'drop-import', payload: {} }, files);
    } else {
      toast(t('toast.useImportBtn'), true);
    }
  });

  // Host message listener
  if (window.chrome && window.chrome.webview) {
    window.chrome.webview.addEventListener('message', (event) => {
      const msg = event.data;
      if (!msg || typeof msg !== 'object') return;
      if (msg.type === 'state' && msg.state) {
        renderAll(msg.state);
      } else if (msg.type === 'import-preview') {
        renderImportModal(msg);
      } else if (msg.type === 'drag-overlay') {
        $('drop-overlay').hidden = !msg.active;
      } else if (msg.type === 'launch-status' && msg.status) {
        renderLaunchStatus(msg.status);
      } else if (msg.type === 'update-status') {
        handleUpdateStatus(msg);
      } else if (msg.type === 'update-result' && msg.result) {
        handleUpdateResult(msg.result);
      } else if (msg.type === 'toast') {
        toast(msg.message || '', !!msg.error);
      }
    });
  }

  applyStaticI18n();
  post('ready');
})();
