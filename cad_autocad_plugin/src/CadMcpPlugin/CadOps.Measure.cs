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
    /// 执行测量相关逻辑。
    /// </summary>
    public static Dictionary<string, object> MeasureDistance(double x1, double y1, double x2, double y2)
    {
        var dx = x2 - x1;
        var dy = y2 - y1;
        var dist = Math.Sqrt(dx * dx + dy * dy);
        return JsonUtil.Obj("ok", true, "data", JsonUtil.Obj("distance", dist));
    }

    /// <summary>
    /// 执行测量、实体相关逻辑。
    /// </summary>
    public static Dictionary<string, object> MeasureEntity(string entityId, string kind)
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null)
        {
            return JsonUtil.Obj("ok", false, "error", "No active document");
        }
        if (string.IsNullOrWhiteSpace(entityId))
        {
            return JsonUtil.Obj("ok", false, "error", "entity_id required");
        }
        var k = string.IsNullOrWhiteSpace(kind) ? "length" : kind.Trim().ToLowerInvariant();
        using (doc.LockDocument())
        {
            var db = doc.Database;
            if (!TryGetObjectIdFromHandle(db, entityId, out var oid, out var err))
            {
                return JsonUtil.Obj("ok", false, "error", err, "entity_id", entityId);
            }
            using var tr = db.TransactionManager.StartTransaction();
            var ent = tr.GetObject(oid, OpenMode.ForRead) as Entity;
            if (ent == null)
            {
                return JsonUtil.Obj("ok", false, "error", "entity not found", "entity_id", entityId);
            }
            double value;
            if (k == "area")
            {
                if (!TryGetArea(ent, out value, out err))
                {
                    return JsonUtil.Obj("ok", false, "error", err, "entity_id", entityId);
                }
            }
            else
            {
                if (!TryGetLength(ent, out value, out err))
                {
                    return JsonUtil.Obj("ok", false, "error", err, "entity_id", entityId);
                }
            }
            tr.Commit();
            return JsonUtil.Obj("ok", true, "data", JsonUtil.Obj("entity_id", entityId, "kind", k, "value", value));
        }
    }

    private static bool TryGetLength(Entity ent, out double value, out string error)
    {
        value = 0.0;
        error = null;
        var pl = ent as Polyline;
        if (pl != null)
        {
            value = pl.Length;
            return true;
        }
        var curve = ent as Curve;
        if (curve != null)
        {
            try
            {
                var start = curve.GetDistanceAtParameter(curve.StartParam);
                var end = curve.GetDistanceAtParameter(curve.EndParam);
                value = Math.Abs(end - start);
                return true;
            }
            catch (Exception ex)
            {
                error = ex.Message;
                return false;
            }
        }
        error = "entity has no length";
        return false;
    }

    private static bool TryGetArea(Entity ent, out double value, out string error)
    {
        value = 0.0;
        error = null;
        var pl = ent as Polyline;
        if (pl != null)
        {
            if (!pl.Closed)
            {
                error = "polyline must be closed";
                return false;
            }
            value = pl.Area;
            return true;
        }
        var h = ent as Hatch;
        if (h != null)
        {
            value = h.Area;
            return true;
        }
        error = "entity has no area";
        return false;
    }
}
}

