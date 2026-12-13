using System;
using System.Collections.Generic;
using System.IO;

namespace OfflineModManager
{
    internal static class HostSmokeTests
    {
        private static int Main(string[] args)
        {
            string appRoot = args.Length > 0 ? Path.GetFullPath(args[0]) : Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, ".."));
            var bridge = new PythonBridge(appRoot);
            var resp = bridge.CallSync("get-state", null);
            if (!Equals(resp["ok"], true))
                throw new InvalidOperationException("get-state failed: " + Convert.ToString(resp["error"]));
            var st = resp["state"] as Dictionary<string, object>;
            if (st == null || Convert.ToString(st["active_game_id"]) != "tfd-offline")
                throw new InvalidOperationException("Unexpected active_game_id");
            Console.WriteLine("HOST_SMOKE_OK active_game=" + st["active_game_id"]);
            return 0;
        }
    }
}
