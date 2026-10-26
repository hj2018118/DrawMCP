using System;
using System.Collections.Generic;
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
    /// 执行块相关逻辑。
    /// </summary>
    public static Dictionary<string, object> ListBlocks()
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
            var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
            var names = new List<string>();
            foreach (ObjectId id in bt)
            {
                var btr = tr.GetObject(id, OpenMode.ForRead) as BlockTableRecord;
                if (btr == null)
                {
                    continue;
                }
                if (btr.IsAnonymous || btr.IsLayout)
                {
                    continue;
                }
                names.Add(btr.Name);
            }
            return JsonUtil.Obj("ok", true, "blocks", names);
        }
    }

    /// <summary>
    /// 执行块相关逻辑。
    /// </summary>
    public static Dictionary<string, object> InsertBlock(string blockName, double x, double y, double scale, double rotationDeg, string layer)
    {
        return WithModel((tr, db, model) => InsertBlockCore(tr, db, model, blockName, x, y, scale, rotationDeg, layer));
    }

    internal static Dictionary<string, object> InsertBlockCore(Transaction tr, Database db, BlockTableRecord model, string blockName, double x, double y, double scale, double rotationDeg, string layer)
    {
        if (string.IsNullOrWhiteSpace(blockName))
        {
            return JsonUtil.Obj("ok", false, "error", "block_name required");
        }
        var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
        if (!bt.Has(blockName))
        {
            return JsonUtil.Obj("ok", false, "error", "block not found");
        }
        var br = new BlockReference(new Point3d(x, y, 0.0), bt[blockName]);
        br.ScaleFactors = new Scale3d(scale);
        br.Rotation = rotationDeg * Math.PI / 180.0;
        if (!string.IsNullOrWhiteSpace(layer))
        {
            br.Layer = layer;
        }
        model.AppendEntity(br);
        tr.AddNewlyCreatedDBObject(br, true);
        return JsonUtil.Obj("ok", true, "entity_id", EntityId(br), "entity", JsonUtil.Obj("type", "INSERT", "block_name", blockName, "layer", br.Layer));
    }

    // 能安全搬进块定义的实体：Clone 一个 DIMENSION/HATCH 会与原实体共用匿名块，改一个坏两个（见 copy_entity 同一坑）
    private static readonly HashSet<string> BlockSafeEntityTypes = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
    {
        "Line", "Arc", "Circle", "Ellipse", "Spline", "Polyline", "Polyline2d", "Polyline3d",
        "DBText", "MText", "Point",
    };

    /// <summary>
    /// 把已有实体打包成块定义（对应 AutoCAD 的 BLOCK 命令）。
    /// </summary>
    public static Dictionary<string, object> CreateBlock(string blockName, double baseX, double baseY, List<string> entityIds, bool eraseSource)
    {
        var result = WithModel((tr, db, model) => CreateBlockCore(tr, db, blockName, baseX, baseY, entityIds, eraseSource));
        // 完成文案只在真正建出块定义时打：ok:false 的返回里没有 entity_count，硬取会抛
        if (result.TryGetValue("ok", out var okObj) && okObj is bool b && b)
        {
            StatusManager.Instance.SetStatus("创建块定义", 100, $"完成：块 {blockName}（{result["entity_count"]} 个实体）。");
        }
        return result;
    }

    internal static Dictionary<string, object> CreateBlockCore(Transaction tr, Database db, string blockName, double baseX, double baseY, List<string> entityIds, bool eraseSource)
    {
        if (string.IsNullOrWhiteSpace(blockName))
        {
            return JsonUtil.Obj("ok", false, "error", "block_name required");
        }
        if (entityIds == null || entityIds.Count == 0)
        {
            return JsonUtil.Obj("ok", false, "error", "entity_ids required");
        }
        if (double.IsNaN(baseX) || double.IsNaN(baseY) || double.IsInfinity(baseX) || double.IsInfinity(baseY))
        {
            return JsonUtil.Obj("ok", false, "error", "base_x/base_y must be finite numbers");
        }
        var readTable = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
        if (readTable.Has(blockName))
        {
            // 与 create_layer 同一条规矩：命中同名直接拒，绝不静默改写已有定义
            return JsonUtil.Obj("ok", false, "error", "block already exists: " + blockName);
        }
        var ids = new List<ObjectId>();
        foreach (var raw in entityIds)
        {
            ObjectId id;
            string err;
            if (!TryGetObjectIdFromHandle(db, raw, out id, out err))
            {
                // 错误返回都发生在任何写入之前：事务生命周期归外壳（WithModel），这里不再 Abort
                return JsonUtil.Obj("ok", false, "error", err ?? ("entity not found: " + raw));
            }
            var ent = tr.GetObject(id, OpenMode.ForRead) as Entity;
            if (ent == null)
            {
                return JsonUtil.Obj("ok", false, "error", "entity is not drawable: " + raw);
            }
            var typeName = ent.GetType().Name;
            if (!BlockSafeEntityTypes.Contains(typeName))
            {
                return JsonUtil.Obj("ok", false, "error", typeName + " cannot be moved into a block definition; select only line/arc/circle/polyline/text entities");
            }
            ids.Add(id);
        }
        var btr = new BlockTableRecord();
        btr.Name = blockName;
        btr.Origin = new Point3d(baseX, baseY, 0.0);
        var writeTable = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForWrite);
        writeTable.Add(btr);
        tr.AddNewlyCreatedDBObject(btr, true);
        // 块内几何按"相对基点"存，插回模型空间时才不跳到别处去
        var shift = Matrix3d.Displacement(new Vector3d(-baseX, -baseY, 0.0));
        foreach (var id in ids)
        {
            var src = (Entity)tr.GetObject(id, OpenMode.ForRead);
            var copy = (Entity)src.Clone();
            btr.AppendEntity(copy);
            tr.AddNewlyCreatedDBObject(copy, true);
            copy.TransformBy(shift);
        }
        if (eraseSource)
        {
            foreach (var id in ids)
            {
                var src = (Entity)tr.GetObject(id, OpenMode.ForWrite);
                src.Erase();
            }
        }
        return JsonUtil.Obj(
            "ok", true,
            "block_name", blockName,
            "entity_count", ids.Count,
            "erased_source", eraseSource,
            "base_point", new List<object> { baseX, baseY });
    }
}
}
