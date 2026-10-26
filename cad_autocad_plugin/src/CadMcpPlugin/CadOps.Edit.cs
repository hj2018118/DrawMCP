using System;
using System.Collections.Generic;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.Colors;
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
    /// 执行Hatch相关逻辑。
    /// </summary>
    public static Dictionary<string, object> Hatch(string boundaryEntityId, string pattern, double scale, double angleDeg, int? colorAci, string layer)
    {
        return WithModel((tr, db, model) => HatchCore(tr, db, model, boundaryEntityId, pattern, scale, angleDeg, colorAci, layer));
    }

    internal static Dictionary<string, object> HatchCore(Transaction tr, Database db, BlockTableRecord model, string boundaryEntityId, string pattern, double scale, double angleDeg, int? colorAci, string layer)
    {
        if (string.IsNullOrWhiteSpace(pattern))
        {
            return JsonUtil.Obj("ok", false, "error", "pattern required");
        }
        if (!TryGetObjectIdFromHandle(db, boundaryEntityId, out var boundaryId, out var err))
        {
            return JsonUtil.Obj("ok", false, "error", err, "boundary_entity_id", boundaryEntityId);
        }
        var boundary = tr.GetObject(boundaryId, OpenMode.ForRead) as Entity;
        if (boundary == null)
        {
            return JsonUtil.Obj("ok", false, "error", "boundary not found");
        }
        var isClosed = false;
        var pl = boundary as Polyline;
        if (pl != null)
        {
            isClosed = pl.Closed;
        }
        var circle = boundary as Circle;
        if (circle != null)
        {
            isClosed = true;
        }
        if (!isClosed)
        {
            return JsonUtil.Obj("ok", false, "error", "boundary must be closed");
        }

        var h = new Hatch();
        if (!string.IsNullOrWhiteSpace(layer))
        {
            h.Layer = layer;
        }
        if (colorAci.HasValue)
        {
            string _applied;
            h.Color = AciToColor(colorAci.Value, out _applied);
        }
        model.AppendEntity(h);
        tr.AddNewlyCreatedDBObject(h, true);
        h.SetHatchPattern(HatchPatternType.PreDefined, pattern);
        h.PatternScale = scale;
        h.PatternAngle = angleDeg * Math.PI / 180.0;
        var loopIds = new ObjectIdCollection();
        loopIds.Add(boundaryId);
        h.Associative = true;
        h.AppendLoop(HatchLoopTypes.Outermost, loopIds);
        h.EvaluateHatch(true);
        return JsonUtil.Obj("ok", true, "entity_id", EntityId(h), "hatch", JsonUtil.Obj("boundary_entity_id", boundaryEntityId, "pattern", pattern, "scale", scale, "angle_deg", angleDeg));
    }

    private static double Cross2d(Vector2d a, Vector2d b)
    {
        return a.X * b.Y - a.Y * b.X;
    }

    private static bool TryIntersectInfiniteLines(Line l1, Line l2, out Point2d ip)
    {
        ip = new Point2d();
        var p = new Point2d(l1.StartPoint.X, l1.StartPoint.Y);
        var r = new Vector2d(l1.EndPoint.X - l1.StartPoint.X, l1.EndPoint.Y - l1.StartPoint.Y);
        var q = new Point2d(l2.StartPoint.X, l2.StartPoint.Y);
        var s = new Vector2d(l2.EndPoint.X - l2.StartPoint.X, l2.EndPoint.Y - l2.StartPoint.Y);
        var denom = Cross2d(r, s);
        if (Math.Abs(denom) < 1e-12)
        {
            return false;
        }
        var qp = new Vector2d(q.X - p.X, q.Y - p.Y);
        var t = Cross2d(qp, s) / denom;
        ip = new Point2d(p.X + t * r.X, p.Y + t * r.Y);
        return true;
    }

    private static Vector2d UnitAwayFromIntersection(Line ln, Point2d ip, out bool startIsNear)
    {
        var s = new Point2d(ln.StartPoint.X, ln.StartPoint.Y);
        var e = new Point2d(ln.EndPoint.X, ln.EndPoint.Y);
        var ds = s.GetDistanceTo(ip);
        var de = e.GetDistanceTo(ip);
        startIsNear = ds <= de;
        var far = startIsNear ? e : s;
        var v = new Vector2d(far.X - ip.X, far.Y - ip.Y);
        if (v.Length < 1e-12)
        {
            v = new Vector2d(ln.EndPoint.X - ln.StartPoint.X, ln.EndPoint.Y - ln.StartPoint.Y);
        }
        return v.GetNormal();
    }

    private const double BoundsEps = 1e-9;

    private static double BudgetFromIntersection(Line ln, Point2d ip, bool startIsNear)
    {
        var far = startIsNear
            ? new Point2d(ln.EndPoint.X, ln.EndPoint.Y)
            : new Point2d(ln.StartPoint.X, ln.StartPoint.Y);
        return ip.GetDistanceTo(far);
    }

    private static string NumText(double v)
    {
        return v.ToString("0.######", System.Globalization.CultureInfo.InvariantCulture);
    }

    /// <summary>
    /// 执行FilletLines相关逻辑。
    /// </summary>
    public static Dictionary<string, object> FilletLines(string line1EntityId, string line2EntityId, double radius, bool trim)
    {
        return WithModel((tr, db, model) => FilletLinesCore(tr, db, model, line1EntityId, line2EntityId, radius, trim));
    }

    internal static Dictionary<string, object> FilletLinesCore(Transaction tr, Database db, BlockTableRecord model, string line1EntityId, string line2EntityId, double radius, bool trim)
    {
        if (!TryGetObjectIdFromHandle(db, line1EntityId, out var id1, out var err1))
        {
            return JsonUtil.Obj("ok", false, "error", err1, "line1_entity_id", line1EntityId);
        }
        if (!TryGetObjectIdFromHandle(db, line2EntityId, out var id2, out var err2))
        {
            return JsonUtil.Obj("ok", false, "error", err2, "line2_entity_id", line2EntityId);
        }
        var l1 = tr.GetObject(id1, OpenMode.ForWrite) as Line;
        var l2 = tr.GetObject(id2, OpenMode.ForWrite) as Line;
        if (l1 == null || l2 == null)
        {
            return JsonUtil.Obj("ok", false, "error", "only LINE supported");
        }
        if (!TryIntersectInfiniteLines(l1, l2, out var ip))
        {
            return JsonUtil.Obj("ok", false, "error", "lines are parallel");
        }
        var d1 = UnitAwayFromIntersection(l1, ip, out var l1StartNear);
        var d2 = UnitAwayFromIntersection(l2, ip, out var l2StartNear);
        var dot = d1.DotProduct(d2);
        if (dot < -1.0) dot = -1.0;
        if (dot > 1.0) dot = 1.0;
        var theta = Math.Acos(dot);
        if (theta < 1e-6 || Math.Abs(Math.PI - theta) < 1e-6)
        {
            return JsonUtil.Obj("ok", false, "error", "invalid angle");
        }
        var t = radius / Math.Tan(theta / 2.0);
        // calc.fillet 也是按「切点不许跑出线段」判无解，画图侧不能把这种半径照画
        var budget1 = BudgetFromIntersection(l1, ip, l1StartNear);
        var budget2 = BudgetFromIntersection(l2, ip, l2StartNear);
        if (t > budget1 + BoundsEps || t > budget2 + BoundsEps)
        {
            var maxRadius = Math.Min(budget1, budget2) * Math.Tan(theta / 2.0);
            return JsonUtil.Obj("ok", false,
                "error", "半径 " + NumText(radius) + " 太大：切点会跑出线段端点，这两条线最多能用约 " + NumText(maxRadius)
                         + "（两侧可用长度 " + NumText(budget1) + " / " + NumText(budget2) + "）",
                "kind", "FILLET", "requested_radius", radius, "max_radius", maxRadius,
                "available_lengths", new[] { budget1, budget2 });
        }
        var t1 = new Point2d(ip.X + d1.X * t, ip.Y + d1.Y * t);
        var t2 = new Point2d(ip.X + d2.X * t, ip.Y + d2.Y * t);
        var b = new Vector2d(d1.X + d2.X, d1.Y + d2.Y);
        if (b.Length < 1e-9)
        {
            return JsonUtil.Obj("ok", false, "error", "invalid bisector");
        }
        b = b.GetNormal();
        var cdist = radius / Math.Sin(theta / 2.0);
        var c = new Point2d(ip.X + b.X * cdist, ip.Y + b.Y * cdist);
        var startAng = Math.Atan2(t1.Y - c.Y, t1.X - c.X);
        var endAng = Math.Atan2(t2.Y - c.Y, t2.X - c.X);
        if (endAng < startAng)
        {
            endAng += Math.PI * 2.0;
        }

        var arc = new Arc(new Point3d(c.X, c.Y, 0.0), radius, startAng, endAng);
        model.AppendEntity(arc);
        tr.AddNewlyCreatedDBObject(arc, true);

        if (trim)
        {
            var p1 = new Point3d(t1.X, t1.Y, 0.0);
            var p2 = new Point3d(t2.X, t2.Y, 0.0);
            if (l1StartNear)
            {
                l1.StartPoint = p1;
            }
            else
            {
                l1.EndPoint = p1;
            }
            if (l2StartNear)
            {
                l2.StartPoint = p2;
            }
            else
            {
                l2.EndPoint = p2;
            }
        }

        return JsonUtil.Obj("ok", true, "entity_id", EntityId(arc), "kind", "FILLET", "radius", radius, "trim", trim, "modified_lines", new[] { line1EntityId, line2EntityId });
    }

    /// <summary>
    /// 执行ChamferLines相关逻辑。
    /// </summary>
    public static Dictionary<string, object> ChamferLines(string line1EntityId, string line2EntityId, double d1Dist, double d2Dist, bool trim)
    {
        return WithModel((tr, db, model) => ChamferLinesCore(tr, db, model, line1EntityId, line2EntityId, d1Dist, d2Dist, trim));
    }

    internal static Dictionary<string, object> ChamferLinesCore(Transaction tr, Database db, BlockTableRecord model, string line1EntityId, string line2EntityId, double d1Dist, double d2Dist, bool trim)
    {
        if (!TryGetObjectIdFromHandle(db, line1EntityId, out var id1, out var err1))
        {
            return JsonUtil.Obj("ok", false, "error", err1, "line1_entity_id", line1EntityId);
        }
        if (!TryGetObjectIdFromHandle(db, line2EntityId, out var id2, out var err2))
        {
            return JsonUtil.Obj("ok", false, "error", err2, "line2_entity_id", line2EntityId);
        }
        var l1 = tr.GetObject(id1, OpenMode.ForWrite) as Line;
        var l2 = tr.GetObject(id2, OpenMode.ForWrite) as Line;
        if (l1 == null || l2 == null)
        {
            return JsonUtil.Obj("ok", false, "error", "only LINE supported");
        }
        if (!TryIntersectInfiniteLines(l1, l2, out var ip))
        {
            return JsonUtil.Obj("ok", false, "error", "lines are parallel");
        }
        var v1 = UnitAwayFromIntersection(l1, ip, out var l1StartNear);
        var v2 = UnitAwayFromIntersection(l2, ip, out var l2StartNear);
        var budget1 = BudgetFromIntersection(l1, ip, l1StartNear);
        var budget2 = BudgetFromIntersection(l2, ip, l2StartNear);
        if (d1Dist > budget1 + BoundsEps || d2Dist > budget2 + BoundsEps)
        {
            return JsonUtil.Obj("ok", false,
                "error", "倒角距离超出了两边各自还剩的长度：第 1 边可用 " + NumText(budget1)
                         + "、第 2 边可用 " + NumText(budget2),
                "kind", "CHAMFER", "requested_d1", d1Dist, "requested_d2", d2Dist,
                "available_lengths", new[] { budget1, budget2 });
        }
        var p1 = new Point2d(ip.X + v1.X * d1Dist, ip.Y + v1.Y * d1Dist);
        var p2 = new Point2d(ip.X + v2.X * d2Dist, ip.Y + v2.Y * d2Dist);

        var ch = new Line(new Point3d(p1.X, p1.Y, 0.0), new Point3d(p2.X, p2.Y, 0.0));
        model.AppendEntity(ch);
        tr.AddNewlyCreatedDBObject(ch, true);

        if (trim)
        {
            var lp1 = new Point3d(p1.X, p1.Y, 0.0);
            var lp2 = new Point3d(p2.X, p2.Y, 0.0);
            if (l1StartNear)
            {
                l1.StartPoint = lp1;
            }
            else
            {
                l1.EndPoint = lp1;
            }
            if (l2StartNear)
            {
                l2.StartPoint = lp2;
            }
            else
            {
                l2.EndPoint = lp2;
            }
        }

        return JsonUtil.Obj("ok", true, "entity_id", EntityId(ch), "kind", "CHAMFER", "d1", d1Dist, "d2", d2Dist, "trim", trim, "modified_lines", new[] { line1EntityId, line2EntityId });
    }

    /// <summary>
    /// 执行Undo相关逻辑。
    /// </summary>
    public static Dictionary<string, object> Undo(int steps)
    {
        if (steps <= 0)
        {
            steps = 1;
        }
        var doc = RequireActiveDocument();
        for (var i = 0; i < steps; i++)
        {
            doc.SendStringToExecute("._UNDO 1 ", true, false, false);
        }
        // SendStringToExecute 只是把命令排队，命令是否真的执行完这里并不知道
        return JsonUtil.Obj("ok", true, "steps", steps, "applied", "queued");
    }

    /// <summary>
    /// 执行Redo相关逻辑。
    /// </summary>
    public static Dictionary<string, object> Redo(int steps)
    {
        if (steps <= 0)
        {
            steps = 1;
        }
        var doc = RequireActiveDocument();
        for (var i = 0; i < steps; i++)
        {
            doc.SendStringToExecute("._REDO ", true, false, false);
        }
        // Redo 命令没有步数参数，一次触发只重做一步；applied=queued 说明尚未确认结果
        return JsonUtil.Obj("ok", true, "steps", steps, "applied", "queued", "note", "._REDO 无步数参数，steps>1 时可能只重做一步");
    }
}
}
