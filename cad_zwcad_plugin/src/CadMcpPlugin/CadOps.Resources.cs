using System;
using System.Collections.Generic;
using ZwSoft.ZwCAD.ApplicationServices;
using ZwSoft.ZwCAD.DatabaseServices;

namespace CadMcpPlugin
{
public static partial class CadOps
{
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
            return JsonUtil.Obj("ok", true, "data", JsonUtil.Obj("backend", "zwcad", "supported", true, "items", items));
        }
    }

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
            return JsonUtil.Obj("ok", true, "data", JsonUtil.Obj("backend", "zwcad", "supported", true, "items", items));
        }
    }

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
            return JsonUtil.Obj("ok", true, "data", JsonUtil.Obj("backend", "zwcad", "supported", true, "items", items));
        }
    }
}
}
