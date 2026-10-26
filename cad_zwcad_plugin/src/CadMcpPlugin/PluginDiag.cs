using System;
using System.IO;
using ZwSoft.ZwCAD.ApplicationServices;

namespace CadMcpPlugin
{
public static class PluginDiag
{
    private static readonly object Gate = new object();

    public static string LogFilePath
    {
        get { return Path.Combine(Path.GetTempPath(), "cad_mcp_plugin_zwcad.log"); }
    }

    public static void Log(string message)
    {
        try
        {
            lock (Gate)
            {
                File.AppendAllText(LogFilePath, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + " " + (message ?? "") + Environment.NewLine);
            }
        }
        catch
        {
        }
    }

    public static void TryWriteToCommandLine(string message)
    {
        try
        {
            var doc = Application.DocumentManager.MdiActiveDocument;
            if (doc == null) return;
            doc.Editor.WriteMessage("\n" + (message ?? ""));
        }
        catch
        {
        }
    }
}
}

