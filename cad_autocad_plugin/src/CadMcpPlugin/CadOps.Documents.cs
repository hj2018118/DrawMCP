using System;
using System.Collections.Generic;
using System.IO;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;

namespace CadMcpPlugin
{
/// <summary>
/// CAD 相关类型封装。
/// </summary>
public static partial class CadOps
{
    /// <summary>
    /// 执行文档相关逻辑。
    /// </summary>
    public static Dictionary<string, object> GetActiveDocument()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null)
        {
            return JsonUtil.Obj("ok", false, "error", "No active document");
        }
        var filename = doc.Database != null ? doc.Database.Filename : null;
        return JsonUtil.Obj(
            "ok",
            true,
            "document",
            JsonUtil.Obj("name", doc.Name, "path", filename, "has_path", !string.IsNullOrWhiteSpace(filename))
        );
    }

    /// <summary>
    /// 执行文档相关逻辑。
    /// </summary>
    public static Dictionary<string, object> ActivateDocument(string name, string path)
    {
        var docs = Application.DocumentManager;
        Document target = null;
        foreach (Document d in docs)
        {
            if (!string.IsNullOrWhiteSpace(path))
            {
                var dbPath = d.Database != null ? d.Database.Filename : null;
                if (!string.IsNullOrWhiteSpace(dbPath) && string.Equals(dbPath, path, StringComparison.OrdinalIgnoreCase))
                {
                    target = d;
                    break;
                }
            }
            if (!string.IsNullOrWhiteSpace(name))
            {
                var fileNameOnly = Path.GetFileName(d.Name);
                if (string.Equals(d.Name, name, StringComparison.OrdinalIgnoreCase) || string.Equals(fileNameOnly, name, StringComparison.OrdinalIgnoreCase))
                {
                    target = d;
                    break;
                }
            }
        }
        if (target == null)
        {
            return JsonUtil.Obj("ok", false, "error", "document not found", "name", name, "path", path);
        }
        docs.MdiActiveDocument = target;
        return JsonUtil.Obj("ok", true, "activated", true, "name", target.Name);
    }

    /// <summary>
    /// 执行文档相关逻辑。
    /// </summary>
    public static Dictionary<string, object> NewDocument(string template)
    {
        var docs = Application.DocumentManager;
        var doc = string.IsNullOrWhiteSpace(template) ? docs.Add("") : docs.Add(template);
        docs.MdiActiveDocument = doc;
        return JsonUtil.Obj("ok", true, "created", true, "name", doc != null ? doc.Name : null);
    }

    /// <summary>
    /// 执行文档相关逻辑。
    /// </summary>
    public static Dictionary<string, object> SaveDocument()
    {
        var doc = RequireActiveDocument();
        using (doc.LockDocument())
        {
            var db = doc.Database;
            var filename = db != null ? db.Filename : null;
            if (string.IsNullOrWhiteSpace(filename))
            {
                return JsonUtil.Obj("ok", false, "error", "document has no filename, use save_as");
            }
            db.SaveAs(filename, true, DwgVersion.Current, db.SecurityParameters);
            // 实测踩过：当前文档名是 %TEMP% 里的自动保存文件（xxx.sv$），这时 saved:true 只说明
            // 存进了临时文件——恢复会话一丢，改动就没了。必须把这层说破并给出出路。
            var tempDir = (Path.GetTempPath() ?? "").TrimEnd('\\', '/');
            var looksAutosave = filename.IndexOf(".sv$", StringComparison.OrdinalIgnoreCase) >= 0;
            var underTemp = tempDir.Length > 0
                && filename.StartsWith(tempDir, StringComparison.OrdinalIgnoreCase);
            var tempOnly = looksAutosave || underTemp;
            return JsonUtil.Obj("ok", true, "saved", true, "path", filename,
                "autosave_only", tempOnly,
                "warning", tempOnly
                    ? "这次存的是临时/自动保存文件（"+filename+"），不是你真正的图纸：恢复会话一关就会丢。"
                      + "要落到正式文件请用 cad.save_document_as 指定一个 .dwg 路径"
                    : null);
        }
    }

    /// <summary>
    /// 执行文档相关逻辑。
    /// </summary>
    public static Dictionary<string, object> SaveDocumentAs(string outputPath)
    {
        var doc = RequireActiveDocument();
        if (string.IsNullOrWhiteSpace(outputPath))
        {
            return JsonUtil.Obj("ok", false, "error", "output_path required");
        }
        var full = Path.GetFullPath(outputPath);
        var ext = Path.GetExtension(full);
        if (!string.Equals(ext, ".dwg", StringComparison.OrdinalIgnoreCase))
        {
            // 以前不校验扩展名：写 .txt 也会被 AutoCAD 强行存成 dwg，调用方以为存了别的格式
            return JsonUtil.Obj("ok", false, "error", "output_path 必须以 .dwg 结尾，收到 " + (string.IsNullOrEmpty(ext) ? "（无扩展名）" : ext));
        }
        // db.SaveAs 会静默覆盖已有文件，必须把"覆盖了"如实回传（实测第二次另存会留下 .bak 而无人知晓）
        var overwrote = File.Exists(full);
        using (doc.LockDocument())
        {
            var db = doc.Database;
            db.SaveAs(full, true, DwgVersion.Current, db.SecurityParameters);
            return JsonUtil.Obj("ok", true, "saved_as", true, "output_path", full, "overwrote", overwrote);
        }
    }

    /// <summary>
    /// 执行文档相关逻辑。
    /// </summary>
    public static Dictionary<string, object> CloseActiveDocument(bool? saveChanges)
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null)
        {
            return JsonUtil.Obj("ok", false, "error", "No active document");
        }

        if (saveChanges.HasValue && saveChanges.Value)
        {
            var filename = doc.Database != null ? doc.Database.Filename : null;
            if (string.IsNullOrWhiteSpace(filename))
            {
                return JsonUtil.Obj("ok", false, "error", "document has no filename, cannot close with save");
            }
            doc.CloseAndSave(filename);
            return JsonUtil.Obj("ok", true, "closed", true, "saved", true, "path", filename);
        }

        doc.CloseAndDiscard();
        return JsonUtil.Obj("ok", true, "closed", true, "saved", false);
    }

    /// <summary>
    /// 执行ListLayouts相关逻辑。
    /// </summary>
    public static Dictionary<string, object> ListLayouts()
    {
        var doc = RequireActiveDocument();
        using (doc.LockDocument())
        {
            var db = doc.Database;
            using var tr = db.TransactionManager.StartTransaction();
            var dict = (DBDictionary)tr.GetObject(db.LayoutDictionaryId, OpenMode.ForRead);
            var list = new List<string>();
            foreach (DBDictionaryEntry e in dict)
            {
                list.Add(e.Key);
            }
            tr.Commit();
            var current = LayoutManager.Current != null ? LayoutManager.Current.CurrentLayout : null;
            return JsonUtil.Obj("ok", true, "layouts", list, "current", current);
        }
    }

    /// <summary>
    /// 执行SetCurrentLayout相关逻辑。
    /// </summary>
    public static Dictionary<string, object> SetCurrentLayout(string name)
    {
        if (string.IsNullOrWhiteSpace(name))
        {
            return JsonUtil.Obj("ok", false, "error", "name required");
        }
        var doc = RequireActiveDocument();
        using (doc.LockDocument())
        {
            LayoutManager.Current.CurrentLayout = name;
            return JsonUtil.Obj("ok", true, "current", name);
        }
    }
}
}

