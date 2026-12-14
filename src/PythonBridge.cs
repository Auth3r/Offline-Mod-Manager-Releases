using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using Microsoft.Win32;

namespace OfflineModManager
{
    internal sealed class PythonBridge
    {
        private readonly string appRoot;
        private readonly string pythonExe;
        private readonly string serviceScript;
        private readonly SemaphoreSlim callGate = new SemaphoreSlim(1, 1);
        private readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 16 * 1024 * 1024 };

        internal string PythonExecutable
        {
            get { return this.pythonExe; }
        }

        internal PythonBridge(string appRoot)
            : this(appRoot, ResolvePython(Path.GetFullPath(appRoot)))
        {
        }

        internal PythonBridge(string appRoot, string resolvedPythonExecutable)
        {
            this.appRoot = Path.GetFullPath(appRoot);
            this.serviceScript = Path.Combine(this.appRoot, "backend", "manager_service.py");
            if (!File.Exists(this.serviceScript))
                throw new FileNotFoundException("找不到后台服务脚本: " + this.serviceScript);
            if (string.IsNullOrWhiteSpace(resolvedPythonExecutable) || !File.Exists(resolvedPythonExecutable))
                throw new FileNotFoundException("找不到指定的 Python 运行时: " + resolvedPythonExecutable);
            this.pythonExe = resolvedPythonExecutable;
        }

        private static bool VerifyPythonVersion(string exePath)
        {
            try
            {
                if ((File.GetAttributes(exePath) & FileAttributes.ReparsePoint) != 0) return false;
                var psi = new ProcessStartInfo
                {
                    FileName = exePath,
                    Arguments = "-B -c \"import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)\"",
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true
                };
                using (var p = Process.Start(psi))
                {
                    if (p == null) return false;
                    if (!p.WaitForExit(5000)) { try { p.Kill(); } catch { } return false; }
                    return p.ExitCode == 0;
                }
            }
            catch (Exception)
            {
                return false;
            }
        }

        internal static string ResolvePython(string appRoot)
        {
            string bundled = Path.Combine(appRoot, "runtime", "python.exe");
            if (File.Exists(bundled) && VerifyPythonVersion(bundled)) return bundled;

            string pathEnv = Environment.GetEnvironmentVariable("PATH") ?? "";
            foreach (string dir in pathEnv.Split(Path.PathSeparator))
            {
                if (string.IsNullOrWhiteSpace(dir)) continue;
                try
                {
                    string cand = Path.Combine(dir.Trim(), "python.exe");
                    if (File.Exists(cand) && cand.IndexOf("WindowsApps", StringComparison.OrdinalIgnoreCase) < 0 && VerifyPythonVersion(cand))
                        return cand;
                }
                catch (ArgumentException) { }
            }

            foreach (RegistryHive hive in new[] { RegistryHive.CurrentUser, RegistryHive.LocalMachine })
            {
                try
                {
                    using (RegistryKey baseKey = RegistryKey.OpenBaseKey(hive, RegistryView.Registry64))
                    using (RegistryKey core = baseKey.OpenSubKey(@"SOFTWARE\Python\PythonCore"))
                    {
                        if (core == null) continue;
                        string[] versions = core.GetSubKeyNames();
                        Array.Sort(versions, StringComparer.OrdinalIgnoreCase);
                        Array.Reverse(versions);
                        foreach (string ver in versions)
                        {
                            using (RegistryKey ip = core.OpenSubKey(ver + @"\InstallPath"))
                            {
                                string exe = ip == null ? null : Convert.ToString(ip.GetValue("ExecutablePath"));
                                if (!string.IsNullOrWhiteSpace(exe) && File.Exists(exe) && VerifyPythonVersion(exe)) return exe;
                            }
                        }
                    }
                }
                catch (Exception) { }
            }

            throw new FileNotFoundException("未找到可用 Python 3.11+ 运行时，请将便携 Python 放在 runtime\\python.exe 或安装 Python 3.11+。");
        }

        internal async Task<Dictionary<string, object>> CallAsync(string action, object payload, int timeoutMs = 60000)
        {
            return await CallCancelableAsync(action, payload, timeoutMs, CancellationToken.None).ConfigureAwait(false);
        }

        internal async Task<Dictionary<string, object>> CallCancelableAsync(
            string action,
            object payload,
            int timeoutMs,
            CancellationToken cancellationToken)
        {
            await callGate.WaitAsync(cancellationToken).ConfigureAwait(false);
            try
            {
                return await Task.Run(() => CallSync(action, payload, timeoutMs, cancellationToken), cancellationToken).ConfigureAwait(false);
            }
            finally
            {
                callGate.Release();
            }
        }

        internal Dictionary<string, object> CallSync(string action, object payload, int timeoutMs = 60000)
        {
            return CallSync(action, payload, timeoutMs, CancellationToken.None);
        }

        internal Dictionary<string, object> CallSync(
            string action,
            object payload,
            int timeoutMs,
            CancellationToken cancellationToken)
        {
            cancellationToken.ThrowIfCancellationRequested();
            string reqJson = json.Serialize(new Dictionary<string, object>
            {
                { "app_root", appRoot },
                { "action", action },
                { "payload", payload ?? new Dictionary<string, object>() }
            });

            var psi = new ProcessStartInfo
            {
                FileName = pythonExe,
                Arguments = "-B -X utf8 \"" + serviceScript + "\"",
                WorkingDirectory = appRoot,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardInput = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8,
                StandardErrorEncoding = Encoding.UTF8
            };
            psi.EnvironmentVariables["PYTHONUTF8"] = "1";
            psi.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1";

            using (var proc = Process.Start(psi))
            {
                if (proc == null) throw new InvalidOperationException("无法启动 Python 后台进程");
                using (cancellationToken.Register(delegate
                {
                    try { if (!proc.HasExited) proc.Kill(); } catch { }
                }))
                {
                    using (var writer = new StreamWriter(proc.StandardInput.BaseStream, new UTF8Encoding(false)))
                    {
                        writer.Write(reqJson);
                    }

                    Task<string> stdoutTask = proc.StandardOutput.ReadToEndAsync();
                    Task<string> stderrTask = proc.StandardError.ReadToEndAsync();

                    if (!proc.WaitForExit(timeoutMs))
                    {
                        try { proc.Kill(); } catch { }
                        cancellationToken.ThrowIfCancellationRequested();
                        throw new TimeoutException("后台服务响应超时（" + timeoutMs + "ms）");
                    }

                    cancellationToken.ThrowIfCancellationRequested();
                    Task.WaitAll(stdoutTask, stderrTask);
                    string stdout = stdoutTask.Result;
                    string stderr = stderrTask.Result;

                    if (proc.ExitCode != 0 && string.IsNullOrWhiteSpace(stdout))
                        throw new InvalidOperationException("后台退出码 " + proc.ExitCode + ": " + stderr);
                    if (string.IsNullOrWhiteSpace(stdout))
                        throw new InvalidOperationException("后台无输出: " + stderr);

                    var resp = json.Deserialize<Dictionary<string, object>>(stdout);
                    if (resp == null)
                        throw new InvalidOperationException("后台响应无法解析");
                    if (proc.ExitCode != 0 && !resp.ContainsKey("error"))
                        throw new InvalidOperationException("后台退出码 " + proc.ExitCode);
                    return resp;
                }
            }
        }
    }
}
