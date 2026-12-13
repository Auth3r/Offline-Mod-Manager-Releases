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

            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
            Application.ThreadException += delegate(object sender, ThreadExceptionEventArgs e)
            {
                WriteStartupError(dataDir, e.Exception);
                if (!selfTest)
                    MessageBox.Show("操作未完成：\n" + e.Exception.Message, "Offline MOD Manager", MessageBoxButtons.OK, MessageBoxIcon.Error);
            };

            try
            {
                using (var win = new MainWindow(appRoot, selfTest))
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
