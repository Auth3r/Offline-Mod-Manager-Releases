using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace OfflineModManager
{
    internal sealed class WebViewHost : UserControl
    {
        private const string Origin = "https://mod-manager.invalid";
        private const string EntryUrl = Origin + "/index.html";
        private const long MaxPreviewBytes = 8 * 1024 * 1024;
        private static readonly object runtimeLock = new object();
        private static bool assemblyRegistered;
        private static IntPtr loaderHandle;

        private readonly WebView2 browser = new WebView2();
        private readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 16 * 1024 * 1024 };
        private readonly object previewLock = new object();
        private Dictionary<string, string> previewMap = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);

        internal event Action<string, Dictionary<string, object>, string[]> MessageReceived;
        internal bool Ready { get; private set; }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr LoadLibraryEx(string path, IntPtr file, uint flags);

        internal WebViewHost()
        {
            Dock = DockStyle.Fill;
            browser.Dock = DockStyle.Fill;
            Controls.Add(browser);
        }

        private static bool IsReparsePoint(string path)
        {
            return File.Exists(path) && (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0;
        }

        internal static void RegisterAssemblyResolver()
        {
            lock (runtimeLock)
            {
                if (assemblyRegistered) return;
                assemblyRegistered = true;
                AppDomain.CurrentDomain.AssemblyResolve += delegate(object sender, ResolveEventArgs args)
                {
                    string name = new AssemblyName(args.Name).Name;
                    if (name != "Microsoft.Web.WebView2.Core" && name != "Microsoft.Web.WebView2.WinForms") return null;
                    return Assembly.Load(ReadEmbedded("OMM.WebView2." + name + ".dll"));
                };
            }
        }

        internal static void PrepareRuntime(string dataDirectory)
        {
            RegisterAssemblyResolver();
            lock (runtimeLock)
            {
                if (loaderHandle != IntPtr.Zero) return;
                byte[] bytes = ReadEmbedded("OMM.WebView2.WebView2Loader.dll");
                string sdkDir = Path.Combine(dataDirectory, "webview2-sdk");
                Directory.CreateDirectory(sdkDir);
                string loaderPath = Path.Combine(sdkDir, "WebView2Loader.dll");
                if (IsReparsePoint(loaderPath))
                    throw new IOException("拒绝加载符号链接 DLL: " + loaderPath);

                bool same = false;
                if (File.Exists(loaderPath))
                {
                    using (SHA256 sha = SHA256.Create())
                        same = Convert.ToBase64String(sha.ComputeHash(File.ReadAllBytes(loaderPath))) ==
                               Convert.ToBase64String(sha.ComputeHash(bytes));
                }
                if (!same)
                {
                    string temp = loaderPath + "." + Guid.NewGuid().ToString("N") + ".tmp";
                    try
                    {
                        File.WriteAllBytes(temp, bytes);
                        if (File.Exists(loaderPath)) File.Replace(temp, loaderPath, null);
                        else File.Move(temp, loaderPath);
                    }
                    finally
                    {
                        if (File.Exists(temp)) File.Delete(temp);
                    }
                }
                loaderHandle = LoadLibraryEx(loaderPath, IntPtr.Zero, 0x00000100 | 0x00000800);
                if (loaderHandle == IntPtr.Zero)
                    throw new IOException("无法加载 WebView2Loader.dll (" + Marshal.GetLastWin32Error() + ")");
            }
        }

        private static byte[] ReadEmbedded(string name)
        {
            using (Stream input = typeof(WebViewHost).Assembly.GetManifestResourceStream(name))
            {
                if (input == null) throw new FileNotFoundException("缺少内嵌资源: " + name);
                using (MemoryStream ms = new MemoryStream()) { input.CopyTo(ms); return ms.ToArray(); }
            }
        }

        private static string SniffImageMime(byte[] bytes)
        {
            if (bytes == null || bytes.Length < 12) return null;
            if (bytes[0] == 0x89 && bytes[1] == 0x50 && bytes[2] == 0x4E && bytes[3] == 0x47) return "image/png";
            if (bytes[0] == 0xFF && bytes[1] == 0xD8 && bytes[2] == 0xFF) return "image/jpeg";
            if (bytes[0] == 0x52 && bytes[1] == 0x49 && bytes[2] == 0x46 && bytes[3] == 0x46 &&
                bytes[8] == 0x57 && bytes[9] == 0x45 && bytes[10] == 0x42 && bytes[11] == 0x50) return "image/webp";
            return null;
        }

        internal void UpdatePreviews(string gameId, IEnumerable<Dictionary<string, object>> mods)
        {
            var next = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            if (mods != null)
            {
                foreach (var mod in mods)
                {
                    object idObj, prevObj;
                    if (mod.TryGetValue("id", out idObj) && mod.TryGetValue("preview_path", out prevObj))
                    {
                        string id = Convert.ToString(idObj);
                        string p = Convert.ToString(prevObj);
                        if (!string.IsNullOrWhiteSpace(id) && !string.IsNullOrWhiteSpace(p) && File.Exists(p) && !IsReparsePoint(p))
                            next["/preview/" + gameId + "/" + id] = p;
                    }
                }
            }
            lock (previewLock) { previewMap = next; }
        }

        internal async Task InitializeAsync(string dataDirectory, double zoom)
        {
            PrepareRuntime(dataDirectory);
            CoreWebView2Environment env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(dataDirectory, "webview2"));
            if (IsDisposed) return;
            await browser.EnsureCoreWebView2Async(env);
            if (IsDisposed) return;
            browser.ZoomFactor = zoom;

            CoreWebView2 core = browser.CoreWebView2;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.IsZoomControlEnabled = false;
            core.Settings.IsGeneralAutofillEnabled = false;
            core.Settings.IsPasswordAutosaveEnabled = false;

            core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
            core.WebResourceRequested += delegate(object sender, CoreWebView2WebResourceRequestedEventArgs e)
            {
                Uri uri;
                if (!Uri.TryCreate(e.Request.Uri, UriKind.Absolute, out uri)) return;
                byte[] bytes = null;
                string contentType = "text/plain";
                string resName = null;

                if (uri.GetLeftPart(UriPartial.Authority) == Origin)
                {
                    string p = uri.AbsolutePath;
                    if (p == "/index.html") { resName = "index.html"; contentType = "text/html"; }
                    else if (p == "/styles.css") { resName = "styles.css"; contentType = "text/css"; }
                    else if (p == "/app.js") { resName = "app.js"; contentType = "application/javascript"; }
                    else if (p == "/assets/game-icon.png") { resName = "game-icon.png"; contentType = "image/png"; }
                    else if (p == "/assets/launcher-poster.jpg") { resName = "launcher-poster.jpg"; contentType = "image/jpeg"; }
                    else if (p.StartsWith("/preview/", StringComparison.OrdinalIgnoreCase))
                    {
                        string localPath = null;
                        lock (previewLock) { previewMap.TryGetValue(p, out localPath); }
                        try
                        {
                            if (!string.IsNullOrEmpty(localPath) && File.Exists(localPath) && !IsReparsePoint(localPath))
                            {
                                var info = new FileInfo(localPath);
                                if (info.Length > 0 && info.Length <= MaxPreviewBytes)
                                {
                                    byte[] raw = File.ReadAllBytes(localPath);
                                    string mime = SniffImageMime(raw);
                                    if (mime != null)
                                    {
                                        bytes = raw;
                                        contentType = mime;
                                        resName = "preview";
                                    }
                                }
                            }
                        }
                        catch (IOException) { }
                        catch (UnauthorizedAccessException) { }
                    }
                }

                if (bytes == null)
                    bytes = resName == null ? new byte[0] : ReadEmbedded("OMM.UI." + resName);

                e.Response = env.CreateWebResourceResponse(
                    new MemoryStream(bytes),
                    resName == null ? 404 : 200,
                    resName == null ? "Not Found" : "OK",
                    "Content-Type: " + contentType + "; charset=utf-8\r\n" +
                    "Cache-Control: no-store\r\n" +
                    "Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'none'; connect-src 'none'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
                );
            };

            core.NavigationStarting += delegate(object sender, CoreWebView2NavigationStartingEventArgs e)
            {
                if (e.Uri != EntryUrl && !e.Uri.StartsWith(EntryUrl + "#", StringComparison.Ordinal))
                    e.Cancel = true;
            };
            core.NewWindowRequested += delegate(object sender, CoreWebView2NewWindowRequestedEventArgs e) { e.Handled = true; };
            core.DownloadStarting += delegate(object sender, CoreWebView2DownloadStartingEventArgs e) { e.Cancel = true; };
            core.PermissionRequested += delegate(object sender, CoreWebView2PermissionRequestedEventArgs e) { e.State = CoreWebView2PermissionState.Deny; };

            core.WebMessageReceived += delegate(object sender, CoreWebView2WebMessageReceivedEventArgs e)
            {
                if (e.Source != EntryUrl && !e.Source.StartsWith(EntryUrl + "#", StringComparison.Ordinal)) return;
                try
                {
                    var msg = json.Deserialize<Dictionary<string, object>>(e.WebMessageAsJson);
                    object actionObj, payloadObj;
                    if (msg == null || !msg.TryGetValue("action", out actionObj) || !(actionObj is string)) return;
                    string action = (string)actionObj;
                    if (action == "ready") Ready = true;
                    var payload = msg.TryGetValue("payload", out payloadObj) ? payloadObj as Dictionary<string, object> : null;

                    var filePaths = new List<string>();
                    if (e.AdditionalObjects != null)
                    {
                        foreach (object obj in e.AdditionalObjects)
                        {
                            var fileObj = obj as CoreWebView2File;
                            if (fileObj != null && !string.IsNullOrWhiteSpace(fileObj.Path))
                                filePaths.Add(fileObj.Path);
                        }
                    }
                    var handler = MessageReceived;
                    if (handler != null) handler(action, payload ?? new Dictionary<string, object>(), filePaths.ToArray());
                }
                catch (ArgumentException) { }
            };

            core.Navigate(EntryUrl);
        }

        internal void SetZoom(double zoom)
        {
            if (browser.CoreWebView2 != null) browser.ZoomFactor = zoom;
        }

        internal void Send(object message)
        {
            if (!Ready || IsDisposed || browser.CoreWebView2 == null) return;
            browser.CoreWebView2.PostWebMessageAsJson(json.Serialize(message));
        }
    }
}
