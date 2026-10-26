using System;
using System.Collections.Generic;
using System.Globalization;
using System.Collections.Specialized;
using System.Text.RegularExpressions;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.EditorInput;
using Autodesk.AutoCAD.Geometry;

namespace CadMcpPlugin
{
/// <summary>
/// CAD 相关类型封装。
/// </summary>
public static partial class CadOps
{
    /// <summary>
    /// 执行GetDrawingInfo相关逻辑。
    /// </summary>
    public static Dictionary<string, object> GetDrawingInfo()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null)
        {
            return JsonUtil.Obj("ok", false, "error", "No active document");
        }
        var db = doc.Database;
        var units = db != null ? db.Insunits.ToString() : null;
        // 枚举名（MetricMillimeters）模型读不懂，补一个 ACI INSUNITS 数值码：4=毫米
        var unitsCode = db != null ? (int?)Convert.ToInt32(db.Insunits) : (int?)null;
        var layout = LayoutManager.Current != null ? LayoutManager.Current.CurrentLayout : null;
        var ucs = doc.Editor != null ? doc.Editor.CurrentUserCoordinateSystem : Matrix3d.Identity;
        var origin = ucs.CoordinateSystem3d.Origin;
        var xdir = ucs.CoordinateSystem3d.Xaxis;
        var ydir = ucs.CoordinateSystem3d.Yaxis;
        return JsonUtil.Obj(
            "ok",
            true,
            "data",
            JsonUtil.Obj(
                "units",
                units,
                "units_code",
                unitsCode,
                "layout",
                layout,
                "ucs",
                JsonUtil.Obj(
                    "origin",
                    new[] { origin.X, origin.Y, origin.Z },
                    "xdir",
                    new[] { xdir.X, xdir.Y, xdir.Z },
                    "ydir",
                    new[] { ydir.X, ydir.Y, ydir.Z }
                )
            )
        );
    }

    /// <summary>
    /// 执行实体相关逻辑。
    /// </summary>
    public static Dictionary<string, object> ListEntities(NameValueCollection qs)
    {
        var doc = RequireActiveDocument();
        var typeFilter = qs != null ? qs["type"] : null;
        var layerFilter = qs != null ? qs["layer"] : null;
        var space = qs != null ? qs["space"] : null;
        var nameRegex = qs != null ? qs["name_regex"] : null;
        var includeProps = false;
        if (qs != null && !string.IsNullOrWhiteSpace(qs["include_props"]))
        {
            bool.TryParse(qs["include_props"], out includeProps);
        }
        var includeTotal = false;
        if (qs != null && !string.IsNullOrWhiteSpace(qs["include_total"]))
        {
            bool.TryParse(qs["include_total"], out includeTotal);
        }
        var includeStats = false;
        if (qs != null && !string.IsNullOrWhiteSpace(qs["include_stats"]))
        {
            bool.TryParse(qs["include_stats"], out includeStats);
        }
        double? minX = null;
        double? minY = null;
        double? maxX = null;
        double? maxY = null;
        if (qs != null)
        {
            // 不带 InvariantCulture 时，逗号小数 locale 会把 "12.5" 判成非法值，边界条件被静默丢掉
            if (double.TryParse(qs["min_x"], NumberStyles.Float, CultureInfo.InvariantCulture, out var t1)) minX = t1;
            if (double.TryParse(qs["min_y"], NumberStyles.Float, CultureInfo.InvariantCulture, out var t2)) minY = t2;
            if (double.TryParse(qs["max_x"], NumberStyles.Float, CultureInfo.InvariantCulture, out var t3)) maxX = t3;
            if (double.TryParse(qs["max_y"], NumberStyles.Float, CultureInfo.InvariantCulture, out var t4)) maxY = t4;
        }
        var hasBounds = minX.HasValue && minY.HasValue && maxX.HasValue && maxY.HasValue;
        Regex nameRe = null;
        if (!string.IsNullOrWhiteSpace(nameRegex))
        {
            try
            {
                nameRe = new Regex(nameRegex, RegexOptions.IgnoreCase);
            }
            catch
            {
                nameRe = null;
            }
        }
        // 取数不设限制：不传 limit 就是全量，传了就按这个页取，没有硬顶。
        // 代价说清楚：扫描在 CAD 主线程队列里跑，实测 500 条 751ms，
        // 上万条会撞上 WorkItem 的队列超时（已同步放宽），届时报 deadline_expired 而不是静默少给。
        var limit = int.MaxValue;
        var offset = 0;
        if (qs != null && int.TryParse(qs["limit"], NumberStyles.Integer, CultureInfo.InvariantCulture, out var lim) && lim > 0)
        {
            limit = lim;
        }
        if (qs != null && int.TryParse(qs["offset"], NumberStyles.Integer, CultureInfo.InvariantCulture, out var off) && off >= 0)
        {
            offset = off;
        }

        using (doc.LockDocument())
        {
            var db = doc.Database;
            using var tr = db.TransactionManager.StartTransaction();
            var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
            var spaceId = string.Equals(space, "paper", StringComparison.OrdinalIgnoreCase) ? bt[BlockTableRecord.PaperSpace] : bt[BlockTableRecord.ModelSpace];
            var btr = (BlockTableRecord)tr.GetObject(spaceId, OpenMode.ForRead);
            var list = new List<Dictionary<string, object>>();
            var total = 0;
            Dictionary<string, int> byType = null;
            Dictionary<string, int> byLayer = null;
            if (includeStats)
            {
                byType = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
                byLayer = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
            }

            var idx = 0;
            // 页满之后再出现的 ObjectId 一律不打开：那之后的匹配还剩几条说不准，
            // 所以 has_more 保守给 true、total 干脆不给（与 cad.search_text 同一条规则）
            var moreUnopened = false;
            foreach (ObjectId id in btr)
            {
                if (list.Count >= limit)
                {
                    if (!includeTotal)
                    {
                        moreUnopened = true;
                        idx++;
                        continue;
                    }
                    // include_total：这一页不再进条目，但继续打开实体把总数数准
                }
                var ent = tr.GetObject(id, OpenMode.ForRead) as Entity;
                if (ent == null)
                {
                    idx++;
                    continue;
                }
                var dxf = ent.GetRXClass().DxfName;
                if (!string.IsNullOrWhiteSpace(typeFilter) && !string.Equals(dxf, typeFilter, StringComparison.OrdinalIgnoreCase))
                {
                    idx++;
                    continue;
                }
                if (!string.IsNullOrWhiteSpace(layerFilter) && !string.Equals(ent.Layer, layerFilter, StringComparison.OrdinalIgnoreCase))
                {
                    idx++;
                    continue;
                }

                var name = dxf;
                var br = ent as BlockReference;
                if (br != null)
                {
                    try
                    {
                        var btr2 = (BlockTableRecord)tr.GetObject(br.BlockTableRecord, OpenMode.ForRead);
                        if (btr2 != null && !string.IsNullOrWhiteSpace(btr2.Name)) name = btr2.Name;
                    }
                    catch
                    {
                    }
                }
                var t = ent as DBText;
                if (t != null && !string.IsNullOrWhiteSpace(t.TextString))
                {
                    name = t.TextString;
                }
                var mt = ent as MText;
                if (mt != null && !string.IsNullOrWhiteSpace(mt.Contents))
                {
                    name = mt.Contents;
                }
                if (nameRe != null && !nameRe.IsMatch(name ?? ""))
                {
                    idx++;
                    continue;
                }

                Dictionary<string, object> bounds = null;
                try
                {
                    var ext = ent.GeometricExtents;
                    bounds = JsonUtil.Obj("min", new[] { ext.MinPoint.X, ext.MinPoint.Y }, "max", new[] { ext.MaxPoint.X, ext.MaxPoint.Y });
                    if (hasBounds)
                    {
                        if (ext.MaxPoint.X < minX.Value || ext.MinPoint.X > maxX.Value || ext.MaxPoint.Y < minY.Value || ext.MinPoint.Y > maxY.Value)
                        {
                            idx++;
                            continue;
                        }
                    }
                }
                catch
                {
                    bounds = null;
                    if (hasBounds)
                    {
                        idx++;
                        continue;
                    }
                }

                total++;
                // offset 数的是「过滤后第几条匹配」，不是第几个实体：
                // 按实体下标翻页时，加不加 type/layer 过滤会让页与页之间重叠或漏项
                if (total <= offset)
                {
                    idx++;
                    continue;
                }
                if (includeStats)
                {
                    byType[dxf] = byType.ContainsKey(dxf) ? byType[dxf] + 1 : 1;
                    var lyr = ent.Layer ?? "0";
                    byLayer[lyr] = byLayer.ContainsKey(lyr) ? byLayer[lyr] + 1 : 1;
                }

                var item = JsonUtil.Obj("entity_id", ent.Handle.ToString(), "type", dxf, "layer", ent.Layer, "name", name, "bounds", bounds);
                if (includeProps)
                {
                    item["props"] = DescribeProps(ent);
                }
                if (list.Count < limit)
                {
                    list.Add(item);
                }
                idx++;
            }
            tr.Commit();
            Dictionary<string, object> stats = null;
            if (includeStats)
            {
                stats = JsonUtil.Obj("by_type", byType, "by_layer", byLayer);
            }
            var returned = list.Count;
            // 页满后还有没打开的 id，就说不准后面还有几条匹配：总数宁可不给，也不给半程数
            var totalKnown = !moreUnopened;
            var hasMore = totalKnown ? total > offset + returned : true;
            return JsonUtil.Obj(
                "ok",
                true,
                "data",
                JsonUtil.Obj(
                    "entities",
                    list,
                    "returned",
                    returned,
                    "limit",
                    (object)(limit == int.MaxValue ? (int?)null : limit),
                    "offset",
                    offset,
                    "truncated",
                    moreUnopened,
                    "has_more",
                    hasMore,
                    "next_offset",
                    hasMore ? (object)(offset + returned) : null,
                    "total",
                    totalKnown ? (object)total : null,
                    "stats",
                    stats,
                    "filters",
                    JsonUtil.Obj("type", typeFilter, "layer", layerFilter, "space", space, "name_regex", nameRegex, "include_props", includeProps, "bounds", hasBounds ? JsonUtil.Obj("min_x", minX, "min_y", minY, "max_x", maxX, "max_y", maxY) : null)
                )
            );
        }
    }

    /// <summary>
    /// 执行实体相关逻辑。
    /// </summary>
    public static Dictionary<string, object> GetEntities(object idsObj, bool includeGeometry)
    {
        var doc = RequireActiveDocument();
        var idsArr = idsObj as object[];
        if (idsArr == null || idsArr.Length == 0)
        {
            return JsonUtil.Obj("ok", false, "error", "entity_ids required");
        }

        using (doc.LockDocument())
        {
            var db = doc.Database;
            using var tr = db.TransactionManager.StartTransaction();
            var list = new List<Dictionary<string, object>>();
            foreach (var it in idsArr)
            {
                var eid = Convert.ToString(it);
                if (string.IsNullOrWhiteSpace(eid))
                {
                    continue;
                }
                if (!TryGetObjectIdFromHandle(db, eid, out var oid, out var err))
                {
                    list.Add(JsonUtil.Obj("ok", false, "entity_id", eid, "error", err));
                    continue;
                }
                var ent = tr.GetObject(oid, OpenMode.ForRead) as Entity;
                if (ent == null)
                {
                    list.Add(JsonUtil.Obj("ok", false, "entity_id", eid, "error", "entity not found"));
                    continue;
                }

                var dxf = ent.GetRXClass().DxfName;
                var obj = JsonUtil.Obj("ok", true, "entity_id", eid, "type", dxf, "layer", ent.Layer, "props", DescribeProps(ent));

                if (includeGeometry)
                {
                    obj["geometry"] = DescribeGeometry(ent);
                }
                list.Add(obj);
            }
            tr.Commit();
            return JsonUtil.Obj("ok", true, "data", JsonUtil.Obj("entities", list));
        }
    }

    private static Dictionary<string, object> DescribeGeometry(Entity ent)
    {
        var ln = ent as Line;
        if (ln != null)
        {
            return JsonUtil.Obj("from", new[] { ln.StartPoint.X, ln.StartPoint.Y }, "to", new[] { ln.EndPoint.X, ln.EndPoint.Y });
        }
        var pl = ent as Polyline;
        if (pl != null)
        {
            var pts = new List<double[]>();
            for (var i = 0; i < pl.NumberOfVertices; i++)
            {
                var p = pl.GetPoint2dAt(i);
                pts.Add(new[] { p.X, p.Y });
            }
            return JsonUtil.Obj("points", pts, "closed", pl.Closed);
        }
        var c = ent as Circle;
        if (c != null)
        {
            return JsonUtil.Obj("center", new[] { c.Center.X, c.Center.Y }, "radius", c.Radius);
        }
        var a = ent as Arc;
        if (a != null)
        {
            return JsonUtil.Obj(
                "center",
                new[] { a.Center.X, a.Center.Y },
                "radius",
                a.Radius,
                "start_angle_deg",
                a.StartAngle * 180.0 / Math.PI,
                "end_angle_deg",
                a.EndAngle * 180.0 / Math.PI
            );
        }
        var t = ent as DBText;
        if (t != null) return JsonUtil.Obj("text", t.TextString, "height", t.Height, "rotation_deg", t.Rotation * 180.0 / Math.PI, "position", new[] { t.Position.X, t.Position.Y });
        var mt = ent as MText;
        if (mt != null) return JsonUtil.Obj("text", mt.Contents, "height", mt.TextHeight, "rotation_deg", mt.Rotation * 180.0 / Math.PI, "position", new[] { mt.Location.X, mt.Location.Y });
        var ad = ent as AlignedDimension;
        if (ad != null)
        {
            return JsonUtil.Obj(
                "kind",
                ad.GetType().Name,
                "text",
                ad.DimensionText,
                "measurement",
                ad.Measurement,
                "xline1",
                new[] { ad.XLine1Point.X, ad.XLine1Point.Y },
                "xline2",
                new[] { ad.XLine2Point.X, ad.XLine2Point.Y },
                "dim_line_point",
                new[] { ad.DimLinePoint.X, ad.DimLinePoint.Y }
            );
        }
        var rd = ent as RotatedDimension;
        if (rd != null)
        {
            return JsonUtil.Obj(
                "kind",
                rd.GetType().Name,
                "text",
                rd.DimensionText,
                "measurement",
                rd.Measurement,
                "xline1",
                new[] { rd.XLine1Point.X, rd.XLine1Point.Y },
                "xline2",
                new[] { rd.XLine2Point.X, rd.XLine2Point.Y },
                "dim_line_point",
                new[] { rd.DimLinePoint.X, rd.DimLinePoint.Y }
            );
        }
        var dim = ent as Dimension;
        if (dim != null)
        {
            var tp = dim.TextPosition;
            return JsonUtil.Obj("kind", dim.GetType().Name, "text", dim.DimensionText, "measurement", dim.Measurement, "text_position", new[] { tp.X, tp.Y });
        }
        var br = ent as BlockReference;
        if (br != null)
        {
            var attrs = new List<Dictionary<string, object>>();
            try
            {
                foreach (ObjectId aid in br.AttributeCollection)
                {
                    if (aid.IsNull) continue;
                    var ar = br.Database.TransactionManager.TopTransaction.GetObject(aid, OpenMode.ForRead) as AttributeReference;
                    if (ar == null) continue;
                    attrs.Add(JsonUtil.Obj("tag", ar.Tag, "text", ar.TextString));
                }
            }
            catch
            {
            }
            return JsonUtil.Obj(
                "kind",
                "BlockReference",
                "position",
                new[] { br.Position.X, br.Position.Y },
                "rotation_deg",
                br.Rotation * 180.0 / Math.PI,
                "scale",
                new[] { br.ScaleFactors.X, br.ScaleFactors.Y, br.ScaleFactors.Z },
                "attributes",
                attrs
            );
        }
        var h = ent as Hatch;
        if (h != null)
        {
            return JsonUtil.Obj("kind", "Hatch", "pattern", h.PatternName, "scale", h.PatternScale, "angle_deg", h.PatternAngle * 180.0 / Math.PI, "area", h.Area, "loops", h.NumberOfLoops);
        }
        var el = ent as Ellipse;
        if (el != null)
        {
            var major = el.MajorAxis;
            return JsonUtil.Obj(
                "center",
                new[] { el.Center.X, el.Center.Y },
                "major_axis",
                new[] { major.X, major.Y, major.Z },
                "major_radius",
                el.MajorRadius,
                "minor_radius",
                el.MinorRadius,
                "start_param_rad",
                el.StartParam,
                "end_param_rad",
                el.EndParam,
                "is_closed",
                el.Closed
            );
        }
        var sp = ent as Spline;
        if (sp != null)
        {
            var pts = new List<double[]>();
            try
            {
                for (var i = 0; i < sp.NumControlPoints; i++)
                {
                    var p = sp.GetControlPointAt(i);
                    pts.Add(new[] { p.X, p.Y });
                }
            }
            catch
            {
            }
            return JsonUtil.Obj("degree", sp.Degree, "is_closed", sp.Closed, "control_points", pts);
        }
        var pl2 = ent as Polyline2d;
        if (pl2 != null)
        {
            var pts = new List<double[]>();
            try
            {
                foreach (ObjectId vid in pl2)
                {
                    var v = pl2.Database.TransactionManager.TopTransaction.GetObject(vid, OpenMode.ForRead) as Vertex2d;
                    if (v == null) continue;
                    pts.Add(new[] { v.Position.X, v.Position.Y });
                }
            }
            catch
            {
            }
            return JsonUtil.Obj("points", pts, "closed", pl2.Closed);
        }
        var pl3 = ent as Polyline3d;
        if (pl3 != null)
        {
            var pts = new List<double[]>();
            try
            {
                foreach (ObjectId vid in pl3)
                {
                    var v = pl3.Database.TransactionManager.TopTransaction.GetObject(vid, OpenMode.ForRead) as PolylineVertex3d;
                    if (v == null) continue;
                    pts.Add(new[] { v.Position.X, v.Position.Y });
                }
            }
            catch
            {
            }
            return JsonUtil.Obj("points", pts, "closed", pl3.Closed);
        }
        return JsonUtil.Obj("type", ent.GetType().Name);
    }

    private static Dictionary<string, object> DescribeProps(Entity ent)
    {
        if (ent == null) return JsonUtil.Obj();
        var c = ent.Color;
        var color = "ByLayer";
        var colorAci = -1;
        if (c != null)
        {
            colorAci = c.ColorIndex;
            if (c.IsByBlock) color = "ByBlock";
            else if (c.IsByLayer) color = "ByLayer";
            else color = colorAci.ToString();
        }
        return JsonUtil.Obj(
            "color",
            color,
            "color_aci",
            colorAci,
            "linetype",
            ent.Linetype,
            "visible",
            ent.Visible,
            "lineweight",
            ent.LineWeight.ToString()
        );
    }

    /// <summary>
    /// 执行SelectByWindow相关逻辑。
    /// </summary>
    public static Dictionary<string, object> SelectByWindow(double x1, double y1, double x2, double y2, string mode)
    {
        var doc = RequireActiveDocument();
        using (doc.LockDocument())
        {
            var ed = doc.Editor;
            var p1 = new Point3d(x1, y1, 0.0);
            var p2 = new Point3d(x2, y2, 0.0);
            PromptSelectionResult r;
            if (string.Equals(mode, "window", StringComparison.OrdinalIgnoreCase))
            {
                r = ed.SelectWindow(p1, p2);
            }
            else
            {
                r = ed.SelectCrossingWindow(p1, p2);
            }
            if (r.Status != PromptStatus.OK)
            {
                // 用户取消/选不到集以前会被当成 ok:true + 空列表，模型据此回答"框选为空"
                return JsonUtil.Obj(
                    "ok",
                    false,
                    "error",
                    r.Status == PromptStatus.Cancel ? "selection_cancelled" : "selection_failed",
                    "message",
                    $"框选未成功：{r.Status}",
                    "data",
                    JsonUtil.Obj("entity_ids", new List<string>(), "mode", mode)
                );
            }
            var ids = new List<string>();
            if (r.Value != null)
            {
                foreach (SelectedObject so in r.Value)
                {
                    if (so == null)
                    {
                        continue;
                    }
                    var id = so.ObjectId;
                    if (!id.IsNull)
                    {
                        ids.Add(id.Handle.ToString());
                    }
                }
            }
            return JsonUtil.Obj("ok", true, "data", JsonUtil.Obj("entity_ids", ids, "mode", mode));
        }
    }
}
}
