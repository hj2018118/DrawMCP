using System;
using System.Collections.Generic;
using System.Collections.Specialized;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.Geometry;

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
    public static Dictionary<string, object> GetDocumentSummary()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null) return JsonUtil.Obj("ok", false, "error", "No active document");
        using (doc.LockDocument())
        {
            var db = doc.Database;
            using var tr = db.TransactionManager.StartTransaction();
            var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
            var msId = bt[BlockTableRecord.ModelSpace];
            var ms = (BlockTableRecord)tr.GetObject(msId, OpenMode.ForRead);
            var counts = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
            Extents3d? extAll = null;
            var total = 0;
            foreach (ObjectId id in ms)
            {
                var ent = tr.GetObject(id, OpenMode.ForRead) as Entity;
                if (ent == null) continue;
                var dxf = ent.GetRXClass().DxfName;
                counts[dxf] = counts.ContainsKey(dxf) ? counts[dxf] + 1 : 1;
                total++;
                try
                {
                    var e = ent.GeometricExtents;
                    extAll = extAll.HasValue ? Union(extAll.Value, e) : e;
                }
                catch
                {
                }
            }
            tr.Commit();
            Dictionary<string, object> bounds = null;
            if (extAll.HasValue)
            {
                bounds = JsonUtil.Obj("min", new[] { extAll.Value.MinPoint.X, extAll.Value.MinPoint.Y }, "max", new[] { extAll.Value.MaxPoint.X, extAll.Value.MaxPoint.Y });
            }
            return JsonUtil.Obj(
                "ok",
                true,
                "data",
                JsonUtil.Obj(
                    "backend",
                    "autocad",
                    "supported",
                    true,
                    "document",
                    JsonUtil.Obj("name", doc.Name),
                    "counts",
                    JsonUtil.Obj("entities", total, "by_type", counts),
                    "bounds",
                    bounds
                )
            );
        }
    }

    /// <summary>
    /// 执行文档相关逻辑。
    /// </summary>
    public static Dictionary<string, object> GetDocumentTree(NameValueCollection qs)
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null) return JsonUtil.Obj("ok", false, "error", "No active document");
            // 取数不设限制：不传 max_nodes 就是整棵树，传了按这个数剪，没有硬顶
            var maxNodes = int.MaxValue;
            if (qs != null && int.TryParse(qs["max_nodes"], out var t) && t > 0) maxNodes = t;

        using (doc.LockDocument())
        {
            var db = doc.Database;
            using var tr = db.TransactionManager.StartTransaction();
            var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
            var msId = bt[BlockTableRecord.ModelSpace];
            var ms = (BlockTableRecord)tr.GetObject(msId, OpenMode.ForRead);

            var layers = new Dictionary<string, List<Dictionary<string, object>>>(StringComparer.OrdinalIgnoreCase);
            var used = 0;
            // 到上限后不再打开实体，只把剩下的 id 数出来：这条以前是整条链上唯一
            // "剪了树却一个字不提"的接口——返回体里只有 tree，连 nodes 都没有
            var more = 0;
            foreach (ObjectId id in ms)
            {
                if (used >= maxNodes)
                {
                    more++;
                    continue;
                }
                var ent = tr.GetObject(id, OpenMode.ForRead) as Entity;
                if (ent == null) continue;
                var dxf = ent.GetRXClass().DxfName;
                var label = dxf;
                var br = ent as BlockReference;
                if (br != null)
                {
                    try
                    {
                        var btr2 = (BlockTableRecord)tr.GetObject(br.BlockTableRecord, OpenMode.ForRead);
                        if (btr2 != null && !string.IsNullOrWhiteSpace(btr2.Name)) label = btr2.Name;
                    }
                    catch
                    {
                    }
                }
                var dt = ent as DBText;
                if (dt != null && !string.IsNullOrWhiteSpace(dt.TextString)) label = dt.TextString;
                var mt = ent as MText;
                if (mt != null && !string.IsNullOrWhiteSpace(mt.Contents)) label = mt.Contents;
                var node = JsonUtil.Obj("entity_id", ent.Handle.ToString(), "label", label, "type", dxf);
                var key = ent.Layer ?? "0";
                if (!layers.ContainsKey(key)) layers[key] = new List<Dictionary<string, object>>();
                layers[key].Add(node);
                used++;
            }
            tr.Commit();

            var layerNodes = new List<Dictionary<string, object>>();
            foreach (var kv in layers)
            {
                layerNodes.Add(JsonUtil.Obj("label", kv.Key, "children", kv.Value));
            }
            layerNodes.Sort((a, b) => string.Compare(Convert.ToString(a["label"]), Convert.ToString(b["label"]), StringComparison.OrdinalIgnoreCase));

            var tree = JsonUtil.Obj("label", doc.Name, "children", new[] { JsonUtil.Obj("label", "Model", "children", layerNodes) });
            return JsonUtil.Obj(
                "ok", true,
                "data", JsonUtil.Obj(
                    "backend", "autocad",
                    "supported", true,
                    "tree", tree,
                    "nodes", used,
                    "max_nodes", (object)(maxNodes == int.MaxValue ? (int?)null : maxNodes),
                    "truncated", more > 0,
                    "has_more", more > 0));
        }
    }

    /// <summary>
    /// 执行GetLayoutInfo相关逻辑。
    /// </summary>
    public static Dictionary<string, object> GetLayoutInfo(string name)
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null) return JsonUtil.Obj("ok", false, "error", "No active document");
        using (doc.LockDocument())
        {
            var db = doc.Database;
            using var tr = db.TransactionManager.StartTransaction();
            var dict = (DBDictionary)tr.GetObject(db.LayoutDictionaryId, OpenMode.ForRead);
            string resolved = null;
            if (!string.IsNullOrWhiteSpace(name) && dict.Contains(name))
            {
                resolved = name;
            }
            else
            {
                resolved = LayoutManager.Current != null ? LayoutManager.Current.CurrentLayout : null;
            }
            Dictionary<string, object> info = null;
            if (!string.IsNullOrWhiteSpace(resolved) && dict.Contains(resolved))
            {
                var id = dict.GetAt(resolved);
                var lo = tr.GetObject(id, OpenMode.ForRead) as Layout;
                if (lo != null)
                {
                    info = JsonUtil.Obj("name", lo.LayoutName, "tab_order", lo.TabOrder, "model_type", lo.ModelType);
                }
            }
            tr.Commit();
            return JsonUtil.Obj("ok", true, "data", JsonUtil.Obj("backend", "autocad", "supported", true, "layout", info));
        }
    }

    private static Extents3d Union(Extents3d a, Extents3d b)
    {
        var min = new Point3d(Math.Min(a.MinPoint.X, b.MinPoint.X), Math.Min(a.MinPoint.Y, b.MinPoint.Y), Math.Min(a.MinPoint.Z, b.MinPoint.Z));
        var max = new Point3d(Math.Max(a.MaxPoint.X, b.MaxPoint.X), Math.Max(a.MaxPoint.Y, b.MaxPoint.Y), Math.Max(a.MaxPoint.Z, b.MaxPoint.Z));
        return new Extents3d(min, max);
    }
}
}

