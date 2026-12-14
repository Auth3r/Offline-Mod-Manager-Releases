'use strict';
// Standardized, profile-driven PAK/IoStore mount hook.
// Expects `const modMountConfig = {...};` prepended by mod_mount/driver.py.
(() => {
  if (typeof modMountConfig !== 'object' || modMountConfig === null) {
    throw Error('Missing modMountConfig');
  }
  if (modMountConfig.mode !== 'observe' && modMountConfig.mode !== 'apply') {
    throw Error('Invalid modMountConfig.mode: ' + String(modMountConfig.mode));
  }
  const profile = modMountConfig.client_profile;
  if (!profile || !Array.isArray(profile.functions) || !profile.offsets) {
    throw Error('Invalid modMountConfig.client_profile');
  }

  const base = Process.mainModule.base;
  const emitLimit = typeof modMountConfig.emit_limit === 'number' ? modMountConfig.emit_limit : 512;
  let emitted = 0;

  function event(row) {
    if (emitted++ < emitLimit) {
      send({mod_mount: true, utc: Date.now(), ...row});
    }
  }

  function norm(path) {
    return typeof path === 'string' ? path.replace(/\\/g, '/').toLowerCase() : '';
  }

  function wide(p) {
    if (p.isNull()) return '';
    const units = [];
    for (let i = 0; i < 2048; i++) {
      const u = p.add(i * 2).readU16();
      if (u === 0) return String.fromCharCode(...units);
      units.push(u);
    }
    throw Error('Path exceeded observation bound');
  }

  function filename(obj) {
    const n = obj.add(profile.offsets.pak_file_filename_len).readS32();
    if (n < 1 || n > 2048) return '';
    return obj.add(profile.offsets.pak_file_filename_ptr).readPointer().readUtf16String(n).replace(/\0$/, '');
  }

  // Build exact path lookup across all registered MOD triads.
  const exactMap = new Map();
  const mods = Array.isArray(modMountConfig.mods) ? modMountConfig.mods : [];
  for (const mod of mods) {
    if (!mod || typeof mod.id !== 'string') continue;
    if (typeof mod.pak_path === 'string') {
      const pakNorm = norm(mod.pak_path);
      exactMap.set(pakNorm, {mod, ext: 'pak'});
      exactMap.set(pakNorm.replace(/\.pak$/, '.sig'), {mod, ext: 'sig'});
    }
    if (typeof mod.utoc_path === 'string') {
      exactMap.set(norm(mod.utoc_path), {mod, ext: 'utoc'});
    }
    if (typeof mod.ucas_path === 'string') {
      exactMap.set(norm(mod.ucas_path), {mod, ext: 'ucas'});
    }
  }

  function matchTarget(path) {
    const hit = exactMap.get(norm(path));
    return hit ? hit.mod : null;
  }

  function matchExactPatch(path, expectedExt) {
    if (modMountConfig.mode !== 'apply') return null;
    const hit = exactMap.get(norm(path));
    if (!hit || hit.ext !== expectedExt) return null;
    if (hit.mod.sha256_verified !== true) return null;
    return hit.mod;
  }

  const requiredHooks = [
    'Mount',
    'PakConstructor',
    'CreatePakReader',
    'Initialize',
    'LoadSignature',
    'IoStoreMount',
    'MountAllPaks',
    'TocRead',
    'TocSignatureGate',
    'TocUnsignedResume',
  ];
  const fnByName = new Map();
  for (const row of profile.functions) {
    fnByName.set(row.name, row);
  }
  for (const name of requiredHooks) {
    const row = fnByName.get(name);
    if (!row) throw Error('Missing required hook in profile: ' + name);
    const actual = Array.from(
      new Uint8Array(base.add(row.rva).readByteArray(16)),
      b => b.toString(16).padStart(2, '0')
    ).join('');
    if (actual !== row.bytes.toLowerCase()) {
      throw Error('Mount hook signature mismatch at ' + name + ' (0x' + row.rva.toString(16) + ')');
    }
  }

  function hook(name, callbacks) {
    const row = fnByName.get(name);
    Interceptor.attach(base.add(row.rva), callbacks);
  }

  hook('MountAllPaks', {
    onEnter() {
      if (typeof profile.wildcard_rva !== 'number') return;
      try {
        const text = base.add(profile.wildcard_rva);
        const n = text.add(8).readS32();
        const cap = text.add(12).readS32();
        if (n < 0 || n > cap || cap > 2048) throw Error('Wildcard FString bound');
        event({
          stage: 'mount_all_enter',
          wildcard: n ? text.readPointer().readUtf16String(n).replace(/\0$/, '') : '',
        });
      } catch (e) {
        event({stage: 'wildcard_observation_error', reason: String(e)});
      }
    },
  });

  hook('Mount', {
    onEnter(args) {
      try {
        const path = wide(args[1]);
        this.mod = matchTarget(path);
        if (this.mod) {
          event({
            stage: 'mount_enter',
            mod_id: this.mod.id,
            path,
            order: args[2].toInt32(),
            signed_policy: args[0].add(profile.offsets.pak_platform_signed_policy).readU8(),
          });
        }
      } catch (e) {
        event({stage: 'mount_observation_error', reason: String(e)});
      }
    },
    onLeave(retval) {
      if (this.mod) {
        event({
          stage: 'mount_leave',
          mod_id: this.mod.id,
          accepted: (retval.toInt32() & 255) !== 0,
        });
      }
    },
  });

  hook('PakConstructor', {
    onEnter(args) {
      try {
        const path = wide(args[2]);
        this.mod = matchTarget(path);
        this.obj = args[0];
        if (this.mod) {
          event({
            stage: 'constructor_enter',
            mod_id: this.mod.id,
            path,
            signed_input: args[3].toInt32(),
          });
        }
        const applied = matchExactPatch(path, 'pak');
        if (applied) {
          args[3] = ptr(0);
          event({
            stage: 'exact_custom_patch_input',
            mod_id: applied.id,
            signed_input: 0,
            platform_policy_unchanged: true,
            exact_path_and_hashes_required: true,
          });
        } else if (/(?:^|[\\/])M1-Windows\.pak$/i.test(path)) {
          event({stage: 'original_asset_input', signed_input: args[3].toInt32(), changed: false});
        }
      } catch (e) {
        event({stage: 'constructor_observation_error', reason: String(e)});
      }
    },
    onLeave() {
      if (!this.mod) return;
      try {
        event({
          stage: 'constructor_leave',
          mod_id: this.mod.id,
          signed: this.obj.add(profile.offsets.pak_file_signed).readU8(),
          valid: this.obj.add(profile.offsets.pak_file_valid).readU8(),
        });
      } catch (e) {
        event({stage: 'constructor_leave_observation_error', reason: String(e)});
      }
    },
  });

  for (const name of ['CreatePakReader', 'Initialize']) {
    hook(name, {
      onEnter(args) {
        try {
          this.obj = args[0];
          this.mod = matchTarget(filename(this.obj));
          if (this.mod) {
            event({
              stage: name + '_enter',
              mod_id: this.mod.id,
              signed: this.obj.add(profile.offsets.pak_file_signed).readU8(),
            });
          }
        } catch (_) {
          this.mod = null;
        }
      },
      onLeave(retval) {
        if (!this.mod) return;
        try {
          event({
            stage: name + '_leave',
            mod_id: this.mod.id,
            valid: this.obj.add(profile.offsets.pak_file_valid).readU8(),
            returned_null: retval.isNull(),
          });
        } catch (e) {
          event({stage: name + '_observation_error', reason: String(e)});
        }
      },
    });
  }

  hook('LoadSignature', {
    onEnter(args) {
      try {
        this.path = wide(args[1]);
        this.mod = matchTarget(this.path);
        this.out = args[0];
        if (this.mod) {
          event({stage: 'signature_enter', mod_id: this.mod.id, path: this.path});
        }
      } catch (_) {
        this.mod = null;
      }
    },
    onLeave() {
      if (!this.mod) return;
      try {
        event({
          stage: 'signature_leave',
          mod_id: this.mod.id,
          table_null: this.out.readPointer().isNull(),
        });
      } catch (e) {
        event({stage: 'signature_observation_error', reason: String(e)});
      }
    },
  });

  hook('IoStoreMount', {
    onEnter(args) {
      try {
        this.path = wide(args[2]);
        this.mod = matchTarget(this.path);
        this.out = args[1];
        if (this.mod) {
          event({
            stage: 'iostore_enter',
            mod_id: this.mod.id,
            path: this.path,
            order: args[3].toInt32(),
          });
        }
      } catch (_) {
        this.mod = null;
      }
    },
    onLeave() {
      if (!this.mod) return;
      try {
        const code = this.out.readS32();
        event({
          stage: 'iostore_leave',
          mod_id: this.mod.id,
          status_code: code,
          status_text: code === 0 ? '' : this.out.add(4).readUtf16String(128).split('\0')[0],
        });
      } catch (e) {
        event({stage: 'iostore_observation_error', reason: String(e)});
      }
    },
  });

  const tocFrames = new Map();
  hook('TocRead', {
    onEnter(args) {
      const frames = tocFrames.get(this.threadId) || [];
      while (frames.length && this.context.sp.compare(frames[frames.length - 1].sp) >= 0) {
        frames.pop();
      }
      const path = (() => {
        try {
          return wide(args[1]);
        } catch (e) {
          event({stage: 'toc_read_observation_error', reason: String(e)});
          return '';
        }
      })();
      const applied = matchExactPatch(path, 'utoc');
      const observed = matchTarget(path);
      this.frame = {
        status: args[0],
        resource: args[3],
        sp: this.context.sp,
        matchMod: applied,
        observedMod: observed,
      };
      frames.push(this.frame);
      tocFrames.set(this.threadId, frames);
      if (observed) {
        event({stage: 'toc_read_enter', mod_id: observed.id, path});
      }
    },
    onLeave() {
      const frames = tocFrames.get(this.threadId);
      if (frames && frames[frames.length - 1] === this.frame) {
        frames.pop();
      } else {
        tocFrames.delete(this.threadId);
      }
      if (!frames || !frames.length) tocFrames.delete(this.threadId);
      if (this.frame && this.frame.observedMod) {
        try {
          event({
            stage: 'toc_read_leave',
            mod_id: this.frame.observedMod.id,
            status_code: this.frame.status.readS32(),
          });
        } catch (e) {
          event({stage: 'toc_read_leave_observation_error', reason: String(e)});
        }
      }
    },
  });

  if (modMountConfig.mode === 'apply') {
    const gate = fnByName.get('TocSignatureGate');
    const safe = [0, 1, 8, 9];
    const {toc_unsigned_flags: legacy, toc_unsigned_flags_allowed: list} = profile.offsets;
    // v1.0.0 cached sessions contain only the scalar 9.
    const allowed = list === undefined && legacy === 9
      ? safe
      : safe.filter(f => Array.isArray(list) && list.includes(f));
    Interceptor.attach(base.add(gate.rva), function () {
      try {
        const frames = tocFrames.get(this.threadId);
        const frame = frames && frames[frames.length - 1];
        if (
          !frame ||
          !frame.matchMod ||
          !this.context.r12.equals(frame.status) ||
          !this.context.r15.equals(frame.resource) ||
          this.context.sp.compare(frame.sp) >= 0
        ) {
          return;
        }
        const raw = this.context.r14;
        const flags = raw.toInt32() & 0xff;
        if (!allowed.includes(flags) || !raw.equals(ptr(flags))) {
          event({
            stage: 'exact_custom_toc_unsigned_flags_rejected',
            mod_id: frame.matchMod.id,
            flags,
            r14: raw.toString(),
            allowed_flags: allowed,
          });
          return;
        }
        const prev = this.context.rax.toInt32() & 255;
        this.context.rax = this.context.rax.and(ptr('0xffffffffffffff00'));
        event({
          stage: 'exact_custom_toc_unsigned_policy_result',
          mod_id: frame.matchMod.id,
          flags,
          previous_policy_result: prev,
          adjusted_policy_result: 0,
          original_resource_policy_unchanged: true,
          status_not_fabricated: true,
        });
      } catch (e) {
        event({stage: 'toc_branch_observation_error', reason: String(e)});
      }
    });
  }

  const fileOpenResults = new Set();
  try {
    const createFile = typeof Module.getGlobalExportByName === 'function'
      ? Module.getGlobalExportByName('CreateFileW')
      : Module.getExportByName('kernel32.dll', 'CreateFileW');
    Interceptor.attach(createFile, {
      onEnter(args) {
        try {
          this.path = wide(args[0]);
          this.mod = matchTarget(this.path);
        } catch (_) {
          this.mod = null;
        }
      },
      onLeave(retval) {
        if (!this.mod) return;
        const failed = retval.equals(ptr('0xffffffffffffffff'));
        const key = norm(this.path) + ':' + failed;
        if (!fileOpenResults.has(key)) {
          fileOpenResults.add(key);
          event({
            stage: 'CreateFileW',
            mod_id: this.mod.id,
            path: this.path,
            failed,
            last_error: this.lastError,
          });
        }
      },
    });
  } catch (e) {
    event({stage: 'optional_file_observation_unavailable', reason: String(e)});
  }

  const locCheck = profile.loc_fallback_mounted_check || (
    String(profile.revision || '') === '782063'
      ? {rva: 69897678, bytes: '44396c24387569488b5c24304885db0f'}
      : null
  );
  if (modMountConfig.mode === 'apply' && locCheck) {
    const locSig = Array.from(
      new Uint8Array(base.add(locCheck.rva).readByteArray(16)),
      b => b.toString(16).padStart(2, '0')
    ).join('');
    if (locSig !== String(locCheck.bytes || '').toLowerCase()) {
      event({
        stage: 'loc_fallback_signature_mismatch',
        rva: locCheck.rva,
      });
    } else {
      const m1PakPattern = /(?:^|[\\/])M1-Windows\.pak$/i;
      let locRedirectReported = false;
      Interceptor.attach(base.add(locCheck.rva), function () {
        try {
          const count = this.context.rsp.add(0x38).readS32();
          const arrPtr = this.context.rsp.add(0x30).readPointer();
          if (count < 2 || count > 512 || arrPtr.isNull()) return;
          const readFString = slot => {
            const len = slot.add(8).readS32();
            if (len <= 0 || len > 2048) return '';
            const p = slot.readPointer();
            return p.isNull() ? '' : p.readUtf16String(len - 1);
          };
          const first = readFString(arrPtr);
          if (!first || m1PakPattern.test(first)) return;
          for (let i = 1; i < count; i++) {
            const slotI = arrPtr.add(i * 16);
            const candidate = readFString(slotI);
            if (candidate && m1PakPattern.test(candidate)) {
              // Swap the 16-byte FString ownership slots inside this local TArray copy only.
              const tmp = Memory.alloc(16);
              Memory.copy(tmp, arrPtr, 16);
              Memory.copy(arrPtr, slotI, 16);
              Memory.copy(slotI, tmp, 16);
              if (!locRedirectReported) {
                locRedirectReported = true;
                event({
                  stage: 'loc_fallback_redirected',
                  previous_first: first,
                  selected: candidate,
                  mounted_count: count,
                });
              }
              break;
            }
          }
        } catch (e) {
          event({stage: 'loc_fallback_error', reason: String(e)});
        }
      });
    }
  }

  Interceptor.flush();
  event({
    stage: 'observer_ready',
    read_only: modMountConfig.mode !== 'apply',
    mode: modMountConfig.mode,
    revision: profile.revision || '',
    mod_count: mods.length,
    hooked_functions: profile.functions.map(r => r.name),
  });
})();
