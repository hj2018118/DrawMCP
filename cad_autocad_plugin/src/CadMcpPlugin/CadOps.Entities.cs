using System;
using System.Collections.Generic;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.Geometry;

namespace CadMcpPlugin
{
/// <summary>
/// CAD 相关类型封装。
///
/// 实体操作只有一个实现（`*Core`：在调用方给的事务里干活，自己不提交）。
/// 单条调用走 `WithModel` 开事务，批量原子链把已经开着的事务递进来。
/// </summary>
public static partial class CadOps
{
    /// <summary>
    /// 执行实体相关逻辑。
    /// </summary>
    public static Dictionary<string, object> DeleteEntity(string entityId)
    {
        return WithModel((tr, db, model) => DeleteEntityCore(tr, db, entityId));
    }

    internal static Dictionary<string, object> DeleteEntityCore(Transaction tr, Database db, string entityId)
    {
        if (!TryGetObjectIdFromHandle(db, entityId, out var id, out var err))
        {
            return JsonUtil.Obj("ok", false, "error", err, "entity_id", entityId);
        }
        var ent = tr.GetObject(id, OpenMode.ForWrite) as Entity;
        if (ent == null)
        {
            return JsonUtil.Obj("ok", false, "error", "entity not found", "entity_id", entityId);
        }
        ent.Erase(true);
        return JsonUtil.Obj("ok", true, "entity_id", entityId, "deleted", true);
    }

    /// <summary>
    /// 执行实体相关逻辑。
    /// </summary>
    public static Dictionary<string, object> MoveEntity(string entityId, double dx, double dy)
    {
        return WithModel((tr, db, model) => MoveEntityCore(tr, db, entityId, dx, dy));
    }

    internal static Dictionary<string, object> MoveEntityCore(Transaction tr, Database db, string entityId, double dx, double dy)
    {
        if (!TryGetObjectIdFromHandle(db, entityId, out var id, out var err))
        {
            return JsonUtil.Obj("ok", false, "error", err, "entity_id", entityId);
        }
        var ent = tr.GetObject(id, OpenMode.ForWrite) as Entity;
        if (ent == null)
        {
            return JsonUtil.Obj("ok", false, "error", "entity not found", "entity_id", entityId);
        }
        ent.TransformBy(Matrix3d.Displacement(new Vector3d(dx, dy, 0.0)));
        return JsonUtil.Obj("ok", true, "entity_id", entityId, "dx", dx, "dy", dy, "changed", true);
    }

    /// <summary>
    /// 执行实体相关逻辑。
    /// </summary>
    public static Dictionary<string, object> RotateEntity(string entityId, double baseX, double baseY, double angleDeg)
    {
        return WithModel((tr, db, model) => RotateEntityCore(tr, db, entityId, baseX, baseY, angleDeg));
    }

    internal static Dictionary<string, object> RotateEntityCore(Transaction tr, Database db, string entityId, double baseX, double baseY, double angleDeg)
    {
        if (!TryGetObjectIdFromHandle(db, entityId, out var id, out var err))
        {
            return JsonUtil.Obj("ok", false, "error", err, "entity_id", entityId);
        }
        var ent = tr.GetObject(id, OpenMode.ForWrite) as Entity;
        if (ent == null)
        {
            return JsonUtil.Obj("ok", false, "error", "entity not found", "entity_id", entityId);
        }
        var rad = angleDeg * Math.PI / 180.0;
        ent.TransformBy(Matrix3d.Rotation(rad, Vector3d.ZAxis, new Point3d(baseX, baseY, 0.0)));
        return JsonUtil.Obj("ok", true, "entity_id", entityId, "base_x", baseX, "base_y", baseY, "angle_deg", angleDeg, "changed", true);
    }

    /// <summary>
    /// 执行实体相关逻辑。
    /// </summary>
    public static Dictionary<string, object> CopyEntity(string entityId, double dx, double dy)
    {
        return WithModel((tr, db, model) => CopyEntityCore(tr, db, model, entityId, dx, dy));
    }

    internal static Dictionary<string, object> CopyEntityCore(Transaction tr, Database db, BlockTableRecord model, string entityId, double dx, double dy)
    {
        if (!TryGetObjectIdFromHandle(db, entityId, out var id, out var err))
        {
            return JsonUtil.Obj("ok", false, "error", err, "entity_id", entityId);
        }
        var ent = tr.GetObject(id, OpenMode.ForRead) as Entity;
        if (ent == null)
        {
            return JsonUtil.Obj("ok", false, "error", "entity not found", "entity_id", entityId);
        }
        var clone = ent.Clone() as Entity;
        if (clone == null)
        {
            return JsonUtil.Obj("ok", false, "error", "clone failed", "entity_id", entityId);
        }
        clone.TransformBy(Matrix3d.Displacement(new Vector3d(dx, dy, 0.0)));
        model.AppendEntity(clone);
        tr.AddNewlyCreatedDBObject(clone, true);
        return JsonUtil.Obj("ok", true, "source_entity_id", entityId, "entity_id", EntityId(clone), "dx", dx, "dy", dy);
    }
}
}
