using System;
using System.Collections.Generic;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.Geometry;

namespace CadMcpPlugin
{
/// <summary>
/// CAD 相关类型封装。
///
/// 每个几何操作只有一个实现（`*Core`：在调用方给的事务里干活，自己不提交）。
/// 单条调用走 `WithModel` 开事务，批量原子链把已经开着的事务递进来。
/// 以前原子链在 CadOps.Batch.cs 里把这五个操作又重写了一遍（约 166 行），
/// 一份几何规则两个出处，两条链可以悄悄分家——现在不可能了。
/// </summary>
public static partial class CadOps
{
    /// <summary>
    /// 执行DrawLine相关逻辑。
    /// </summary>
    public static Dictionary<string, object> DrawLine(double x1, double y1, double x2, double y2, string layer)
    {
        var layerPart = string.IsNullOrWhiteSpace(layer) ? "默认" : layer;
        StatusManager.Instance.SetStatus("绘制线条", 10, $"处理中：绘制线段（({x1:F2},{y1:F2})→({x2:F2},{y2:F2})；图层: {layerPart}）");
        try
        {
            var result = WithModel((tr, db, model) => DrawLineCore(tr, model, x1, y1, x2, y2, layer));
            StatusManager.Instance.SetStatus("绘制线条", 100, $"完成：线段已写入模型空间（entity_id={result["entity_id"]}）。");
            return result;
        }
        catch (Exception ex)
        {
            StatusManager.Instance.SetStatus("绘制线条", 100, $"失败：{ex.Message}");
            throw;
        }
    }

    internal static Dictionary<string, object> DrawLineCore(Transaction tr, BlockTableRecord model, double x1, double y1, double x2, double y2, string layer)
    {
        var ln = new Line(new Point3d(x1, y1, 0.0), new Point3d(x2, y2, 0.0));
        if (!string.IsNullOrWhiteSpace(layer))
        {
            ln.Layer = layer;
        }
        model.AppendEntity(ln);
        tr.AddNewlyCreatedDBObject(ln, true);
        return JsonUtil.Obj("ok", true, "entity_id", EntityId(ln), "entity", JsonUtil.Obj("type", "LINE", "layer", ln.Layer));
    }

    /// <summary>
    /// 执行DrawCircle相关逻辑。
    /// </summary>
    public static Dictionary<string, object> DrawCircle(double centerX, double centerY, double radius, string layer)
    {
        var layerPart = string.IsNullOrWhiteSpace(layer) ? "默认" : layer;
        StatusManager.Instance.SetStatus("绘制圆", 10, $"处理中：绘制圆（中心: {centerX:F2},{centerY:F2}；半径: {radius:F2}；图层: {layerPart}）");
        try
        {
            var result = WithModel((tr, db, model) => DrawCircleCore(tr, model, centerX, centerY, radius, layer));
            StatusManager.Instance.SetStatus("绘制圆", 100, $"完成：圆已写入模型空间（entity_id={result["entity_id"]}）。");
            return result;
        }
        catch (Exception ex)
        {
            StatusManager.Instance.SetStatus("绘制圆", 100, $"失败：{ex.Message}");
            throw;
        }
    }

    internal static Dictionary<string, object> DrawCircleCore(Transaction tr, BlockTableRecord model, double centerX, double centerY, double radius, string layer)
    {
        var c = new Circle(new Point3d(centerX, centerY, 0.0), Vector3d.ZAxis, radius);
        if (!string.IsNullOrWhiteSpace(layer))
        {
            c.Layer = layer;
        }
        model.AppendEntity(c);
        tr.AddNewlyCreatedDBObject(c, true);
        return JsonUtil.Obj("ok", true, "entity_id", EntityId(c), "entity", JsonUtil.Obj("type", "CIRCLE", "layer", c.Layer, "radius", radius));
    }

    /// <summary>
    /// 执行DrawArc相关逻辑。
    /// </summary>
    public static Dictionary<string, object> DrawArc(double centerX, double centerY, double radius, double startAngleDeg, double endAngleDeg, string layer)
    {
        var layerPart = string.IsNullOrWhiteSpace(layer) ? "默认" : layer;
        StatusManager.Instance.SetStatus("绘制圆弧", 10, $"处理中：绘制圆弧（中心: {centerX:F2},{centerY:F2}；半径: {radius:F2}；角度: {startAngleDeg:F2}→{endAngleDeg:F2}；图层: {layerPart}）");
        try
        {
            var result = WithModel((tr, db, model) => DrawArcCore(tr, model, centerX, centerY, radius, startAngleDeg, endAngleDeg, layer));
            StatusManager.Instance.SetStatus("绘制圆弧", 100, $"完成：圆弧已写入模型空间（entity_id={result["entity_id"]}）。");
            return result;
        }
        catch (Exception ex)
        {
            StatusManager.Instance.SetStatus("绘制圆弧", 100, $"失败：{ex.Message}");
            throw;
        }
    }

