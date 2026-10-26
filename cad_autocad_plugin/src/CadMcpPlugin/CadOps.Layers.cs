using System;
using System.Collections.Generic;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.Colors;
using Autodesk.AutoCAD.DatabaseServices;

namespace CadMcpPlugin
{
/// <summary>
/// CAD 相关类型封装。
/// </summary>
public static partial class CadOps
{
    /// <summary>
    /// 执行图层相关逻辑。
    /// </summary>
    public static Dictionary<string, object> ListLayers()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null)
        {
            throw new InvalidOperationException("No active document");
        }
        using (doc.LockDocument())
        {
            var db = doc.Database;
            using var tr = db.TransactionManager.StartTransaction();
            var lt = (LayerTable)tr.GetObject(db.LayerTableId, OpenMode.ForRead);
            var list = new List<Dictionary<string, object>>();
            foreach (ObjectId id in lt)
            {
                var ltr = tr.GetObject(id, OpenMode.ForRead) as LayerTableRecord;
                if (ltr == null)
                {
                    continue;
                }
                var linetypeName = "";
                if (ltr.LinetypeObjectId != ObjectId.Null)
                {
                    var ltRec = tr.GetObject(ltr.LinetypeObjectId, OpenMode.ForRead) as LinetypeTableRecord;
                    linetypeName = ltRec != null ? ltRec.Name : "";
                }
                list.Add(
                    JsonUtil.Obj(
                        "name",
                        ltr.Name,
                        "color_aci",
                        (int)ltr.Color.ColorIndex,
                        "linetype",
                        linetypeName,
                        "is_off",
                        ltr.IsOff,
                        "is_frozen",
                        ltr.IsFrozen
                    )
                );
            }
            return JsonUtil.Obj("ok", true, "layers", list);
        }
    }

    /// <summary>
    /// 执行图层相关逻辑。
    /// </summary>
    public static Dictionary<string, object> CreateLayer(string name, int? colorAci, string linetype)
    {
        return WithModel((tr, db, model) => CreateLayerCore(tr, db, name, colorAci, linetype));
    }

    internal static Dictionary<string, object> CreateLayerCore(Transaction tr, Database db, string name, int? colorAci, string linetype)
    {
        if (string.IsNullOrWhiteSpace(name))
        {
            return JsonUtil.Obj("ok", false, "error", "name required");
        }
        var lt = (LayerTable)tr.GetObject(db.LayerTableId, OpenMode.ForRead);
        if (lt.Has(name))
        {
            // create 不能顺手变成 update：否则用户给的颜色/线型会被静默盖到已有图层上，还报告"创建成功"
            return JsonUtil.Obj("ok", true, "created", false, "existed", true, "name", name, "message", "图层已存在，未做任何修改；要改颜色/线型请用 set_layer_props");
        }
        lt.UpgradeOpen();
        var ltr = new LayerTableRecord();
        ltr.Name = name;
        lt.Add(ltr);
        tr.AddNewlyCreatedDBObject(ltr, true);
        var colorApplied = "";
        if (colorAci.HasValue)
        {
            ltr.Color = AciToColor(colorAci.Value, out colorApplied);
        }
        string linetypeApplied;
        bool linetypeSubstituted;
        ApplyLinetypeToLayer(tr, db, ltr, linetype, out linetypeApplied, out linetypeSubstituted);
        return JsonUtil.Obj("ok", true, "layer", JsonUtil.Obj("name", name, "color_aci", colorAci, "color_aci_applied", colorApplied, "linetype", linetype, "linetype_applied", linetypeApplied, "linetype_substituted", linetypeSubstituted), "created", true);
    }

    /// <summary>
    /// 执行图层相关逻辑。
    /// </summary>
    public static Dictionary<string, object> SetCurrentLayer(string name)
    {
        return WithModel((tr, db, model) => SetCurrentLayerCore(tr, db, name));
    }

    internal static Dictionary<string, object> SetCurrentLayerCore(Transaction tr, Database db, string name)
    {
        if (string.IsNullOrWhiteSpace(name))
        {
            return JsonUtil.Obj("ok", false, "error", "name required");
        }
        var lt = (LayerTable)tr.GetObject(db.LayerTableId, OpenMode.ForRead);
        if (!lt.Has(name))
        {
            return JsonUtil.Obj("ok", false, "error", "layer not found");
        }
        db.Clayer = lt[name];
        return JsonUtil.Obj("ok", true, "current_layer", name);
    }

    /// <summary>
    /// 执行图层相关逻辑。
    /// </summary>
    public static Dictionary<string, object> SetLayerProps(string name, int? colorAci, string linetype)
    {
        return WithModel((tr, db, model) => SetLayerPropsCore(tr, db, name, colorAci, linetype));
    }

    internal static Dictionary<string, object> SetLayerPropsCore(Transaction tr, Database db, string name, int? colorAci, string linetype)
    {
        if (string.IsNullOrWhiteSpace(name))
        {
            return JsonUtil.Obj("ok", false, "error", "name required");
        }
        var lt = (LayerTable)tr.GetObject(db.LayerTableId, OpenMode.ForRead);
        if (!lt.Has(name))
        {
            return JsonUtil.Obj("ok", false, "error", "layer not found");
        }
        var ltr = tr.GetObject(lt[name], OpenMode.ForWrite) as LayerTableRecord;
        if (ltr == null)
        {
            return JsonUtil.Obj("ok", false, "error", "layer not found");
        }
        var colorApplied = "";
        if (colorAci.HasValue)
        {
            ltr.Color = AciToColor(colorAci.Value, out colorApplied);
        }
        string linetypeApplied;
        bool linetypeSubstituted;
        ApplyLinetypeToLayer(tr, db, ltr, linetype, out linetypeApplied, out linetypeSubstituted);
        return JsonUtil.Obj("ok", true, "layer", JsonUtil.Obj("name", name, "color_aci", colorAci, "color_aci_applied", colorApplied, "linetype", linetype, "linetype_applied", linetypeApplied, "linetype_substituted", linetypeSubstituted), "changed", true);
    }

    /// <summary>
    /// 执行实体、图层相关逻辑。
    /// </summary>
    public static Dictionary<string, object> SetEntityLayer(string entityId, string layer)
    {
        return WithModel((tr, db, model) => SetEntityLayerCore(tr, db, entityId, layer));
    }

    internal static Dictionary<string, object> SetEntityLayerCore(Transaction tr, Database db, string entityId, string layer)
    {
        if (string.IsNullOrWhiteSpace(layer))
        {
            return JsonUtil.Obj("ok", false, "error", "layer required");
        }
        if (!TryGetObjectIdFromHandle(db, entityId, out var id, out var err))
        {
            return JsonUtil.Obj("ok", false, "error", err, "entity_id", entityId);
        }
        var lt = (LayerTable)tr.GetObject(db.LayerTableId, OpenMode.ForRead);
        if (!lt.Has(layer))
        {
            return JsonUtil.Obj("ok", false, "error", "layer not found");
        }
        var ent = tr.GetObject(id, OpenMode.ForWrite) as Entity;
        if (ent == null)
        {
            return JsonUtil.Obj("ok", false, "error", "entity not found", "entity_id", entityId);
        }
        ent.Layer = layer;
        return JsonUtil.Obj("ok", true, "entity_id", entityId, "layer", layer, "changed", true);
    }
}
}
