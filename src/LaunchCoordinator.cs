using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace OfflineModManager
{
    internal sealed class LaunchStatusEventArgs : EventArgs
    {
        internal readonly Dictionary<string, object> Data;

        internal LaunchStatusEventArgs(Dictionary<string, object> data)
        {
            this.Data = data;
        }
    }

    internal sealed class LaunchCoordinator : IDisposable
    {
        private const int JobObjectExtendedLimitInformation = 9;
        private const uint JobObjectLimitKillOnJobClose = 0x00002000;

        [StructLayout(LayoutKind.Sequential)]
        private struct JOBOBJECT_BASIC_LIMIT_INFORMATION
        {
            public long PerProcessUserTimeLimit;
            public long PerJobUserTimeLimit;
            public uint LimitFlags;
            public UIntPtr MinimumWorkingSetSize;
            public UIntPtr MaximumWorkingSetSize;
            public uint ActiveProcessLimit;
            public UIntPtr Affinity;
            public uint PriorityClass;
            public uint SchedulingClass;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct IO_COUNTERS
        {
            public ulong ReadOperationCount;
            public ulong WriteOperationCount;
            public ulong OtherOperationCount;
            public ulong ReadTransferCount;
            public ulong WriteTransferCount;
            public ulong OtherTransferCount;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        {
            public JOBOBJECT_BASIC_LIMIT_INFORMATION BasicLimitInformation;
            public IO_COUNTERS IoInfo;
            public UIntPtr ProcessMemoryLimit;
            public UIntPtr JobMemoryLimit;
            public UIntPtr PeakProcessMemoryUsed;
            public UIntPtr PeakJobMemoryUsed;
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr CreateJobObjectW(IntPtr lpJobAttributes, string lpName);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool SetInformationJobObject(IntPtr hJob, int infoClass, ref JOBOBJECT_EXTENDED_LIMIT_INFORMATION lpInfo, uint cbInfoLength);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool AssignProcessToJobObject(IntPtr hJob, IntPtr hProcess);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool TerminateJobObject(IntPtr hJob, uint uExitCode);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool CloseHandle(IntPtr hObject);

        private readonly object syncRoot = new object();
        private readonly JavaScriptSerializer json = new JavaScriptSerializer();
        private Process runner;
        private StreamWriter runnerInput;
        private IntPtr jobHandle = IntPtr.Zero;
        private bool running;
        private bool disposed;

        internal event EventHandler<LaunchStatusEventArgs> StatusChanged;

        internal bool IsRunning
        {
            get
            {
                lock (syncRoot)
                {
                    return running;
                }
            }
        }

        internal void Start(
            string hostPythonExe,
            string runnerScriptPath,
            string entryDir,
            string hookMode,
            string mountSessionJson,
            string observerJs,
            string runId,
            int deadlineSeconds)
        {
            IntPtr createdJob = IntPtr.Zero;
            Process proc = null;

            lock (syncRoot)
            {
                if (disposed) throw new ObjectDisposedException("LaunchCoordinator");
                if (running) throw new InvalidOperationException("当前已有游戏会话正在运行");
            }

            try
            {
                createdJob = CreateKillOnCloseJob();
                var psi = new ProcessStartInfo
                {
                    FileName = hostPythonExe,
                    Arguments =
                        "-B -X utf8 " + QuoteArg(runnerScriptPath) +
                        " --entry-dir " + QuoteArg(entryDir) +
                        " --hook-mode " + QuoteArg(hookMode) +
                        " --mount-session " + QuoteArg(mountSessionJson) +
                        " --observer-js " + QuoteArg(observerJs) +
                        " --run-id " + QuoteArg(runId) +
                        " --deadline " + deadlineSeconds.ToString(),
                    WorkingDirectory = entryDir,
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    RedirectStandardInput = true,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    StandardOutputEncoding = Encoding.UTF8,
                    StandardErrorEncoding = Encoding.UTF8
                };

                proc = new Process();
                proc.StartInfo = psi;
                proc.EnableRaisingEvents = true;
                proc.OutputDataReceived += OnRunnerStdout;
                proc.ErrorDataReceived += OnRunnerStderr;
                proc.Exited += OnRunnerExited;

                if (!proc.Start())
                    throw new InvalidOperationException("无法启动独立挂载运行器");

                if (!AssignProcessToJobObject(createdJob, proc.Handle))
                    throw new InvalidOperationException("无法将游戏进程树纳入托管 Job");

                lock (syncRoot)
                {
                    if (disposed || running)
                        throw new InvalidOperationException("启动状态冲突");
                    jobHandle = createdJob;
                    createdJob = IntPtr.Zero;
                    runner = proc;
                    runnerInput = proc.StandardInput;
                    running = true;
                }

                proc.BeginOutputReadLine();
                proc.BeginErrorReadLine();
                PublishSimple("running", true);
            }
            catch (Exception)
            {
                if (proc != null)
                {
                    try { proc.Kill(); } catch { }
                    try { proc.Dispose(); } catch { }
                }
                if (createdJob != IntPtr.Zero) CloseJobHandle(createdJob);
                throw;
            }
        }

        internal Task StopAsync()
        {
            return Task.Factory.StartNew(delegate
            {
                Process proc;
                StreamWriter input;
                IntPtr job;

                lock (syncRoot)
                {
                    if (!running) return;
                    proc = runner;
                    input = runnerInput;
                    job = jobHandle;
                }

                PublishSimple("stop-requested", true);

                try
                {
                    if (input != null)
                    {
                        input.WriteLine("stop");
                        input.Flush();
                    }
                }
                catch (Exception) { }

                bool exited = false;
                if (proc != null)
                {
                    try { exited = proc.WaitForExit(10000); }
                    catch (Exception) { exited = true; }
                }

                if (!exited && job != IntPtr.Zero)
                {
                    try { TerminateJobObject(job, 0); } catch { }
                    if (proc != null)
                    {
                        try { proc.WaitForExit(3000); } catch { }
                    }
                }

                CleanupRunnerHandles();
                PublishSimple("running", false);
            });
        }

        private void OnRunnerStdout(object sender, DataReceivedEventArgs e)
        {
            if (string.IsNullOrEmpty(e.Data)) return;
            try
            {
                Dictionary<string, object> data = json.Deserialize<Dictionary<string, object>>(e.Data);
                if (data != null) RaiseStatus(data);
            }
            catch (Exception) { }
        }

        private void OnRunnerStderr(object sender, DataReceivedEventArgs e)
        {
            if (string.IsNullOrWhiteSpace(e.Data)) return;
            var dict = new Dictionary<string, object>();
            dict["type"] = "runner-stderr";
            dict["message"] = e.Data;
            RaiseStatus(dict);
        }

        private void OnRunnerExited(object sender, EventArgs e)
        {
            CleanupRunnerHandles();
            PublishSimple("running", false);
        }

        private void CleanupRunnerHandles()
        {
            IntPtr jobToClose = IntPtr.Zero;
            Process procToDispose = null;
            lock (syncRoot)
            {
                running = false;
                procToDispose = runner;
                runner = null;
                runnerInput = null;
                jobToClose = jobHandle;
                jobHandle = IntPtr.Zero;
            }
            if (procToDispose != null)
            {
                try { procToDispose.Dispose(); } catch { }
            }
            if (jobToClose != IntPtr.Zero) CloseJobHandle(jobToClose);
        }

        private void PublishSimple(string type, object value)
        {
            var dict = new Dictionary<string, object>();
            dict["type"] = type;
            dict["value"] = value;
            RaiseStatus(dict);
        }

        private void RaiseStatus(Dictionary<string, object> data)
        {
            EventHandler<LaunchStatusEventArgs> handler = StatusChanged;
            if (handler != null) handler(this, new LaunchStatusEventArgs(data));
        }

        private static IntPtr CreateKillOnCloseJob()
        {
            IntPtr h = CreateJobObjectW(IntPtr.Zero, null);
            if (h == IntPtr.Zero)
                throw new InvalidOperationException("CreateJobObjectW 失败: " + Marshal.GetLastWin32Error());
            var info = new JOBOBJECT_EXTENDED_LIMIT_INFORMATION();
            info.BasicLimitInformation.LimitFlags = JobObjectLimitKillOnJobClose;
            if (!SetInformationJobObject(h, JobObjectExtendedLimitInformation, ref info, (uint)Marshal.SizeOf(typeof(JOBOBJECT_EXTENDED_LIMIT_INFORMATION))))
            {
                int err = Marshal.GetLastWin32Error();
                CloseHandle(h);
                throw new InvalidOperationException("SetInformationJobObject 失败: " + err);
            }
            return h;
        }

        private static void CloseJobHandle(IntPtr h)
        {
            try { TerminateJobObject(h, 0); } catch { }
            try { CloseHandle(h); } catch { }
        }

        private static string QuoteArg(string value)
        {
            if (string.IsNullOrEmpty(value)) return "\"\"";
            if (value.IndexOfAny(new[] { ' ', '\t', '\n', '\v', '"' }) < 0) return value;
            var sb = new StringBuilder();
            sb.Append('"');
            int i = 0;
            while (i < value.Length)
            {
                int backslashes = 0;
                while (i < value.Length && value[i] == '\\')
                {
                    backslashes++;
                    i++;
                }
                if (i == value.Length)
                {
                    sb.Append('\\', backslashes * 2);
                    break;
                }
                if (value[i] == '"')
                {
                    sb.Append('\\', backslashes * 2 + 1);
                    sb.Append('"');
                }
                else
                {
                    sb.Append('\\', backslashes);
                    sb.Append(value[i]);
                }
                i++;
            }
            sb.Append('"');
            return sb.ToString();
        }

        public void Dispose()
        {
            lock (syncRoot)
            {
                if (disposed) return;
                disposed = true;
            }
            if (IsRunning)
            {
                try { StopAsync().Wait(12000); } catch { }
            }
            CleanupRunnerHandles();
        }
    }
}