    internal static Dictionary<string, object> DrawArcCore(Transaction tr, BlockTableRecord model, double centerX, double centerY, double radius, double startAngleDeg, double endAngleDeg, string layer)
    {
        // MCP 收角度，Arc 收弧度，终止角小于起始角时补一整圈：换算放在核心里，两条链同一份
        var startRad = startAngleDeg * Math.PI / 180.0;
        var endRad = endAngleDeg * Math.PI / 180.0;
        if (endRad < startRad)
        {
            endRad += Math.PI * 2.0;
        }
        var a = new Arc(new Point3d(centerX, centerY, 0.0), radius, startRad, endRad);
        if (!string.IsNullOrWhiteSpace(layer))
        {
            a.Layer = layer;
        }
        model.AppendEntity(a);
        tr.AddNewlyCreatedDBObject(a, true);
        return JsonUtil.Obj(
            "ok",
            true,
            "entity_id",
            EntityId(a),
            "entity",
            JsonUtil.Obj("type", "ARC", "layer", a.Layer, "radius", radius, "start_angle_deg", startAngleDeg, "end_angle_deg", endAngleDeg)
        );
    }

    /// <summary>
    /// 执行DrawRectangle相关逻辑。
    /// </summary>
    public static Dictionary<string, object> DrawRectangle(double x, double y, double width, double height, double rotationDeg, string layer)
    {
        var layerPart = string.IsNullOrWhiteSpace(layer) ? "默认" : layer;
        StatusManager.Instance.SetStatus("绘制矩形", 10, $"处理中：绘制矩形（基点: {x:F2},{y:F2}；宽: {width:F2}；高: {height:F2}；旋转: {rotationDeg:F2}；图层: {layerPart}）");
        try
        {
            var result = WithModel((tr, db, model) => DrawRectangleCore(tr, model, x, y, width, height, rotationDeg, layer));
            StatusManager.Instance.SetStatus("绘制矩形", 100, $"完成：矩形已写入模型空间（entity_id={result["entity_id"]}）。");
            return result;
        }
        catch (Exception ex)
        {
            StatusManager.Instance.SetStatus("绘制矩形", 100, $"失败：{ex.Message}");
            throw;
        }
    }

    internal static Dictionary<string, object> DrawRectangleCore(Transaction tr, BlockTableRecord model, double x, double y, double width, double height, double rotationDeg, string layer)
    {
        var pl = new Polyline();
        pl.AddVertexAt(0, new Point2d(x, y), 0.0, 0.0, 0.0);
        pl.AddVertexAt(1, new Point2d(x + width, y), 0.0, 0.0, 0.0);
        pl.AddVertexAt(2, new Point2d(x + width, y + height), 0.0, 0.0, 0.0);
        pl.AddVertexAt(3, new Point2d(x, y + height), 0.0, 0.0, 0.0);
        pl.Closed = true;
        if (Math.Abs(rotationDeg) > 0.0000001)
        {
            var rad = rotationDeg * Math.PI / 180.0;
            var m = Matrix3d.Rotation(rad, Vector3d.ZAxis, new Point3d(x, y, 0.0));
            pl.TransformBy(m);
        }
        if (!string.IsNullOrWhiteSpace(layer))
        {
            pl.Layer = layer;
        }
        model.AppendEntity(pl);
        tr.AddNewlyCreatedDBObject(pl, true);
        return JsonUtil.Obj(
            "ok",
            true,
            "entity_id",
            EntityId(pl),
            "entity",
            JsonUtil.Obj("type", "LWPOLYLINE", "kind", "rectangle", "layer", pl.Layer, "width", width, "height", height, "rotation_deg", rotationDeg, "closed", true)
        );
    }

    /// <summary>
    /// 执行DrawPolyline相关逻辑。
    /// </summary>
    public static Dictionary<string, object> DrawPolyline(List<Point2d> points, List<double> bulges, bool closed, string layer)
    {
        var layerPart = string.IsNullOrWhiteSpace(layer) ? "默认" : layer;
        StatusManager.Instance.SetStatus("绘制多段线", 10, $"处理中：绘制多段线（顶点: {(points == null ? 0 : points.Count)}；闭合: {(closed ? "是" : "否")}；图层: {layerPart}）");
        try
        {
            var result = WithModel((tr, db, model) => DrawPolylineCore(tr, model, points, bulges, closed, layer));
            StatusManager.Instance.SetStatus("绘制多段线", 100, $"完成：多段线已写入模型空间（entity_id={result["entity_id"]}）。");
            return result;
        }
        catch (Exception ex)
        {
            StatusManager.Instance.SetStatus("绘制多段线", 100, $"失败：{ex.Message}");
            throw;
        }
    }

    internal static Dictionary<string, object> DrawPolylineCore(Transaction tr, BlockTableRecord model, List<Point2d> points, List<double> bulges, bool closed, string layer)
    {
        // 校验留在核心里：单条调用与批量下发都要拦得住，不能只拦一条路
        if (points == null || points.Count < 2)
        {
            throw new ArgumentException("points must have at least 2 vertices");
        }
        if (bulges != null && bulges.Count != points.Count)
        {
            throw new ArgumentException("bulges length mismatch");
        }

        var pl = new Polyline();
        for (var i = 0; i < points.Count; i++)
        {
            var bulge = bulges != null ? bulges[i] : 0.0;
            pl.AddVertexAt(i, points[i], bulge, 0.0, 0.0);
        }
        pl.Closed = closed;
        if (!string.IsNullOrWhiteSpace(layer))
        {
            pl.Layer = layer;
        }
        model.AppendEntity(pl);
        tr.AddNewlyCreatedDBObject(pl, true);
        return JsonUtil.Obj(
            "ok",
            true,
            "entity_id",
            EntityId(pl),
            "entity",
            JsonUtil.Obj("type", "LWPOLYLINE", "layer", pl.Layer, "vertex_count", points.Count, "closed", closed)
        );
    }
}
}
