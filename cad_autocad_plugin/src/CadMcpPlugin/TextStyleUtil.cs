using System;
using System.Collections.Generic;
using System.IO;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.GraphicsInterface;

namespace CadMcpPlugin
{
/// <summary>
/// 文字样式解析。
/// </summary>
public static class TextStyleUtil
{
    /// <summary>
    /// 兜底样式名：当前样式画不出中文时，文字改挂到这个样式上。
    /// </summary>
    public const string FallbackStyleName = "CAD_MCP_CN";

    private const string ShxFallbackFileName = "gbenor.shx";

    private const string ShxFallbackBigFont = "gbcbig.shx";

    // TrueType 候选：{英文族名, 中文族名, 字体文件名}。中文系统上 GDI+ 报的是中文名，两种都要试。
    private static readonly string[][] CjkTtfCandidates = new string[][]
    {
        new string[] { "SimSun", "宋体", "simsun.ttc" },
        new string[] { "Microsoft YaHei", "微软雅黑", "msyh.ttc" },
        new string[] { "SimHei", "黑体", "simhei.ttf" },
        new string[] { "KaiTi", "楷体", "simkai.ttf" },
        new string[] { "FangSong", "仿宋", "simfang.ttf" },
    };

    private const int CjkCharSet = 134;   // GB2312_CHARSET：不指定字符集时可能挑到无中文字形的子字体

    // 样式已经能出中文的迹象：字体文件名或字体族名里带这些字样
    private static readonly string[] CjkHints = new string[]
    {
        "simsun", "simhei", "simkai", "simfang", "msyh", "yahei", "kaiti", "fangzheng",
        "cjk", "han", "uming", "ukai", "songti", "heiti",
        "宋", "黑", "楷", "仿", "雅", "中", "文",
    };

    private static readonly string[] CjkBigFonts = new string[] { "gbcbig", "china", "bigfont", "gben" };

    /// <summary>
    /// 执行文字样式相关逻辑。
    /// </summary>
    public static ObjectId Resolve(Database db, Transaction tr, string requested, out bool substituted)
    {
        substituted = false;
        var tt = (TextStyleTable)tr.GetObject(db.TextStyleTableId, OpenMode.ForRead);
        var want = (requested ?? "").Trim();
        if (!string.IsNullOrEmpty(want))
        {
            // 兜底样式以前只在"不传 style"时才被建出来，显式点名它反而报"样式不存在" —— 就地补建
            if (string.Equals(want, FallbackStyleName, StringComparison.OrdinalIgnoreCase))
            {
                substituted = true;
                return EnsureFallback(db, tr, tt);
            }
            var hit = Find(tt, tr, want);
            if (hit == ObjectId.Null)
            {
                throw new InvalidOperationException(string.Format("文字样式不存在：{0}。这张图可用的样式：{1}", want, string.Join(", ", Names(tt, tr))));
            }
            return hit;
        }

        var currentId = db.Textstyle;
        if (currentId != ObjectId.Null && CanRenderCjk(tr.GetObject(currentId, OpenMode.ForRead) as TextStyleTableRecord))
        {
            return currentId;
        }

        substituted = true;
        return EnsureFallback(db, tr, tt);
    }

    /// <summary>
    /// 判断某个样式画不画得出中文。
    /// </summary>
    public static bool CanRenderCjk(TextStyleTableRecord rec)
    {
        if (rec == null)
        {
            return false;
        }
        if (Matches(rec.BigFontFileName, CjkBigFonts))
        {
            return true;
        }
        // TrueType 样式的族名在 Font 里，FileName 那个槽位是给 SHX 用的
        if (Matches(FontFaceName(rec), CjkHints))
        {
            return true;
        }
        if (IsTrueTypeFile(rec.FileName))
        {
            return false;
        }
        return Matches(rec.FileName, CjkHints);
    }

    /// <summary>
    /// 文本里是否含中日韩字符：只有这类字符才需要中文字形，拉丁字母不该触发样式警告。
    /// </summary>
    public static bool HasCjk(string text)
    {
        if (string.IsNullOrEmpty(text))
        {
            return false;
        }
        foreach (var ch in text)
        {
            if (ch >= 0x3000 && ch <= 0x9FFF)
            {
                return true;
            }
            if (ch >= 0xAC00 && ch <= 0xD7AF)
            {
                return true;
            }
        }
        return false;
    }

    private static string FontFaceName(TextStyleTableRecord rec)
    {
        try
        {
            var fd = rec.Font;
            return fd == null ? "" : fd.TypeFace;
        }
        catch (Exception)
        {
            return "";
        }
    }

    private static bool IsTrueTypeFile(string fileName)
    {
        if (string.IsNullOrWhiteSpace(fileName))
        {
            return false;
        }
        var lower = fileName.ToLowerInvariant();
        return lower.EndsWith(".ttc", StringComparison.Ordinal)
            || lower.EndsWith(".ttf", StringComparison.Ordinal)
            || lower.EndsWith(".otf", StringComparison.Ordinal);
    }

