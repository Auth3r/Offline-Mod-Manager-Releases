'use strict';
(() => {
  const state = {
    data: null,
    selectedModId: null,
    activeCategory: 'ALL',
    statusFilter: 'all',
    searchQuery: '',
    importSession: null,
    promptCallback: null,
    launchRunning: false,
  };

  const $ = (id) => document.getElementById(id);

  function post(action, payload = {}) {
    if (window.chrome && window.chrome.webview) {
      window.chrome.webview.postMessage({ action, payload });
    }
  }

  function toast(msg, isError = false) {
    const el = document.createElement('div');
    el.className = 'toast' + (isError ? ' err' : '');
    el.textContent = msg;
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
      mods: 'MOD 序列',
      paths: '路径与配置',
      about: '适配器与关于'
    };

    if (!Object.prototype.hasOwnProperty.call(titles, page)) {
      return;
    }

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
        g.display_name || g.game_id || '未知游戏'
      );

      const shortName = String(
        g.short_name || g.game_id || 'MOD'
      );

      const subtitle = String(
        g.subtitle || g.game_id || ''
      );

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
          .join('，')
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
        display_name: '未选择游戏',
        short_name: '—',
        subtitle: '',
        supports_runtime_hook: false
      };

    const cs = data.client_status || {};
    const ms = data.managed_status || {};
    const gs = data.game_state || {};

    const gameName = String(
      game.display_name || game.game_id || '未选择游戏'
    );

    const subtitle = String(game.subtitle || '');

    const targetPath =
      gs.target_mod_dir || '未配置部署目录';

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
      txt.textContent = cs.revision ? `${cs.revision} · ${cs.hook_count || 0} Hook 就绪` : '路径就绪';
      railState.textContent = cs.revision || '已校验';
      railState.className = 'ok';
    } else if (cs.configured) {
      chip.className = 'chip err';
      dot.className = 'dot err';
      txt.textContent = cs.message || '校验未通过';
      railState.textContent = '异常';
      railState.className = 'warn';
    } else {
      chip.className = 'chip off';
      dot.className = 'dot';
      txt.textContent = cs.message || '未配置主程序';
      railState.textContent = '待配置';
      railState.className = 'dim';
    }

    chip.title = txt.textContent;

    $('rail-game-name').title =
      gameName;

    $('rail-client-state').title =
      cs.message || railState.textContent;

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
      opt.textContent = `${p.name} (${p.enabled_count}/${p.entry_count})`;
      if (data.active_profile && p.id === data.active_profile.id) opt.selected = true;
      sel.appendChild(opt);
    }
    $('btn-del-profile').disabled = !data.active_profile || data.active_profile.id === 'default';

    // Footer
    $('footer-dot').className = 'dot ' + (cs.verified ? 'ok' : 'idle');
    $('footer-status').textContent = cs.message || '就绪';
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
    $('cfg-game-heading').textContent = `${game.display_name} 路径与部署设置`;
    $('cfg-exe-path').textContent = gs.game_exe || '未选择';
    $('cfg-target-path').textContent = gs.target_mod_dir || '未配置';
    $('cfg-lib-path').textContent = gs.mod_library_dir || '—';
    $('cfg-launch-entry').textContent = gs.launch_entry_dir || '未配置';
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
      row.querySelector('p').textContent = g.notes || '';
      adHost.appendChild(row);
    }
  }

  function updateLaunchControls(game) {
    const canLaunch = Boolean(game && game.supports_launch);
    $('btn-launch-game').hidden = !canLaunch || state.launchRunning;
    $('btn-stop-game').hidden = !canLaunch || !state.launchRunning;
  }

  function renderLaunchStatus(status) {
    if (!status || typeof status !== 'object') return;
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
        text.textContent = '启动中…';
      } else if (text.textContent === '启动中…') {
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
      text.textContent = `宿主已拉起 PID ${status.host_pid || ''}`;
      return;
    }

    if (kind === 'game-started') {
      badge.hidden = false;
      badge.className = 'chip ok';
      dot.className = 'dot ok';
      text.textContent = `游戏运行中 PID ${status.pid || ''}`;
      return;
    }

    if (kind === 'mount-event') {
      badge.hidden = false;
      badge.className = 'chip ok';
      dot.className = 'dot ok';
      if (status.stage === 'observer_ready') {
        text.textContent = '10/10 Hook 已注入，等待游戏读包';
      } else if (status.stage === 'mount_leave' && status.accepted) {
        text.textContent = `已放行挂载: ${status.mod_id || 'MOD'}`;
      }
      return;
    }

    if (kind === 'stop-requested') {
      badge.hidden = false;
      badge.className = 'chip off';
      dot.className = 'dot idle';
      text.textContent = '正在结束本局…';
      return;
    }

    if (kind === 'launch-error') {
      state.launchRunning = false;
      $('btn-launch-game').disabled = false;
      updateLaunchControls(game);
      badge.hidden = false;
      badge.className = 'chip err';
      dot.className = 'dot err';
      text.textContent = '启动失败';
      return;
    }

    if (kind === 'exited') {
      state.launchRunning = false;
      $('btn-launch-game').disabled = false;
      updateLaunchControls(game);
      badge.hidden = false;
      badge.className = 'chip off';
      dot.className = 'dot idle';
      text.textContent = `已退出 (码 ${status.exit_code ?? 0})`;
    }
  }

  function renderCategories(data) {
    const bar = $('category-bar');
    bar.innerHTML = '';
    const allBtn = document.createElement('button');
    allBtn.className = 'cat-pill';
    allBtn.textContent = `全部 (${(data.mods || []).length})`;
    allBtn.setAttribute('aria-pressed', state.activeCategory === 'ALL' ? 'true' : 'false');
    allBtn.addEventListener('click', () => { state.activeCategory = 'ALL'; renderModList(state.data); renderCategories(state.data); });
    bar.appendChild(allBtn);

    for (const cat of data.categories || []) {
      const count = (data.mods || []).filter((m) => (m.category || '其他') === cat).length;
      const btn = document.createElement('button');
      btn.className = 'cat-pill';
      btn.textContent = count > 0 ? `${cat} (${count})` : cat;
      btn.setAttribute('aria-pressed', state.activeCategory === cat ? 'true' : 'false');
      btn.addEventListener('click', () => { state.activeCategory = cat; renderModList(state.data); renderCategories(state.data); });
      bar.appendChild(btn);
    }

    const addBtn = document.createElement('button');
    addBtn.className = 'cat-pill';
    addBtn.textContent = '+ 新建分类';
    addBtn.addEventListener('click', () => {
      openPrompt('新建分类标签', '输入分类名，如：特效 / 语音', (val) => {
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
        title.textContent = '没有匹配的 MOD';

        description.textContent =
          '尝试更换搜索关键词、分类或启用状态。';
      } else {
        title.textContent = 'MOD 仓库为空';

        description.textContent =
          '将 ZIP、RAR、7Z 压缩包、文件夹或完整三件套拖入窗口，即可开始导入。';
      }

      empty.append(icon, title, description);

      const action = document.createElement('button');

      action.type = 'button';
      action.className = 'btn ghost sm';

      if (allMods.length) {
        action.textContent = '清除筛选';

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
          导入 MOD
        `;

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
        `${mod.name || mod.id}，${
          mod.enabled ? '已启用' : '未启用'
        }`
      );

      row.setAttribute(
        'aria-current',
        selected ? 'true' : 'false'
      );

      row.innerHTML = `
        <span
          class="drag-handle"
          title="按住拖动调整加载优先级"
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
          title="启用或停用"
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

      const rank = row.querySelector('.rank-badge');
      const toggle = row.querySelector('.switch');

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
        `${mod.enabled ? '停用' : '启用'} ${
          mod.name || mod.id
        }`
      );

      name.textContent = mod.name || mod.pak_stem || mod.id;
      name.title = name.textContent;

      category.textContent = mod.category || '其他';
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
          ? '冲突'
          : '覆盖';

        badges.appendChild(badge);
      }

      const dot = document.createElement('span');

      dot.className =
        'dot ' + (mod.hashes_verified ? 'ok' : 'err');

      dot.title = mod.hashes_verified
        ? 'SHA256 核验通过'
        : '文件异常';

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
      item.textContent = prefix + String(message);

      fragment.appendChild(item);
    }

    for (const message of blocking) {
      appendMessage(message, 'err', '阻塞 · ');
    }

    for (const message of warnings) {
      appendMessage(message, 'warn', '覆盖 · ');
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

    message.textContent = '暂无预览图';

    if (!mod || !url) return;

    message.textContent = '正在载入预览图…';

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

      message.textContent = '预览图不可用';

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

      img.alt = `${mod.name || mod.id} 预览图`;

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
      title.textContent = 'MOD 详情';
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
      option.textContent = category;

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
        hash.textContent = '未提供哈希';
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
          <label class="field"><span>显示名称</span><input type="text" class="input f-name"></label>
          <label class="field"><span>分类</span><select class="select f-cat"></select></label>
          <label class="field"><span>目标角色</span><input type="text" class="input f-char" placeholder="可选，如：蕾雯"></label>
          <label class="field"><span>目标槽位</span><input type="text" class="input f-slot" placeholder="可选，如：056"></label>
        </div>
        <label class="field"><span>简介</span><textarea class="textarea f-notes" rows="2"></textarea></label>
      `;
      card.querySelector('strong').textContent = cand.name || '';
      card.querySelector('.tag-src').textContent = cand.has_manifest ? '自带清单' : '自动识别';
      card.querySelector('.pak-stem').textContent = cand.pak_stem || '';
      card.querySelector('.f-name').value = cand.name || '';
      card.querySelector('.f-char').value = cand.target_character || '';
      card.querySelector('.f-slot').value = cand.target_slot || '';
      card.querySelector('.f-notes').value = cand.notes || '';
      const sel = card.querySelector('.f-cat');
      for (const c of cats) {
        const opt = document.createElement('option');
        opt.value = c; opt.textContent = c;
        if (c === (cand.category || '服装')) opt.selected = true;
        sel.appendChild(opt);
      }
      host.appendChild(card);
    });
    $('import-modal').hidden = false;
  }

  function renderAll(data) {
    if (!data || typeof data !== 'object') return;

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
  }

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
    openPrompt('新建 / 另存配置方案', '例如：蕾雯测试套 / 纯净对比', (name) => {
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
      toast('请使用“导入包/文件”按钮选择文件', true);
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
      } else if (msg.type === 'toast') {
        toast(msg.message || '', !!msg.error);
      }
    });
  }

  post('ready');
})();
