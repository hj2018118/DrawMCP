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
    /// 执行块相关逻辑。
    /// </summary>
    public static Dictionary<string, object> GetBlockDefinition(NameValueCollection qs)
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null) return JsonUtil.Obj("ok", false, "error", "No active document");
        var blockName = qs != null ? qs["block_name"] : null;
        if (string.IsNullOrWhiteSpace(blockName)) return JsonUtil.Obj("ok", false, "error", "block_name required");

        var depth = 1;
        if (qs != null && int.TryParse(qs["depth"], out var tDepth) && tDepth > 0) depth = tDepth > 5 ? 5 : tDepth;

        var includeGeometry = true;
        if (qs != null && !string.IsNullOrWhiteSpace(qs["include_geometry"]))
        {
            bool.TryParse(qs["include_geometry"], out includeGeometry);
        }

        // 取数不设限制：不传就是块内全部成员，传了按这个数分页，没有硬顶。
        // depth 的 5 层上限保留：那是递归结构与循环引用的护栏，不是条数上限（超层会置 depth_capped）。
        var maxEntities = int.MaxValue;
        if (qs != null && int.TryParse(qs["max_entities"], out var tMax) && tMax > 0) maxEntities = tMax;

        using (doc.LockDocument())
        {
            var db = doc.Database;
            using var tr = db.TransactionManager.StartTransaction();
            var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
            if (!bt.Has(blockName))
            {
                return JsonUtil.Obj("ok", false, "error", "block not found");
            }
            var btr = (BlockTableRecord)tr.GetObject(bt[blockName], OpenMode.ForRead);
            var blockInfo = JsonUtil.Obj("name", btr.Name, "is_xref", btr.IsFromExternalReference, "xref_path", btr.PathName);

            var outList = new List<Dictionary<string, object>>();
            var truncated = false;
            string truncatedReason = null;
            var depthCapped = false;
            var stack = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            stack.Add(btr.Name);
            var path = new List<string> { btr.Name };
            CollectBlockEntities(db, tr, depth, includeGeometry, maxEntities, true, false, Matrix3d.Identity, path, stack, outList, ref truncated, ref truncatedReason, ref depthCapped);

            tr.Commit();
            return JsonUtil.Obj(
                "ok",
                true,
                "data",
                JsonUtil.Obj("block", blockInfo, "entities", outList, "returned", outList.Count, "max_entities", (object)(maxEntities == int.MaxValue ? (int?)null : maxEntities), "truncated", truncated, "truncated_reason", truncatedReason, "has_more", truncated, "depth_capped", depthCapped)
            );
        }
    }

    /// <summary>
    /// 执行块相关逻辑。
    /// </summary>
    public static Dictionary<string, object> ExpandBlockReference(string entityId, int depth, bool includeGeometry, int maxEntities, bool includeLocal, bool includeWcs)
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null) return JsonUtil.Obj("ok", false, "error", "No active document");
        if (string.IsNullOrWhiteSpace(entityId)) return JsonUtil.Obj("ok", false, "error", "entity_id required");
        if (depth <= 0) depth = 1;
        if (depth > 5) depth = 5;
        if (maxEntities <= 0) maxEntities = int.MaxValue;

        using (doc.LockDocument())
        {
            var db = doc.Database;
            if (!TryGetObjectIdFromHandle(db, entityId, out var oid, out var err))
            {
                return JsonUtil.Obj("ok", false, "error", err, "entity_id", entityId);
            }
            using var tr = db.TransactionManager.StartTransaction();
            var ent = tr.GetObject(oid, OpenMode.ForRead) as Entity;
            var br = ent as BlockReference;
            if (br == null)
            {
                return JsonUtil.Obj("ok", false, "error", "entity is not a block reference", "entity_id", entityId);
            }

            var blockName = "Block";
            try
            {
                var btr2 = (BlockTableRecord)tr.GetObject(br.BlockTableRecord, OpenMode.ForRead);
                if (btr2 != null && !string.IsNullOrWhiteSpace(btr2.Name)) blockName = btr2.Name;
            }
            catch
            {
            }

            var m = br.BlockTransform;
            var instanceTransform = JsonUtil.Obj(
                "matrix4x4",
                Matrix4x4(m),
                "translation",
                new[] { br.Position.X, br.Position.Y, br.Position.Z },
                "rotation_deg",
                br.Rotation * 180.0 / Math.PI,
                "scale",
                new[] { br.ScaleFactors.X, br.ScaleFactors.Y, br.ScaleFactors.Z }
            );

            var outList = new List<Dictionary<string, object>>();
            var truncated = false;
            string truncatedReason = null;
            var depthCapped = false;
            var stack = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            stack.Add(blockName);
            var path = new List<string> { blockName };
            BlockTableRecord rootBtr = null;
            try
            {
                rootBtr = (BlockTableRecord)tr.GetObject(br.BlockTableRecord, OpenMode.ForRead);
            }
            catch
            {
                rootBtr = null;
            }
            if (rootBtr != null)
            {
                CollectBlockEntities(db, tr, depth, includeGeometry, maxEntities, includeLocal, includeWcs, m, path, stack, outList, ref truncated, ref truncatedReason, ref depthCapped);
            }

            tr.Commit();
            return JsonUtil.Obj(
                "ok",
                true,
                "data",
                JsonUtil.Obj(
                    "block_name",
                    blockName,
                    "instance_transform",
                    instanceTransform,
                    "children",
                    outList,
                    "returned",
                    outList.Count,
                    "max_entities",
                    (object)(maxEntities == int.MaxValue ? (int?)null : maxEntities),
                    "has_more",
                    truncated,
                    "depth_capped",
                    depthCapped,
                    "truncated",
                    truncated,
                    "truncated_reason",
                    truncatedReason
                )
            );
        }
    }

    private static void CollectBlockEntities(
        Database db,
        Transaction tr,
        int depth,
        bool includeGeometry,
        int maxEntities,
        bool includeLocal,
        bool includeWcs,
        Matrix3d toRoot,
        List<string> path,
        HashSet<string> stack,
        List<Dictionary<string, object>> outList,
        ref bool truncated,
        ref string truncatedReason,
        ref bool depthCapped
    )
    {
        if (truncated) return;
        if (outList.Count >= maxEntities)
        {
            truncated = true;
            truncatedReason = "max_entities";
            return;
        }
        if (path.Count == 0) return;
        var blockName = path[path.Count - 1];
        var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
        if (!bt.Has(blockName)) return;
        var btr = (BlockTableRecord)tr.GetObject(bt[blockName], OpenMode.ForRead);

        foreach (ObjectId id in btr)
        {
            if (outList.Count >= maxEntities)
            {
                truncated = true;
                truncatedReason = "max_entities";
                return;
            }
            var ent = tr.GetObject(id, OpenMode.ForRead) as Entity;
            if (ent == null) continue;

            var nested = ent as BlockReference;
            if (nested != null && depth > 1)
            {
                var childName = "Block";
                try
                {
                    var btr2 = (BlockTableRecord)tr.GetObject(nested.BlockTableRecord, OpenMode.ForRead);
                    if (btr2 != null && !string.IsNullOrWhiteSpace(btr2.Name)) childName = btr2.Name;
                }
                catch
                {
                }
                if (stack.Contains(childName))
                {
                    truncated = true;
                    truncatedReason = "cycle";
                    return;
                }
                stack.Add(childName);
                path.Add(childName);
                var nextToRoot = nested.BlockTransform * toRoot;
                CollectBlockEntities(db, tr, depth - 1, includeGeometry, maxEntities, includeLocal, includeWcs, nextToRoot, path, stack, outList, ref truncated, ref truncatedReason, ref depthCapped);
                path.RemoveAt(path.Count - 1);
                stack.Remove(childName);
                if (truncated) return;
                continue;
            }

            if (nested != null)
            {
                // depth 用尽：这条块引用被当普通条目平铺出来了，树并没有真的展开。
                // 以前 truncated 仍是 false，调用方看到的就是"完整展开"
                depthCapped = true;
            }

            var dxf = ent.GetRXClass().DxfName;
            var item = JsonUtil.Obj(
                "def_entity_id",
                ent.Handle.ToString(),
                "type",
                dxf,
                "layer",
                ent.Layer,
                "props",
                DescribeProps(ent),
                "block_path",
                path.ToArray(),
                "transform_to_root",
                Matrix4x4(toRoot)
            );
            if (includeGeometry)
            {
                if (includeLocal)
                {
                    item["local_geometry"] = DescribeGeometry(ent);
                }
                if (includeWcs)
                {
                    item["wcs_geometry"] = DescribeGeometryWcs(ent, toRoot);
                }
            }
            outList.Add(item);
        }
    }

    private static object Matrix4x4(Matrix3d m)
    {
        var rows = new List<double[]>();
        for (var r = 0; r < 4; r++)
        {
            var row = new double[4];
            for (var c = 0; c < 4; c++)
            {
                row[c] = m[r, c];
            }
            rows.Add(row);
        }
        return rows;
    }

    private static Dictionary<string, object> DescribeGeometryWcs(Entity ent, Matrix3d m)
    {
        var ln = ent as Line;
        if (ln != null)
        {
            var p1 = ln.StartPoint.TransformBy(m);
            var p2 = ln.EndPoint.TransformBy(m);
            return JsonUtil.Obj("from", new[] { p1.X, p1.Y }, "to", new[] { p2.X, p2.Y });
        }
        var pl = ent as Polyline;
        if (pl != null)
        {
            var pts = new List<double[]>();
            for (var i = 0; i < pl.NumberOfVertices; i++)
            {
                var p = pl.GetPoint3dAt(i).TransformBy(m);
                pts.Add(new[] { p.X, p.Y });
            }
            return JsonUtil.Obj("points", pts, "closed", pl.Closed);
        }
        var c = ent as Circle;
        if (c != null)
        {
            var pts = new List<double[]>();
            var n = 36;
            for (var i = 0; i < n; i++)
            {
                var a = 2.0 * Math.PI * i / n;
                var p = new Point3d(c.Center.X + c.Radius * Math.Cos(a), c.Center.Y + c.Radius * Math.Sin(a), c.Center.Z).TransformBy(m);
                pts.Add(new[] { p.X, p.Y });
            }
            return JsonUtil.Obj("points", pts, "approx", true, "kind", "Circle");
        }
        var arc = ent as Arc;
        if (arc != null)
        {
            var pts = new List<double[]>();
            var n = 36;
            var a0 = arc.StartAngle;
            var a1 = arc.EndAngle;
            var da = (a1 - a0) / n;
            for (var i = 0; i <= n; i++)
            {
                var a = a0 + da * i;
                var p = new Point3d(arc.Center.X + arc.Radius * Math.Cos(a), arc.Center.Y + arc.Radius * Math.Sin(a), arc.Center.Z).TransformBy(m);
                pts.Add(new[] { p.X, p.Y });
            }
            return JsonUtil.Obj("points", pts, "approx", true, "kind", "Arc");
        }
        var dt = ent as DBText;
        if (dt != null)
        {
            var p = dt.Position.TransformBy(m);
            return JsonUtil.Obj("text", dt.TextString, "position", new[] { p.X, p.Y });
        }
        var mt = ent as MText;
        if (mt != null)
        {
            var p = mt.Location.TransformBy(m);
            return JsonUtil.Obj("text", mt.Contents, "position", new[] { p.X, p.Y });
        }
        var dim = ent as Dimension;
        if (dim != null)
        {
            var tp = dim.TextPosition.TransformBy(m);
            return JsonUtil.Obj("kind", dim.GetType().Name, "text", dim.DimensionText, "measurement", dim.Measurement, "text_position", new[] { tp.X, tp.Y });
        }
        var el = ent as Ellipse;
        if (el != null)
        {
            var center = el.Center.TransformBy(m);
            var majorEnd = (el.Center + el.MajorAxis).TransformBy(m);
            // 给真实半径而不是扁平比：major_end 与 center 的距离已含块缩放的倍率
            var majorRadius = Math.Sqrt(Math.Pow(majorEnd.X - center.X, 2.0) + Math.Pow(majorEnd.Y - center.Y, 2.0) + Math.Pow(majorEnd.Z - center.Z, 2.0));
            var flatRatio = el.MajorRadius <= 1e-9 ? 0.0 : el.MinorRadius / el.MajorRadius;
            return JsonUtil.Obj("center", new[] { center.X, center.Y }, "major_end", new[] { majorEnd.X, majorEnd.Y }, "major_radius", majorRadius, "minor_radius", majorRadius * flatRatio);
        }
        var sp = ent as Spline;
        if (sp != null)
        {
            var pts = new List<double[]>();
            try
            {
                for (var i = 0; i < sp.NumControlPoints; i++)
                {
                    var p = sp.GetControlPointAt(i).TransformBy(m);
                    pts.Add(new[] { p.X, p.Y });
                }
            }
            catch
            {
            }
            return JsonUtil.Obj("degree", sp.Degree, "is_closed", sp.Closed, "control_points", pts);
        }
        return DescribeGeometry(ent);
    }
}
}
