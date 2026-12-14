using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace OfflineModManager
{
    internal sealed class UpdateHandoff : IDisposable
    {
        private Process process;
        private FileStream scriptHold;
        private bool sentGo;

        internal UpdateHandoff(Process process, FileStream scriptHold)
        {
            this.process = process;
            this.scriptHold = scriptHold;
        }

        internal void SendGo()
        {
            if (sentGo || process == null) return;
            sentGo = true;
            try
            {
                if (scriptHold != null)
                {
                    scriptHold.Dispose();
                    scriptHold = null;
                }
                process.StandardInput.WriteLine("GO");
                process.StandardInput.Flush();
                process.StandardInput.Close();
            }
            catch (Exception) { }
            // Detach process handle so applier survives host exit
            try { process.Dispose(); } catch (Exception) { }
            process = null;
        }

        public void Dispose()
        {
            if (scriptHold != null)
            {
                try { scriptHold.Dispose(); } catch (Exception) { }
                scriptHold = null;
            }
            if (process != null)
            {
                if (!sentGo)
                {
                    try { process.StandardInput.Close(); } catch (Exception) { }
                    try { if (!process.HasExited) process.Kill(); } catch (Exception) { }
                }
                try { process.Dispose(); } catch (Exception) { }
                process = null;
            }
        }
    }

    internal sealed class UpdateHost
    {
        private const string UpdateWorkspace = ".omm-update";
        private readonly string appRoot;
        private readonly string pythonExe;

        [StructLayout(LayoutKind.Sequential)]
        private struct FILETIME
        {
            public uint dwLowDateTime;
            public uint dwHighDateTime;
        }

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool GetProcessTimes(
            IntPtr hProcess,
            out FILETIME lpCreationTime,
            out FILETIME lpExitTime,
            out FILETIME lpKernelTime,
            out FILETIME lpUserTime);

        internal UpdateHost(string appRoot, string pythonExecutable)
        {
            this.appRoot = Path.GetFullPath(appRoot);
            this.pythonExe = pythonExecutable;
        }

        internal static string ComputeInstallHash(string appRoot)
        {
            string norm = Path.GetFullPath(appRoot).TrimEnd('\\', '/').ToLowerInvariant();
            using (var sha = SHA256.Create())
            {
                byte[] digest = sha.ComputeHash(Encoding.UTF8.GetBytes(norm));
                var sb = new StringBuilder(24);
                for (int i = 0; i < 12; i++) sb.Append(digest[i].ToString("x2"));
                return sb.ToString();
            }
        }

        internal static string GetInstallationMutexName(string appRoot)
        {
            return "Local\\OfflineModManager_Instance_" + ComputeInstallHash(appRoot);
        }

        internal static string GetWriterMutexName(string appRoot)
        {
            return "Local\\OfflineModManager_UpdateWriter_" + ComputeInstallHash(appRoot);
        }

        internal static bool IsWriterActive(string appRoot)
        {
            Mutex existing = null;
            try
            {
                if (Mutex.TryOpenExisting(GetWriterMutexName(appRoot), out existing))
                {
                    return true;
                }
                return false;
            }
            catch (Exception)
            {
                return false;
            }
            finally
            {
                if (existing != null) existing.Dispose();
            }
        }

        internal static bool HasPendingRecovery(string appRoot)
        {
            try
            {
                string journal = Path.Combine(Path.GetFullPath(appRoot), UpdateWorkspace, "journal.json");
                return File.Exists(journal);
            }
            catch (Exception)
            {
                return false;
            }
        }

        internal static bool IsPortableInstall(string appRoot)
        {
            try
            {
                string normRoot = Path.GetFullPath(appRoot).TrimEnd('\\', '/');
                string normBase = Path.GetFullPath(AppDomain.CurrentDomain.BaseDirectory).TrimEnd('\\', '/');
                if (!string.Equals(normRoot, normBase, StringComparison.OrdinalIgnoreCase))
                    return false;
                if (Directory.Exists(Path.Combine(normRoot, ".git")))
                    return false;
                return File.Exists(Path.Combine(normRoot, "ModManager.exe"));
            }
            catch (Exception)
            {
                return false;
            }
        }

        internal static bool IsWritableInstall(string appRoot)
        {
            try
            {
                string ws = Path.Combine(Path.GetFullPath(appRoot), UpdateWorkspace);
                Directory.CreateDirectory(ws);
                string probe = Path.Combine(ws, ".write-probe-" + Guid.NewGuid().ToString("N") + ".tmp");
                using (var fs = new FileStream(probe, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                {
                    fs.WriteByte(1);
                }
                File.Delete(probe);
                return true;
            }
            catch (Exception)
            {
                return false;
            }
        }

        internal static Dictionary<string, object> LoadEmbeddedVersionConfig()
        {
            using (Stream s = typeof(UpdateHost).Assembly.GetManifestResourceStream("OMM.Update.version.json"))
            {
                if (s == null) return new Dictionary<string, object>();
                using (var r = new StreamReader(s, Encoding.UTF8))
                {
                    var ser = new JavaScriptSerializer();
                    return ser.Deserialize<Dictionary<string, object>>(r.ReadToEnd()) ?? new Dictionary<string, object>();
                }
            }
        }

        internal static string GetEmbeddedVersion()
        {
            var cfg = LoadEmbeddedVersionConfig();
            return cfg.ContainsKey("version") ? Convert.ToString(cfg["version"]) : "";
        }

        private static long GetCurrentProcessCreationTicks()
        {
            using (var cur = Process.GetCurrentProcess())
            {
                FILETIME ct, et, kt, ut;
                if (GetProcessTimes(cur.Handle, out ct, out et, out kt, out ut))
                {
                    return ((long)ct.dwHighDateTime << 32) | ct.dwLowDateTime;
                }
            }
            return 0;
        }

        private static string QuoteArg(string arg)
        {
            if (string.IsNullOrEmpty(arg)) return "\"\"";
            bool needs = false;
            for (int i = 0; i < arg.Length; i++)
            {
                char c = arg[i];
                if (char.IsWhiteSpace(c) || c == '"') { needs = true; break; }
            }
            if (!needs) return arg;
            var sb = new StringBuilder();
            sb.Append('"');
            int backslashes = 0;
            for (int i = 0; i < arg.Length; i++)
            {
                char c = arg[i];
                if (c == '\\')
                {
                    backslashes++;
                }
                else if (c == '"')
                {
                    sb.Append('\\', backslashes * 2 + 1);
                    sb.Append('"');
                    backslashes = 0;
                }
                else
                {
                    if (backslashes > 0) { sb.Append('\\', backslashes); backslashes = 0; }
                    sb.Append(c);
                }
            }
            if (backslashes > 0) sb.Append('\\', backslashes * 2);
            sb.Append('"');
            return sb.ToString();
        }

        private static string ExtractEmbeddedApplier(out FileStream holdStream)
        {
            string tempDir = Path.GetFullPath(Path.GetTempPath());
            if ((File.GetAttributes(tempDir) & FileAttributes.ReparsePoint) != 0)
                throw new InvalidOperationException("Temporary directory is a reparse point");

            byte[] scriptBytes;
            using (Stream s = typeof(UpdateHost).Assembly.GetManifestResourceStream("OMM.Update.apply_update.py"))
            {
                if (s == null) throw new InvalidOperationException("Missing embedded update applier resource");
                using (var ms = new MemoryStream())
                {
                    s.CopyTo(ms);
                    scriptBytes = ms.ToArray();
                }
            }

            string scriptPath = Path.Combine(
                tempDir,
                "omm-apply-update-" + Process.GetCurrentProcess().Id + "-" + Guid.NewGuid().ToString("N").Substring(0, 8) + ".py");

            using (var fs = new FileStream(scriptPath, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                fs.Write(scriptBytes, 0, scriptBytes.Length);
                fs.Flush(true);
            }
            holdStream = new FileStream(scriptPath, FileMode.Open, FileAccess.Read, FileShare.Read);
            return scriptPath;
        }

        internal Task<UpdateHandoff> StartApplyAsync(
            string transactionId,
            string targetVersion,
            string stageSha256,
            CancellationToken token)
        {
            return LaunchApplierAsync(new[]
            {
                "--root", appRoot,
                "--parent-pid", Process.GetCurrentProcess().Id.ToString(),
                "--parent-created", GetCurrentProcessCreationTicks().ToString(),
                "--transaction-id", transactionId,
                "--target-version", targetVersion,
                "--stage-sha256", stageSha256,
                "--handshake"
            }, token);
        }

        internal Task<UpdateHandoff> StartRecoveryAsync(CancellationToken token)
        {
            return LaunchApplierAsync(new[]
            {
                "--root", appRoot,
                "--parent-pid", Process.GetCurrentProcess().Id.ToString(),
                "--parent-created", GetCurrentProcessCreationTicks().ToString(),
                "--recover",
                "--handshake"
            }, token);
        }

        private async Task<UpdateHandoff> LaunchApplierAsync(string[] extraArgs, CancellationToken token)
        {
            FileStream hold = null;
            Process proc = null;
            try
            {
                string scriptPath = ExtractEmbeddedApplier(out hold);
                var argList = new List<string> { "-I", "-B", "-X", "utf8", scriptPath };
                argList.AddRange(extraArgs);
                var argSb = new StringBuilder();
                for (int i = 0; i < argList.Count; i++)
                {
                    if (i > 0) argSb.Append(' ');
                    argSb.Append(QuoteArg(argList[i]));
                }

                var psi = new ProcessStartInfo
                {
                    FileName = pythonExe,
                    Arguments = argSb.ToString(),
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

                proc = Process.Start(psi);
                if (proc == null)
                    throw new InvalidOperationException("Failed to start update applier process");

                Task<string> readyTask = proc.StandardOutput.ReadLineAsync();
                Task delayTask = Task.Delay(10000, token);
                Task completed = await Task.WhenAny(readyTask, delayTask).ConfigureAwait(false);
                if (completed != readyTask)
                {
                    throw new TimeoutException("Update applier handshake timed out");
                }
                string line = (await readyTask.ConfigureAwait(false) ?? "").Trim();
                if (!string.Equals(line, "READY", StringComparison.Ordinal))
                {
                    throw new InvalidOperationException("Update applier failed handshake: " + line);
                }
                var handoff = new UpdateHandoff(proc, hold);
                proc = null;
                hold = null;
                return handoff;
            }
            finally
            {
                if (hold != null) { try { hold.Dispose(); } catch (Exception) { } }
                if (proc != null)
                {
                    try { if (!proc.HasExited) proc.Kill(); } catch (Exception) { }
                    try { proc.Dispose(); } catch (Exception) { }
                }
            }
        }
    }
}
