using System;
using System.IO;
using System.Threading;
using System.Windows.Forms;

namespace OfflineModManager
{
    internal static class Program
    {
        [STAThread]
        private static int Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            WebViewHost.RegisterAssemblyResolver();

            string appRoot = ResolveAppRoot(AppDomain.CurrentDomain.BaseDirectory);
            string dataDir = Path.Combine(appRoot, "data");
            bool selfTest = args != null && args.Length == 1 && args[0] == "--self-test";
            bool postUpdate = args != null && Array.IndexOf(args, "--post-update") >= 0;

            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
            Application.ThreadException += delegate(object sender, ThreadExceptionEventArgs e)
            {
                WriteStartupError(dataDir, e.Exception);
                if (!selfTest)
                    MessageBox.Show("操作未完成：\n" + e.Exception.Message, "Offline MOD Manager", MessageBoxButtons.OK, MessageBoxIcon.Error);
            };

            Mutex instanceMutex = null;
            try
            {
                if (!selfTest)
                {
                    if (UpdateHost.IsWriterActive(appRoot))
                    {
                        MessageBox.Show("Offline MOD Manager 正在应用更新，请稍候片刻再打开。", "Offline MOD Manager", MessageBoxButtons.OK, MessageBoxIcon.Information);
                        return 0;
                    }

                    bool createdNew;
                    instanceMutex = new Mutex(true, UpdateHost.GetInstallationMutexName(appRoot), out createdNew);

                    if (UpdateHost.HasPendingRecovery(appRoot) && UpdateHost.IsPortableInstall(appRoot))
                    {
                        try
                        {
                            string pyExe = PythonBridge.ResolvePython(appRoot);
                            var host = new UpdateHost(appRoot, pyExe);
                            using (var handoff = host.StartRecoveryAsync(CancellationToken.None).GetAwaiter().GetResult())
                            {
                                handoff.SendGo();
                            }
                            return 0;
                        }
                        catch (Exception recEx)
                        {
                            WriteStartupError(dataDir, recEx);
                            MessageBox.Show("检测到上次更新未完成，自动恢复失败：\n" + recEx.Message, "Offline MOD Manager", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                            return 1;
                        }
                    }
                }

                using (var win = new MainWindow(appRoot, selfTest, postUpdate))
                {
                    Application.Run(win);
                    return selfTest ? win.SelfTestExitCode : 0;
                }
            }
            catch (Exception ex)
            {
                WriteStartupError(dataDir, ex);
                if (!selfTest)
                    MessageBox.Show("Offline MOD Manager 无法启动：\n" + ex.Message, "Offline MOD Manager", MessageBoxButtons.OK, MessageBoxIcon.Error);
                else
                    Console.Error.WriteLine(ex.ToString());
                return 1;
            }
            finally
            {
                if (instanceMutex != null)
                {
                    try { instanceMutex.ReleaseMutex(); } catch (Exception) { }
                    try { instanceMutex.Dispose(); } catch (Exception) { }
                }
            }
        }

        private static void WriteStartupError(string dataDir, Exception ex)
        {
            try
            {
                Directory.CreateDirectory(dataDir);
                File.WriteAllText(Path.Combine(dataDir, "startup-error.log"), DateTime.UtcNow.ToString("o") + "\r\n" + ex + "\r\n");
            }
            catch (Exception) { }
        }

        private static string ResolveAppRoot(string startDir)
        {
            DirectoryInfo cur = new DirectoryInfo(startDir);
            for (int i = 0; i < 4 && cur != null; i++, cur = cur.Parent)
            {
                if (File.Exists(Path.Combine(cur.FullName, "backend", "manager_service.py")) &&
                    Directory.Exists(Path.Combine(cur.FullName, "games")))
                    return cur.FullName;
            }
            return Path.GetFullPath(startDir);
        }
    }
}
