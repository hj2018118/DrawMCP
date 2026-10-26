using System;
using System.Collections.Generic;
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
    /// 执行ListLinetypes相关逻辑。
    /// </summary>
    public static Dictionary<string, object> ListLinetypes()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null) return JsonUtil.Obj("ok", false, "error", "No active document");
        using (doc.LockDocument())
        {
            var db = doc.Database;
            using var tr = db.TransactionManager.StartTransaction();
            var tt = (LinetypeTable)tr.GetObject(db.LinetypeTableId, OpenMode.ForRead);
            var items = new List<string>();
            foreach (ObjectId id in tt)
            {
                var rec = tr.GetObject(id, OpenMode.ForRead) as LinetypeTableRecord;
                if (rec == null) continue;
                items.Add(rec.Name);
            }
            tr.Commit();
            return JsonUtil.Obj("ok", true, "data", JsonUtil.Obj("backend", "autocad", "supported", true, "items", items));
        }
    }

    /// <summary>
    /// 执行文字相关逻辑。
    /// </summary>
    public static Dictionary<string, object> ListTextStyles()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null) return JsonUtil.Obj("ok", false, "error", "No active document");
        using (doc.LockDocument())
        {
            var db = doc.Database;
            using var tr = db.TransactionManager.StartTransaction();
            var tt = (TextStyleTable)tr.GetObject(db.TextStyleTableId, OpenMode.ForRead);
            var items = new List<string>();
            foreach (ObjectId id in tt)
            {
                var rec = tr.GetObject(id, OpenMode.ForRead) as TextStyleTableRecord;
                if (rec == null) continue;
                items.Add(rec.Name);
            }
            tr.Commit();
            return JsonUtil.Obj("ok", true, "data", JsonUtil.Obj("backend", "autocad", "supported", true, "items", items));
        }
    }

    /// <summary>
    /// 执行ListDimStyles相关逻辑。
    /// </summary>
    public static Dictionary<string, object> ListDimStyles()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null) return JsonUtil.Obj("ok", false, "error", "No active document");
        using (doc.LockDocument())
        {
            var db = doc.Database;
            using var tr = db.TransactionManager.StartTransaction();
            var tt = (DimStyleTable)tr.GetObject(db.DimStyleTableId, OpenMode.ForRead);
            var items = new List<string>();
            foreach (ObjectId id in tt)
            {
                var rec = tr.GetObject(id, OpenMode.ForRead) as DimStyleTableRecord;
                if (rec == null) continue;
                items.Add(rec.Name);
            }
            tr.Commit();
            return JsonUtil.Obj("ok", true, "data", JsonUtil.Obj("backend", "autocad", "supported", true, "items", items));
        }
    }
}
}

