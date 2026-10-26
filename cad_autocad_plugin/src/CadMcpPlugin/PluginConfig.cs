using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed class PluginConfig
{
    public string Token { get; set; } = "";
    // 三平台同机并存：AutoCAD 56100 / 中望 56101 / FreeCAD 56200
    public int Port { get; set; } = 56100;
    public string ExportWhitelistDir { get; set; } = "";
    // auto=先试 TrueType 再退 SHX；ttf=只试 TrueType；shx=只用 gbenor+gbcbig。
    // 中文渲染在 2014 上到底认哪种配置还没定案，做成可切换是为了一次重启连试三种，不用反复重开 CAD。
    public string CjkFontMode { get; set; } = "auto";
    // 写完东西怎么刷新画面：regen=重建显示列表+立即更新（默认，失焦时也能看见）；
    // screen=只 UpdateScreen（大图快，但命令之外加的实体要等窗口重新激活才显示）；none=不刷。
    public string ViewRefresh { get; set; } = "regen";
    // 真机验证过的工具名；空表表示「还没验过」，Health() 就不带 capabilities 字段
    public List<string> Capabilities { get; set; } = new List<string>();

    /// <summary>
    /// 执行Load相关逻辑。
    /// </summary>
    public static PluginConfig Load()
    {
        var cfg = new PluginConfig();
        var dir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location) ?? "";
        var path = Path.Combine(dir, "config.json");
        // capabilities.json 与 config.json 各自独立：只缺一个不该把另一个也读不到
        var capPath = Path.Combine(dir, "capabilities.json");
        if (File.Exists(capPath))
        {
            var capsObj = new System.Web.Script.Serialization.JavaScriptSerializer()
                .DeserializeObject(File.ReadAllText(capPath)) as object[];
            if (capsObj != null)
            {
                foreach (var item in capsObj)
                {
                    var name = item as string;
                    if (!string.IsNullOrWhiteSpace(name))
                    {
                        cfg.Capabilities.Add(name.Trim());
                    }
                }
            }
        }
        if (!File.Exists(path))
        {
            return cfg;
        }
        var s = File.ReadAllText(path);
        var obj = new System.Web.Script.Serialization.JavaScriptSerializer().DeserializeObject(s) as Dictionary<string, object>;
        if (obj == null)
        {
            return cfg;
        }
        object token;
        if (obj.TryGetValue("token", out token) && token is string)
        {
            cfg.Token = (string)token;
        }
        object port;
        if (obj.TryGetValue("port", out port) && port is int)
        {
            cfg.Port = (int)port;
        }
        else if (obj.TryGetValue("port", out port) && port is double)
        {
            cfg.Port = (int)(double)port;
        }
        object wd;
        if (obj.TryGetValue("export_whitelist_dir", out wd) && wd is string)
        {
            var raw = ((string)wd).Trim();
            if (!string.IsNullOrWhiteSpace(raw) && !Path.IsPathRooted(raw))
            {
                cfg.ExportWhitelistDir = Path.Combine(dir, raw);
            }
            else
            {
                cfg.ExportWhitelistDir = raw;
            }
        }
        object mode;
        if (obj.TryGetValue("cjk_font_mode", out mode) && mode is string)
        {
            var m = ((string)mode).Trim().ToLowerInvariant();
            if (m == "ttf" || m == "shx" || m == "auto")
            {
                cfg.CjkFontMode = m;
            }
        }
        object vr;
        if (obj.TryGetValue("view_refresh", out vr) && vr is string)
        {
            var v = ((string)vr).Trim().ToLowerInvariant();
            if (v == "regen" || v == "screen" || v == "none")
            {
                cfg.ViewRefresh = v;
            }
        }
        return cfg;
    }

    /// <summary>
    /// 执行IsPathAllowed相关逻辑。
    /// </summary>
    public bool IsPathAllowed(string path)
    {
        if (string.IsNullOrWhiteSpace(ExportWhitelistDir))
        {
            return true;
        }
        var full = Path.GetFullPath(path);
        var baseDir = Path.GetFullPath(ExportWhitelistDir.Trim());
        if (!baseDir.EndsWith(Path.DirectorySeparatorChar.ToString(), StringComparison.Ordinal))
        {
            baseDir += Path.DirectorySeparatorChar;
        }
        return full.StartsWith(baseDir, StringComparison.OrdinalIgnoreCase);
    }
}
}
