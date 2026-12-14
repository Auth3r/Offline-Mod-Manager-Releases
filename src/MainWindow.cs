using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace OfflineModManager
{
    internal sealed class MainWindow : Form
    {
        private readonly string appRoot;
        private readonly bool selfTest;
        private readonly bool postUpdate;
        private readonly PythonBridge bridge;
        private readonly PythonBridge updateBridge;
        private readonly UpdateHost updateHost;
        private readonly WebViewHost webView;
        private readonly LaunchCoordinator launchCoordinator = new LaunchCoordinator();
        private readonly SemaphoreSlim uiActionGate = new SemaphoreSlim(1, 1);
        private readonly SemaphoreSlim updateGate = new SemaphoreSlim(1, 1);
        private readonly CancellationTokenSource updateCts = new CancellationTokenSource();
        private Dictionary<string, object> latestState;
        private Dictionary<string, object> updateCandidate;
        private bool updateCheckStarted;
        private bool updatePreparing;
        private bool updateHandoff;
        private bool closing;
        internal int SelfTestExitCode { get; private set; }

        internal MainWindow(string appRoot, bool selfTest = false, bool postUpdate = false)
        {
            this.appRoot = appRoot;
            this.selfTest = selfTest;
            this.postUpdate = postUpdate;
            this.SelfTestExitCode = 1;
            this.bridge = new PythonBridge(appRoot);
            this.updateBridge = new PythonBridge(appRoot, this.bridge.PythonExecutable);
            this.updateHost = new UpdateHost(appRoot, this.bridge.PythonExecutable);
            this.webView = new WebViewHost();

            Text = "Offline MOD Manager";
            StartPosition = FormStartPosition.CenterScreen;
            MinimumSize = new Size(920, 620);
            BackColor = Color.FromArgb(5, 9, 15);
            if (selfTest)
            {
                ShowInTaskbar = false;
                WindowState = FormWindowState.Minimized;
            }
            SetProductIcon();

            using (Graphics g = CreateGraphics())
            {
                double scale = g.DpiX / 96.0;
                Rectangle area = Screen.FromControl(this).WorkingArea;
                ClientSize = new Size(Math.Min((int)(1360 * scale), area.Width - 48), Math.Min((int)(840 * scale), area.Height - 72));
            }

            Controls.Add(webView);
            launchCoordinator.StatusChanged += OnLaunchStatusChanged;
            webView.MessageReceived += async (action, payload, droppedPaths) =>
            {
                await HandleMessageAsync(action, payload, droppedPaths);
            };
            Shown += async delegate { await InitializeUiAsync(); };
        }

        private bool IsEnglish()
        {
            return latestState != null && latestState.ContainsKey("language") && Equals(latestState["language"], "en");
        }

        private string L(string zh, string en)
        {
            return IsEnglish() ? en : zh;
        }

        private void OnLaunchStatusChanged(object sender, LaunchStatusEventArgs e)
        {
            if (IsDisposed || !IsHandleCreated) return;
            try
            {
                BeginInvoke((Action)(delegate
                {
                    if (IsDisposed) return;
                    webView.Send(new { type = "launch-status", status = e.Data });
                    object tObj = e.Data.ContainsKey("type") ? e.Data["type"] : null;
                    string t = Convert.ToString(tObj ?? "");
                    if (t == "launch-error")
                    {
                        string msg = Convert.ToString(e.Data.ContainsKey("message") ? e.Data["message"] : L("启动失败", "Launch failed"));
                        webView.Send(new { type = "toast", error = true, message = msg });
                    }
                    else if (t == "stop-requested")
                    {
                        webView.Send(new { type = "toast", error = false, message = L("正在结束游戏并收束本局进程树…", "Stopping game and cleaning up session process tree…") });
                    }
                }));
            }
            catch (ObjectDisposedException) { }
            catch (InvalidOperationException) { }
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            closing = true;
            try { updateCts.Cancel(); } catch (Exception) { }
            try
            {
                launchCoordinator.Dispose();
            }
            catch (Exception) { }
            base.OnFormClosing(e);
        }

        private void SetProductIcon()
        {
            try
            {
                using (Stream s = typeof(MainWindow).Assembly.GetManifestResourceStream("OMM.UI.app.ico"))
                {
                    if (s != null) Icon = new Icon(s);
                }
            }
            catch (Exception) { }
        }

        private async Task InitializeUiAsync()
        {
            try
            {
                var resp = await bridge.CallAsync("get-state", null);
                double zoom = 1.0;
                Dictionary<string, object> st = resp.ContainsKey("state") ? resp["state"] as Dictionary<string, object> : null;
                if (st != null)
                {
                    latestState = st;
                    if (st.ContainsKey("zoom")) zoom = Convert.ToDouble(st["zoom"]);
                }
                await webView.InitializeAsync(Path.Combine(appRoot, "data"), zoom);
            }
            catch (Exception ex)
            {
                if (selfTest)
                {
                    Console.Error.WriteLine("SELF_TEST_FAIL: " + ex);
                    SelfTestExitCode = 2;
                    Close();
                }
                else
                {
                    MessageBox.Show(this, "MOD 管理器初始化失败：\n" + ex.Message, "Offline MOD Manager", MessageBoxButtons.OK, MessageBoxIcon.Error);
                }
            }
        }

        private void PushStateResponse(Dictionary<string, object> resp, string successToast = null)
        {
            if (resp.ContainsKey("ok") && Equals(resp["ok"], false))
            {
                webView.Send(new { type = "toast", error = true, message = Convert.ToString(resp.ContainsKey("error") ? resp["error"] : "操作失败") });
                return;
            }
            Dictionary<string, object> st = resp.ContainsKey("state") ? resp["state"] as Dictionary<string, object> : null;
            if (st != null)
            {
                latestState = st;
                string gid = st.ContainsKey("active_game_id") ? Convert.ToString(st["active_game_id"]) : "";
                var modsList = new List<Dictionary<string, object>>();
                System.Collections.IEnumerable seq = st.ContainsKey("mods") ? st["mods"] as System.Collections.IEnumerable : null;
                if (seq != null)
                {
                    foreach (object item in seq)
                    {
                        var d = item as Dictionary<string, object>;
                        if (d != null) modsList.Add(d);
                    }
                }
                webView.UpdatePreviews(gid, modsList);
                if (st.ContainsKey("zoom")) webView.SetZoom(Convert.ToDouble(st["zoom"]));
                webView.Send(new { type = "state", state = st });
            }
            if (!string.IsNullOrEmpty(successToast))
                webView.Send(new { type = "toast", error = false, message = successToast });
        }

        private async Task HandleMessageAsync(string action, Dictionary<string, object> payload, string[] droppedPaths)
        {
            // Intercept updater & external link actions BEFORE uiActionGate so slow checks never block normal UI
            if (action == "check-update")
            {
                await CheckUpdateAsync(true);
                return;
            }
            if (action == "apply-update")
            {
                await ApplyUpdateAsync();
                return;
            }
            if (action == "open-update-link")
            {
                string target = payload != null && payload.ContainsKey("target") ? Convert.ToString(payload["target"]) : "";
                OpenUpdateLink(target);
                return;
            }
            if (action == "prepare-update" || action == "consume-update-result")
            {
                webView.Send(new { type = "toast", error = true, message = L("内部更新接口不可直接调用", "Internal update action rejected") });
                return;
            }

            if (updatePreparing || updateHandoff)
            {
                webView.Send(new { type = "toast", error = true, message = L("正在准备更新，请稍候…", "Preparing update, please wait…") });
                return;
            }

            await uiActionGate.WaitAsync();
            try
            {
                if (action == "ready")
                {
                    var resp = await bridge.CallAsync("get-state", null);
                    PushStateResponse(resp);
                    if (selfTest)
                    {
                        if (Equals(resp.ContainsKey("ok") ? resp["ok"] : false, true))
                        {
                            SelfTestExitCode = 0;
                            Console.WriteLine("SELF_TEST_WEBVIEW_OK");
                        }
                        Close();
                    }
                    else if (!updateCheckStarted)
                    {
                        updateCheckStarted = true;
                        StartStartupUpdatesSafely();
                    }
                    return;
                }

                if (action == "drop-import")
                {
                    if (droppedPaths == null || droppedPaths.Length == 0) return;
                    var resp = await bridge.CallAsync("inspect-import", new Dictionary<string, object> { { "paths", droppedPaths } });
                    if (Equals(resp["ok"], false))
                    {
                        webView.Send(new { type = "toast", error = true, message = Convert.ToString(resp["error"]) });
                        return;
                    }
                    webView.Send(new { type = "import-preview", stage_dir = resp["stage_dir"], candidates = resp["candidates"] });
                    return;
                }

                if (action == "pick-import-files")
                {
                    using (var dlg = new OpenFileDialog())
                    {
                        dlg.Title = L("选择 MOD 压缩包或文件（支持多选）", "Select MOD Archives or Files (Multi-select)");
                        dlg.Multiselect = true;
                        dlg.Filter = L(
                            "MOD 压缩包或文件 (*.zip;*.rar;*.7z;*.pak;*.utoc;*.ucas)|*.zip;*.rar;*.7z;*.pak;*.utoc;*.ucas|所有文件 (*.*)|*.*",
                            "MOD Archives or Files (*.zip;*.rar;*.7z;*.pak;*.utoc;*.ucas)|*.zip;*.rar;*.7z;*.pak;*.utoc;*.ucas|All Files (*.*)|*.*");
                        if (dlg.ShowDialog(this) != DialogResult.OK || dlg.FileNames.Length == 0) return;
                        var resp = await bridge.CallAsync("inspect-import", new Dictionary<string, object> { { "paths", dlg.FileNames } });
                        if (Equals(resp["ok"], false))
                        {
                            webView.Send(new { type = "toast", error = true, message = Convert.ToString(resp["error"]) });
                            return;
                        }
                        webView.Send(new { type = "import-preview", stage_dir = resp["stage_dir"], candidates = resp["candidates"] });
                    }
                    return;
                }

                if (action == "pick-game-exe")
                {
                    using (var dlg = new OpenFileDialog())
                    {
                        dlg.Title = L("选择游戏主程序可执行文件", "Select Game Executable");
                        dlg.Filter = L("可执行程序 (*.exe)|*.exe", "Executable (*.exe)|*.exe");
                        if (dlg.ShowDialog(this) != DialogResult.OK) return;
                        var resp = await bridge.CallAsync("set-game-paths", new Dictionary<string, object> { { "game_exe", dlg.FileName } });
                        PushStateResponse(resp, L("已更新游戏主程序路径", "Game executable updated"));
                    }
                    return;
                }

                if (action == "pick-target-dir")
                {
                    using (var dlg = new FolderBrowserDialog())
                    {
                        dlg.Description = L(
                            "选择目标 MOD 部署目录（TFD 请直接选下方“隔离启动入口”自动识别 UserDir\\Saved\\Paks；勿选游戏本体 M1\\Saved\\Paks）",
                            "Select MOD deploy directory (For TFD, select Launch Entry below to auto-detect UserDir\\Saved\\Paks; do NOT select game root M1\\Saved\\Paks)");
                        if (dlg.ShowDialog(this) != DialogResult.OK) return;
                        var resp = await bridge.CallAsync("set-game-paths", new Dictionary<string, object> { { "target_mod_dir", dlg.SelectedPath } });
                        PushStateResponse(resp, L("已更新目标 MOD 目录", "Target MOD directory updated"));
                    }
                    return;
                }

                if (action == "pick-launch-entry")
                {
                    using (var dlg = new FolderBrowserDialog())
                    {
                        dlg.Description = L(
                            "选择独立启动器入口目录（须包含 offline_entry.py 与 runtime\\python.exe）",
                            "Select isolated launcher entry directory (must contain offline_entry.py and runtime\\python.exe)");
                        if (dlg.ShowDialog(this) != DialogResult.OK) return;
                        var resp = await bridge.CallAsync("set-game-paths", new Dictionary<string, object> { { "launch_entry_dir", dlg.SelectedPath } });
                        PushStateResponse(resp, L("已更新启动入口并自动同步主程序与 UserDir\\Saved\\Paks", "Launch entry updated and paths auto-synced"));
                    }
                    return;
                }

                if (action == "launch-with-mods")
                {
                    if (launchCoordinator.IsRunning)
                    {
                        webView.Send(new { type = "toast", error = true, message = L("当前已有游戏正在运行，请勿并发启动", "A game session is already running") });
                        return;
                    }
                    var applyResp = await bridge.CallAsync("apply-mods", null);
                    if (Equals(applyResp.ContainsKey("ok") ? applyResp["ok"] : false, false))
                    {
                        PushStateResponse(applyResp);
                        return;
                    }
                    PushStateResponse(applyResp);
                    var prepResp = await bridge.CallAsync("prepare-launch", null);
                    if (Equals(prepResp.ContainsKey("ok") ? prepResp["ok"] : false, false))
                    {
                        PushStateResponse(prepResp);
                        return;
                    }
                    var launchCfg = prepResp.ContainsKey("launch") ? prepResp["launch"] as Dictionary<string, object> : null;
                    if (launchCfg == null)
                    {
                        webView.Send(new { type = "toast", error = true, message = L("启动预检返回格式异常", "Unexpected launch preflight response") });
                        return;
                    }
                    string runId = "omm-" + DateTime.UtcNow.ToString("yyyyMMdd-HHmmss");
                    launchCoordinator.Start(
                        bridge.PythonExecutable,
                        Convert.ToString(launchCfg["runner_script"]),
                        Convert.ToString(launchCfg["entry_dir"]),
                        Convert.ToString(launchCfg["hook_mode"]),
                        Convert.ToString(launchCfg["mount_session_json"]),
                        Convert.ToString(launchCfg["observer_js"]),
                        runId,
                        0);
                    webView.Send(new { type = "toast", error = false, message = L("正在拉起游戏并注入挂载勾子…", "Launching game and injecting mount hooks…") });
                    return;
                }

                if (action == "stop-launched-game")
                {
                    if (!launchCoordinator.IsRunning)
                    {
                        webView.Send(new { type = "launch-status", status = new { type = "running", value = false } });
                        return;
                    }
                    await launchCoordinator.StopAsync();
                    return;
                }

                if (action == "pick-mod-preview")
                {
                    using (var dlg = new OpenFileDialog())
                    {
                        dlg.Title = L("选择 MOD 预览图片", "Select MOD Preview Image");
                        dlg.Filter = L(
                            "图片文件 (*.png;*.jpg;*.jpeg;*.webp)|*.png;*.jpg;*.jpeg;*.webp",
                            "Image Files (*.png;*.jpg;*.jpeg;*.webp)|*.png;*.jpg;*.jpeg;*.webp");
                        if (dlg.ShowDialog(this) != DialogResult.OK) return;
                        payload["preview_source"] = dlg.FileName;
                        var resp = await bridge.CallAsync("update-mod", payload);
                        PushStateResponse(resp, L("已更新预览图", "Preview image updated"));
                    }
                    return;
                }

                if (action == "open-target-dir" || action == "open-library-dir" || action == "open-mod-dir")
                {
                    OpenFolderFromState(action, payload);
                    return;
                }

                if (action == "restore-clean")
                {
                    if (MessageBox.Show(this,
                        L("确定清空当前游戏部署目录中由管理器放置的 MOD 文件并还原纯净状态？\n（仅删除托管清单登记的文件，绝不触及原版或未托管文件）",
                          "Clear all manager-deployed MOD files in the target directory and restore clean state?\n(Only files tracked in the managed manifest are removed; vanilla and unmanaged files remain untouched.)"),
                        L("确认还原纯净原装", "Confirm Clean Restore"), MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes)
                        return;
                }

                if (action == "delete-mod")
                {
                    if (MessageBox.Show(this,
                        L("确定从本地 MOD 仓库删除该 MOD？此操作不可撤销。",
                          "Delete this MOD from the local library? This cannot be undone."),
                        L("确认删除 MOD", "Confirm Delete MOD"), MessageBoxButtons.YesNo, MessageBoxIcon.Warning) != DialogResult.Yes)
                        return;
                }

                var result = await bridge.CallAsync(action, payload);
                string toastText = null;
                if (action == "apply-mods") toastText = L("已按当前优先顺序完成部署", "Deployed active load order");
                else if (action == "restore-clean") toastText = L("已清空托管 MOD 并还原纯净状态", "Cleared managed MODs and restored clean state");
                else if (action == "commit-import") toastText = L("MOD 已导入本地仓库", "MOD imported to library");
                else if (action == "update-mod") toastText = L("已保存 MOD 信息", "MOD metadata saved");
                else if (action == "delete-mod") toastText = L("已删除 MOD", "MOD deleted");
                PushStateResponse(result, toastText);
            }
            catch (Exception ex)
            {
                webView.Send(new { type = "toast", error = true, message = ex.Message });
            }
            finally
            {
                uiActionGate.Release();
            }
        }

        private void OpenFolderFromState(string action, Dictionary<string, object> payload)
        {
            if (latestState == null) return;
            string dir = null;
            if (action == "open-target-dir" && latestState.ContainsKey("game_state"))
            {
                var gs = latestState["game_state"] as Dictionary<string, object>;
                if (gs != null) dir = Convert.ToString(gs.ContainsKey("target_mod_dir") ? gs["target_mod_dir"] : "");
            }
            else if (action == "open-library-dir" && latestState.ContainsKey("game_state"))
            {
                var gs2 = latestState["game_state"] as Dictionary<string, object>;
                if (gs2 != null) dir = Convert.ToString(gs2.ContainsKey("mod_library_dir") ? gs2["mod_library_dir"] : "");
            }
            else if (action == "open-mod-dir" && payload.ContainsKey("id") && latestState.ContainsKey("mods"))
            {
                var mods = latestState["mods"] as System.Collections.IEnumerable;
                if (mods != null)
                {
                    string id = Convert.ToString(payload["id"]);
                    foreach (object item in mods)
                    {
                        var m = item as Dictionary<string, object>;
                        if (m != null && Convert.ToString(m["id"]) == id)
                        {
                            dir = Convert.ToString(m["mod_dir"]);
                            break;
                        }
                    }
                }
            }
            if (string.IsNullOrWhiteSpace(dir))
            {
                webView.Send(new { type = "toast", error = true, message = "对应目录尚未配置" });
                return;
            }
            string fullDir = Path.GetFullPath(dir);
            if (Directory.Exists(fullDir) && (File.GetAttributes(fullDir) & FileAttributes.ReparsePoint) != 0)
            {
                webView.Send(new { type = "toast", error = true, message = "拒绝打开符号链接目录" });
                return;
            }
            if (!Directory.Exists(fullDir))
            {
                if (action == "open-mod-dir")
                {
                    webView.Send(new { type = "toast", error = true, message = "MOD 目录不存在" });
                    return;
                }
                Directory.CreateDirectory(fullDir);
            }
            Process.Start("explorer.exe", fullDir);
        }

        private void SendUpdateStatus(string status, bool manual, object updateObj = null, string errorCode = null)
        {
            if (IsDisposed || closing) return;
            try
            {
                Action sendAction = delegate
                {
                    if (IsDisposed || closing) return;
                    webView.Send(new
                    {
                        type = "update-status",
                        status = status,
                        manual = manual,
                        update = updateObj,
                        error_code = errorCode
                    });
                };
                if (InvokeRequired) BeginInvoke(sendAction);
                else sendAction();
            }
            catch (ObjectDisposedException) { }
            catch (InvalidOperationException) { }
        }

        private async void StartStartupUpdatesSafely()
        {
            try
            {
                await ConsumeUpdateResultAsync();
                if (closing || updateCts.IsCancellationRequested) return;
                if (!postUpdate)
                {
                    await Task.Delay(1500, updateCts.Token);
                }
                if (closing || updateCts.IsCancellationRequested) return;
                await CheckUpdateAsync(false);
            }
            catch (OperationCanceledException) { }
            catch (Exception) { }
        }

        private async Task ConsumeUpdateResultAsync()
        {
            try
            {
                var resp = await updateBridge.CallCancelableAsync("consume-update-result", null, 5000, updateCts.Token);
                if (resp != null && Equals(resp.ContainsKey("ok") ? resp["ok"] : false, true) && resp.ContainsKey("result") && resp["result"] != null)
                {
                    var resObj = resp["result"];
                    if (!IsDisposed && !closing)
                    {
                        Action sendAction = delegate
                        {
                            if (!IsDisposed && !closing)
                                webView.Send(new { type = "update-result", result = resObj });
                        };
                        if (InvokeRequired) BeginInvoke(sendAction);
                        else sendAction();
                    }
                }
            }
            catch (Exception) { }
        }

        private async Task CheckUpdateAsync(bool manual)
        {
            if (closing || updatePreparing || updateHandoff) return;
            if (!await updateGate.WaitAsync(0))
            {
                return;
            }
            try
            {
                if (manual)
                {
                    SendUpdateStatus("checking", true, updateCandidate, null);
                }
                var resp = await updateBridge.CallCancelableAsync(
                    "check-update",
                    new Dictionary<string, object> { { "manual", manual } },
                    10000,
                    updateCts.Token);

                var upd = resp != null && resp.ContainsKey("update") ? resp["update"] as Dictionary<string, object> : null;
                if (upd == null)
                {
                    if (manual) SendUpdateStatus("error", true, updateCandidate, "network_unavailable");
                    return;
                }

                string st = Convert.ToString(upd.ContainsKey("status") ? upd["status"] : "error");
                if (st == "update_available")
                {
                    updateCandidate = upd;
                    SendUpdateStatus("update_available", manual, upd, null);
                }
                else if (st == "up_to_date")
                {
                    updateCandidate = null;
                    SendUpdateStatus("up_to_date", manual, upd, null);
                }
                else
                {
                    string errCode = Convert.ToString(upd.ContainsKey("error_code") ? upd["error_code"] : "network_unavailable");
                    if (manual)
                    {
                        SendUpdateStatus("error", true, updateCandidate, errCode);
                    }
                    else if (updateCandidate != null)
                    {
                        SendUpdateStatus("update_available", false, updateCandidate, null);
                    }
                }
            }
            catch (OperationCanceledException) { }
            catch (Exception)
            {
                if (manual) SendUpdateStatus("error", true, updateCandidate, "network_unavailable");
            }
            finally
            {
                updateGate.Release();
            }
        }

        private async Task ApplyUpdateAsync()
        {
            if (closing || updateHandoff) return;
            if (!await updateGate.WaitAsync(0))
            {
                return;
            }

            bool uiLocked = false;
            try
            {
                if (updateCandidate == null)
                {
                    SendUpdateStatus("error", true, null, "no_candidate");
                    return;
                }
                if (launchCoordinator.IsRunning)
                {
                    SendUpdateStatus("error", true, updateCandidate, "game_running");
                    webView.Send(new { type = "toast", error = true, message = L("请先退出游戏再更新", "Close the game before updating") });
                    return;
                }
                if (!UpdateHost.IsPortableInstall(appRoot))
                {
                    SendUpdateStatus("error", true, updateCandidate, "dev_workspace");
                    webView.Send(new { type = "toast", error = true, message = L("开发目录仅支持检查更新，请使用发布包安装目录测试自动更新", "Development builds support update checks only") });
                    return;
                }
                if (!UpdateHost.IsWritableInstall(appRoot))
                {
                    SendUpdateStatus("error", true, updateCandidate, "read_only");
                    webView.Send(new { type = "toast", error = true, message = L("当前安装目录不可写，请将管理器移至可写目录", "Installation directory is read-only") });
                    return;
                }

                string embeddedVer = UpdateHost.GetEmbeddedVersion();
                string backendVer = latestState != null && latestState.ContainsKey("app_version") ? Convert.ToString(latestState["app_version"]) : "";
                if (!string.IsNullOrEmpty(embeddedVer) && !string.IsNullOrEmpty(backendVer) && embeddedVer != backendVer)
                {
                    SendUpdateStatus("error", true, updateCandidate, "version_mismatch");
                    webView.Send(new { type = "toast", error = true, message = L("宿主与后台版本不一致，请下载完整包覆盖更新", "Host and backend version mismatch; download full package") });
                    return;
                }

                await uiActionGate.WaitAsync(updateCts.Token);
                uiLocked = true;

                if (launchCoordinator.IsRunning)
                {
                    SendUpdateStatus("error", true, updateCandidate, "game_running");
                    return;
                }

                updatePreparing = true;
                SendUpdateStatus("preparing", true, updateCandidate, null);

                string targetVer = Convert.ToString(updateCandidate["latest_version"]);
                string manifestSha = Convert.ToString(updateCandidate["manifest_sha256"]);

                var prepResp = await updateBridge.CallCancelableAsync(
                    "prepare-update",
                    new Dictionary<string, object>
                    {
                        { "expected_version", targetVer },
                        { "expected_manifest_sha256", manifestSha }
                    },
                    150000,
                    updateCts.Token);

                if (prepResp == null || !Equals(prepResp.ContainsKey("ok") ? prepResp["ok"] : false, true))
                {
                    string errCode = prepResp != null && prepResp.ContainsKey("error_code") ? Convert.ToString(prepResp["error_code"]) : "prepare_failed";
                    SendUpdateStatus("error", true, updateCandidate, errCode);
                    return;
                }

                var stage = prepResp.ContainsKey("stage") ? prepResp["stage"] as Dictionary<string, object> : null;
                if (stage == null)
                {
                    SendUpdateStatus("error", true, updateCandidate, "prepare_failed");
                    return;
                }

                string txId = Convert.ToString(stage["transaction_id"]);
                string stageVer = Convert.ToString(stage["to_version"]);
                string stageSha = Convert.ToString(stage["stage_manifest_sha256"]);
                if (string.IsNullOrEmpty(txId) || stageVer != targetVer || string.IsNullOrEmpty(stageSha))
                {
                    SendUpdateStatus("error", true, updateCandidate, "invalid_patch");
                    return;
                }

                if (closing || launchCoordinator.IsRunning)
                {
                    SendUpdateStatus("error", true, updateCandidate, "game_running");
                    return;
                }

                using (var handoff = await updateHost.StartApplyAsync(txId, stageVer, stageSha, updateCts.Token))
                {
                    updateHandoff = true;
                    SendUpdateStatus("restarting", true, updateCandidate, null);
                    handoff.SendGo();
                }

                Action closeAction = delegate
                {
                    if (!IsDisposed) Close();
                };
                if (InvokeRequired) BeginInvoke(closeAction);
                else closeAction();
            }
            catch (OperationCanceledException) { }
            catch (Exception)
            {
                updateHandoff = false;
                SendUpdateStatus("error", true, updateCandidate, "apply_failed");
            }
            finally
            {
                updatePreparing = false;
                if (uiLocked) uiActionGate.Release();
                updateGate.Release();
            }
        }

        private void OpenUpdateLink(string target)
        {
            var cfg = UpdateHost.LoadEmbeddedVersionConfig();
            string url = null;
            if (target == "nexus" && cfg.ContainsKey("nexus_url"))
                url = Convert.ToString(cfg["nexus_url"]);
            else if (target == "github" && cfg.ContainsKey("github_releases_url"))
                url = Convert.ToString(cfg["github_releases_url"]);

            if (string.IsNullOrWhiteSpace(url) || !url.StartsWith("https://", StringComparison.OrdinalIgnoreCase))
                return;
            try
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = url,
                    UseShellExecute = true
                });
            }
            catch (Exception ex)
            {
                webView.Send(new { type = "toast", error = true, message = ex.Message });
            }
        }
    }
}
