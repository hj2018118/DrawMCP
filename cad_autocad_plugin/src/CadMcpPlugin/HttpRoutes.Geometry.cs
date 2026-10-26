using System;
using System.Collections.Generic;
using System.Net;
using System.Threading.Tasks;
using Autodesk.AutoCAD.Geometry;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed partial class HttpServer
{
    private async Task<bool> TryHandleGeometry(HttpListenerContext ctx, string method, string path)
    {
        if (!(method == "POST" && string.Equals(path, "/geometry/draw", StringComparison.OrdinalIgnoreCase)))
        {
            return false;
        }

        var body = JsonUtil.ReadObject(ctx.Request.InputStream);
        var kind = body.ContainsKey("kind") ? Convert.ToString(body["kind"]) : null;
        if (string.Equals(kind, "line", StringComparison.OrdinalIgnoreCase))
        {
            var x1 = Convert.ToDouble(body["x1"]);
            var y1 = Convert.ToDouble(body["y1"]);
            var x2 = Convert.ToDouble(body["x2"]);
            var y2 = Convert.ToDouble(body["y2"]);
            var layer = body.ContainsKey("layer") ? Convert.ToString(body["layer"]) : null;
            var data = await WorkQueue.Enqueue(() => CadOps.DrawLine(x1, y1, x2, y2, layer)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }
        if (string.Equals(kind, "polyline", StringComparison.OrdinalIgnoreCase))
        {
            var layer = body.ContainsKey("layer") ? Convert.ToString(body["layer"]) : null;
            var closed = body.ContainsKey("closed") ? Convert.ToBoolean(body["closed"]) : false;
            if (!body.ContainsKey("points"))
            {
                await WriteJson(ctx, 400, JsonUtil.Obj("ok", false, "error", "points required")).ConfigureAwait(false);
                return true;
            }
            var raw = body["points"] as object[];
            if (raw == null || raw.Length < 2)
            {
                await WriteJson(ctx, 400, JsonUtil.Obj("ok", false, "error", "points must have at least 2 vertices")).ConfigureAwait(false);
                return true;
            }
            var pts = new List<Point2d>();
            var bulges = new List<double>();
            foreach (var item in raw)
            {
                var arr = item as object[];
                if (arr == null || arr.Length < 2)
                {
                    await WriteJson(ctx, 400, JsonUtil.Obj("ok", false, "error", "each point must be [x,y]")).ConfigureAwait(false);
                    return true;
                }
                pts.Add(new Point2d(Convert.ToDouble(arr[0]), Convert.ToDouble(arr[1])));
                bulges.Add(arr.Length >= 3 ? Convert.ToDouble(arr[2]) : 0.0);
            }
            var data = await WorkQueue.Enqueue(() => CadOps.DrawPolyline(pts, bulges, closed, layer)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }
        if (string.Equals(kind, "circle", StringComparison.OrdinalIgnoreCase))
        {
            var centerX = Convert.ToDouble(body["center_x"]);
            var centerY = Convert.ToDouble(body["center_y"]);
            var radius = Convert.ToDouble(body["radius"]);
            var layer = body.ContainsKey("layer") ? Convert.ToString(body["layer"]) : null;
            var data = await WorkQueue.Enqueue(() => CadOps.DrawCircle(centerX, centerY, radius, layer)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }
        if (string.Equals(kind, "rectangle", StringComparison.OrdinalIgnoreCase))
        {
            var x = Convert.ToDouble(body["x"]);
            var y = Convert.ToDouble(body["y"]);
            var width = Convert.ToDouble(body["width"]);
            var height = Convert.ToDouble(body["height"]);
            var rotationDeg = body.ContainsKey("rotation_deg") ? Convert.ToDouble(body["rotation_deg"]) : 0.0;
            var layer = body.ContainsKey("layer") ? Convert.ToString(body["layer"]) : null;
            var data = await WorkQueue.Enqueue(() => CadOps.DrawRectangle(x, y, width, height, rotationDeg, layer)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }
        if (string.Equals(kind, "arc", StringComparison.OrdinalIgnoreCase))
        {
            var centerX = Convert.ToDouble(body["center_x"]);
            var centerY = Convert.ToDouble(body["center_y"]);
            var radius = Convert.ToDouble(body["radius"]);
            var startAngleDeg = Convert.ToDouble(body["start_angle_deg"]);
            var endAngleDeg = Convert.ToDouble(body["end_angle_deg"]);
            var layer = body.ContainsKey("layer") ? Convert.ToString(body["layer"]) : null;
            var data = await WorkQueue.Enqueue(() => CadOps.DrawArc(centerX, centerY, radius, startAngleDeg, endAngleDeg, layer)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }
        if (string.Equals(kind, "dimension", StringComparison.OrdinalIgnoreCase))
        {
            var x1 = Convert.ToDouble(body["x1"]);
            var y1 = Convert.ToDouble(body["y1"]);
            var x2 = Convert.ToDouble(body["x2"]);
            var y2 = Convert.ToDouble(body["y2"]);
            var offset = Convert.ToDouble(body["offset"]);
            var mode = body.ContainsKey("mode") ? Convert.ToString(body["mode"]) : null;
            double? textHeight = null;
            if (body.ContainsKey("text_height") && body["text_height"] != null)
            {
                textHeight = Convert.ToDouble(body["text_height"]);
            }
            var layer = body.ContainsKey("layer") ? Convert.ToString(body["layer"]) : null;
            var data = await WorkQueue.Enqueue(() => CadOps.AddDimension(x1, y1, x2, y2, offset, mode, textHeight, layer)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }
        if (string.Equals(kind, "text", StringComparison.OrdinalIgnoreCase))
        {
            // 锚到对象中心时桥端不传 x/y：老插件按 body["x"] 直取会抛 KeyNotFound，
            // 于是「插件没更新」会当场报错，而不是悄悄把文字画在原点
            var x = body.ContainsKey("x") ? Convert.ToDouble(body["x"]) : 0.0;
            var y = body.ContainsKey("y") ? Convert.ToDouble(body["y"]) : 0.0;
            var text = Convert.ToString(body["text"]) ?? "";
            var height = Convert.ToDouble(body["height"]);
            var rotationDeg = body.ContainsKey("rotation_deg") ? Convert.ToDouble(body["rotation_deg"]) : 0.0;
            var layer = body.ContainsKey("layer") ? Convert.ToString(body["layer"]) : null;
            var style = body.ContainsKey("style") ? Convert.ToString(body["style"]) : null;
            var align = body.ContainsKey("align") ? Convert.ToString(body["align"]) : null;
            var onEntityId = body.ContainsKey("on_entity_id") ? Convert.ToString(body["on_entity_id"]) : null;
            var data = await WorkQueue.Enqueue(() => CadOps.AddText(x, y, text, height, rotationDeg, layer, style, align, onEntityId)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        await WriteJson(ctx, 400, JsonUtil.Obj("ok", false, "error", "unsupported kind")).ConfigureAwait(false);
        return true;
    }
}
}
