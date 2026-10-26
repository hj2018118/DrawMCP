using System;
using System.IO;
using Autodesk.AutoCAD.ApplicationServices;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public static class PluginDiag
{
    private static readonly object Gate = new object();

    public static string LogFilePath
    {
        get { return Path.Combine(Path.GetTempPath(), "cad_mcp_plugin_autocad.log"); }
    }

    /// <summary>
    /// 执行Log相关逻辑。
    /// </summary>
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

    /// <summary>
    /// 执行TryWriteToCommandLine相关逻辑。
    /// </summary>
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