    /// <summary>
    /// 把一个样式的真实字体形状写成一行，供 add_text 回传。
    /// 中文画成 ? 时，不用重启 AutoCAD + 截图就能定位到底是 face、file 还是 big font 没生效。
    /// </summary>
    public static string DescribeFont(Transaction tr, ObjectId styleId)
    {
        if (styleId == ObjectId.Null)
        {
            return "none";
        }
        try
        {
            var rec = tr.GetObject(styleId, OpenMode.ForRead) as TextStyleTableRecord;
            if (rec == null)
            {
                return "unknown";
            }
            var fd = rec.Font;
            return string.Format("name={0}|face={1}|file={2}|big={3}|shape={4}|resolved={5}|cjk={6}",
                rec.Name,
                fd == null ? "" : fd.TypeFace,
                rec.FileName ?? "",
                rec.BigFontFileName ?? "",
                rec.IsShapeFile,
                rec.IsResolved,
                CanRenderCjk(rec));
        }
        catch (Exception ex)
        {
            return "error:" + ex.Message;
        }
    }

    private static ObjectId EnsureFallback(Database db, Transaction tr, TextStyleTable ttForRead)
    {
        var existing = Find(ttForRead, tr, FallbackStyleName);
        if (existing != ObjectId.Null)
        {
            // 每次都用当前配置重贴一遍：改了 cjk_font_mode 要在同一张图里立刻见效，不用重开 CAD
            ApplyCjkFont(tr.GetObject(existing, OpenMode.ForWrite) as TextStyleTableRecord);
            return existing;
        }

        var writeTable = (TextStyleTable)tr.GetObject(db.TextStyleTableId, OpenMode.ForWrite);
        var fresh = new TextStyleTableRecord();
        fresh.Name = FallbackStyleName;
        ApplyCjkFont(fresh);
        var newId = writeTable.Add(fresh);
        tr.AddNewlyCreatedDBObject(fresh, true);
        return newId;
    }

    /// <summary>
    /// 给样式挂上能出中文的字体。走 ttf 还是 shx 由 config.json 的 cjk_font_mode 决定，
    /// 每次调用都重读：改配置不用重开 CAD。
    /// </summary>
    private static bool ApplyCjkFont(TextStyleTableRecord rec)
    {
        if (rec == null)
        {
            return false;
        }
        var mode = (PluginConfig.Load().CjkFontMode ?? "auto").Trim().ToLowerInvariant();
        if (mode != "shx")
        {
            var picked = PickTtf();
            if (picked != null)
            {
                // 顺序不能反：FileName/BigFontFileName 与 Font 是同一份状态的两个视图，
                // 先清槽位、最后只挂 Font。反过来（挂完 Font 再写 FileName）会把族名清空，
                // 实测回读变成 face=|file=simsun.ttc，中文全画成 ?。
                rec.FileName = "";
                rec.BigFontFileName = "";
                rec.Font = new FontDescriptor(picked[3], false, false, CjkCharSet, 0);
                return true;
            }
        }
        if (mode != "ttf")
        {
            rec.FileName = ShxFallbackFileName;
            rec.BigFontFileName = ShxFallbackBigFont;
            return true;
        }
        return false;
    }

    private static string[] PickTtf()
    {
        var fontsDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows), "Fonts");
        System.Drawing.FontFamily[] families;
        try
        {
            families = System.Drawing.FontFamily.Families;
        }
        catch (Exception)
        {
            // 枚举不出字体族（无图形子系统/受限会话）就让上层退到 SHX+大字体
            return null;
        }
        foreach (var cand in CjkTtfCandidates)
        {
            var face = "";
            foreach (var fam in families)
            {
                if (string.Equals(fam.Name, cand[0], StringComparison.OrdinalIgnoreCase)
                    || string.Equals(fam.Name, cand[1], StringComparison.OrdinalIgnoreCase))
                {
                    face = fam.Name;
                    break;
                }
            }
            if (string.IsNullOrEmpty(face))
            {
                continue;
            }
            try
            {
                if (!File.Exists(Path.Combine(fontsDir, cand[2])))
                {
                    continue;
                }
            }
            catch (Exception)
            {
                continue;
            }
            return new[] { cand[0], cand[1], cand[2], face };
        }
        return null;
    }

    private static ObjectId Find(TextStyleTable tt, Transaction tr, string name)
    {
        foreach (ObjectId id in tt)
        {
            var rec = tr.GetObject(id, OpenMode.ForRead) as TextStyleTableRecord;
            if (rec != null && string.Equals(rec.Name, name, StringComparison.OrdinalIgnoreCase))
            {
                return id;
            }
        }
        return ObjectId.Null;
    }

    private static List<string> Names(TextStyleTable tt, Transaction tr)
    {
        var names = new List<string>();
        foreach (ObjectId id in tt)
        {
            var rec = tr.GetObject(id, OpenMode.ForRead) as TextStyleTableRecord;
            if (rec != null)
            {
                names.Add(rec.Name);
            }
        }
        return names;
    }

    private static bool Matches(string value, string[] hints)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            return false;
        }
        var lower = value.ToLowerInvariant();
        foreach (var hint in hints)
        {
            if (lower.IndexOf(hint, StringComparison.Ordinal) >= 0)
            {
                return true;
            }
        }
        return false;
    }
}
}
