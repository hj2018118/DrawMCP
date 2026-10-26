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
    /// 执行Batch相关逻辑。
    /// </summary>
    public static Dictionary<string, object> Batch(bool atomic, object opsObj)
    {
        var opsArr = opsObj as object[];
        if (opsArr == null || opsArr.Length == 0)
        {
            return JsonUtil.Obj("ok", false, "error", "ops required");
        }

        if (atomic)
        {
            return BatchAtomic(opsArr);
        }
        return BatchNonAtomic(opsArr);
    }

    private static Dictionary<string, object> BatchNonAtomic(object[] opsArr)
    {
        var results = new List<Dictionary<string, object>>();
        var allOk = true;
        for (var i = 0; i < opsArr.Length; i++)
        {
            // 主线程预算见底就主动停手：跑完几百步才发现桥端早已超时，等于把 CAD 独占着干没人等的活
            if (WorkQueue.OutOfBudget())
            {
                return JsonUtil.Obj(
                    "ok", false, "error", "batch_deadline",
                    "data", JsonUtil.Obj(
                        "atomic", false,
                        "results", results,
                        "executed", results.Count,
                        "remaining", opsArr.Length - i,
                        "note", "CAD 主线程这一次的时间预算用完了，剩下的步骤没有执行；"
                                + "已执行的那部分保留。请用更小的 chunk_size 把剩下的重发"));
            }
            var it = opsArr[i] as Dictionary<string, object>;
            if (it == null)
            {
                allOk = false;
                results.Add(JsonUtil.Obj("ok", false, "index", i, "error", "invalid op"));
                continue;
            }
            var tool = it.ContainsKey("tool") ? Convert.ToString(it["tool"]) : null;
            var args = it.ContainsKey("arguments") ? it["arguments"] as Dictionary<string, object> : null;
            if (string.IsNullOrWhiteSpace(tool) || args == null)
            {
                allOk = false;
                results.Add(JsonUtil.Obj("ok", false, "index", i, "tool", tool, "error", "tool/arguments required"));
                continue;
            }
            try
            {
                var r = ExecuteNonAtomic(tool, args);
                var ok = r.ContainsKey("ok") && r["ok"] is bool b && b;
                if (!ok)
                {
                    allOk = false;
                }
                results.Add(JsonUtil.Obj("ok", ok, "index", i, "tool", tool, "data", r));
            }
            catch (Exception ex)
            {
                allOk = false;
                results.Add(JsonUtil.Obj("ok", false, "index", i, "tool", tool, "error", ex.Message));
            }
        }
        return JsonUtil.Obj("ok", allOk, "data", JsonUtil.Obj("atomic", false, "results", results));
    }

    private static Dictionary<string, object> ExecuteNonAtomic(string tool, Dictionary<string, object> args)
    {
        var t = tool.Trim();
        if (string.Equals(t, "cad.draw_line", StringComparison.OrdinalIgnoreCase))
        {
            return DrawLine(Convert.ToDouble(args["x1"]), Convert.ToDouble(args["y1"]), Convert.ToDouble(args["x2"]), Convert.ToDouble(args["y2"]), args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null);
        }
        if (string.Equals(t, "cad.draw_circle", StringComparison.OrdinalIgnoreCase))
        {
            return DrawCircle(Convert.ToDouble(args["center_x"]), Convert.ToDouble(args["center_y"]), Convert.ToDouble(args["radius"]), args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null);
        }
        if (string.Equals(t, "cad.draw_arc", StringComparison.OrdinalIgnoreCase))
        {
            return DrawArc(
                Convert.ToDouble(args["center_x"]),
                Convert.ToDouble(args["center_y"]),
                Convert.ToDouble(args["radius"]),
                Convert.ToDouble(args["start_angle_deg"]),
                Convert.ToDouble(args["end_angle_deg"]),
                args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null
            );
        }
        if (string.Equals(t, "cad.draw_rectangle", StringComparison.OrdinalIgnoreCase))
        {
            return DrawRectangle(
                Convert.ToDouble(args["x"]),
                Convert.ToDouble(args["y"]),
                Convert.ToDouble(args["width"]),
                Convert.ToDouble(args["height"]),
                args.ContainsKey("rotation_deg") ? Convert.ToDouble(args["rotation_deg"]) : 0.0,
                args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null
            );
        }
        if (string.Equals(t, "cad.draw_polyline", StringComparison.OrdinalIgnoreCase))
        {
            var pts = args.ContainsKey("points") ? args["points"] as object[] : null;
            var closed = args.ContainsKey("closed") ? Convert.ToBoolean(args["closed"]) : false;
            var layer = args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null;
            if (pts == null || pts.Length < 2)
            {
                return JsonUtil.Obj("ok", false, "error", "points required");
            }
            var points = new List<Point2d>();
            var bulges = new List<double>();
            for (var i = 0; i < pts.Length; i++)
            {
                var p = pts[i] as object[];
                if (p == null || p.Length < 2)
                {
                    return JsonUtil.Obj("ok", false, "error", "invalid point");
                }
                points.Add(new Point2d(Convert.ToDouble(p[0]), Convert.ToDouble(p[1])));
                bulges.Add(p.Length >= 3 ? Convert.ToDouble(p[2]) : 0.0);
            }
            return DrawPolyline(points, bulges, closed, layer);
        }
        if (string.Equals(t, "cad.add_text", StringComparison.OrdinalIgnoreCase))
        {
            return AddText(
                // 锚到对象中心时这两项可以缺席（中心由核心按句柄算），缺席按 0 占位
                args.ContainsKey("x") ? Convert.ToDouble(args["x"]) : 0.0,
                args.ContainsKey("y") ? Convert.ToDouble(args["y"]) : 0.0,
                Convert.ToString(args["text"]),
                Convert.ToDouble(args["height"]),
                args.ContainsKey("rotation_deg") ? Convert.ToDouble(args["rotation_deg"]) : 0.0,
                args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null,
                args.ContainsKey("style") ? Convert.ToString(args["style"]) : null,
                args.ContainsKey("align") ? Convert.ToString(args["align"]) : null,
                args.ContainsKey("on_entity_id") ? Convert.ToString(args["on_entity_id"]) : null
            );
        }
        if (string.Equals(t, "cad.add_dimension", StringComparison.OrdinalIgnoreCase))
        {
            double? textHeight = null;
            if (args.ContainsKey("text_height") && args["text_height"] != null)
            {
                textHeight = Convert.ToDouble(args["text_height"]);
            }
            return AddDimension(
                Convert.ToDouble(args["x1"]),
                Convert.ToDouble(args["y1"]),
                Convert.ToDouble(args["x2"]),
                Convert.ToDouble(args["y2"]),
                Convert.ToDouble(args["offset"]),
                args.ContainsKey("mode") ? Convert.ToString(args["mode"]) : "aligned",
                textHeight,
                args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null
            );
        }
        if (string.Equals(t, "cad.delete_entity", StringComparison.OrdinalIgnoreCase))
        {
            return DeleteEntity(Convert.ToString(args["entity_id"]));
        }
        if (string.Equals(t, "cad.move_entity", StringComparison.OrdinalIgnoreCase))
        {
            return MoveEntity(Convert.ToString(args["entity_id"]), Convert.ToDouble(args["dx"]), Convert.ToDouble(args["dy"]));
        }
        if (string.Equals(t, "cad.rotate_entity", StringComparison.OrdinalIgnoreCase))
        {
            return RotateEntity(Convert.ToString(args["entity_id"]), Convert.ToDouble(args["base_x"]), Convert.ToDouble(args["base_y"]), Convert.ToDouble(args["angle_deg"]));
        }
        if (string.Equals(t, "cad.copy_entity", StringComparison.OrdinalIgnoreCase))
        {
            return CopyEntity(Convert.ToString(args["entity_id"]), Convert.ToDouble(args["dx"]), Convert.ToDouble(args["dy"]));
        }
        if (string.Equals(t, "cad.set_entity_layer", StringComparison.OrdinalIgnoreCase))
        {
            return SetEntityLayer(Convert.ToString(args["entity_id"]), Convert.ToString(args["layer"]));
        }
        if (string.Equals(t, "cad.create_layer", StringComparison.OrdinalIgnoreCase))
        {
            int? colorAci = null;
            if (args.ContainsKey("color_aci") && args["color_aci"] != null)
            {
                colorAci = Convert.ToInt32(args["color_aci"]);
            }
            var linetype = args.ContainsKey("linetype") ? Convert.ToString(args["linetype"]) : null;
            return CreateLayer(Convert.ToString(args["name"]), colorAci, linetype);
        }
        if (string.Equals(t, "cad.set_current_layer", StringComparison.OrdinalIgnoreCase))
        {
            return SetCurrentLayer(Convert.ToString(args["name"]));
        }
        if (string.Equals(t, "cad.set_layer_props", StringComparison.OrdinalIgnoreCase))
        {
            int? propColorAci = null;
            if (args.ContainsKey("color_aci") && args["color_aci"] != null)
            {
                propColorAci = Convert.ToInt32(args["color_aci"]);
            }
            return SetLayerProps(Convert.ToString(args["name"]), propColorAci,
                args.ContainsKey("linetype") ? Convert.ToString(args["linetype"]) : null);
        }
        if (string.Equals(t, "cad.hatch", StringComparison.OrdinalIgnoreCase))
        {
            int? hatchColorAci = null;
            if (args.ContainsKey("color_aci") && args["color_aci"] != null)
            {
                hatchColorAci = Convert.ToInt32(args["color_aci"]);
            }
            return Hatch(
                Convert.ToString(args["boundary_entity_id"]),
                Convert.ToString(args["pattern"]),
                args.ContainsKey("scale") ? Convert.ToDouble(args["scale"]) : 1.0,
                args.ContainsKey("angle_deg") ? Convert.ToDouble(args["angle_deg"]) : 0.0,
                hatchColorAci,
                args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null
            );
        }
        if (string.Equals(t, "cad.fillet_lines", StringComparison.OrdinalIgnoreCase))
        {
            return FilletLines(
                Convert.ToString(args["line1_entity_id"]),
                Convert.ToString(args["line2_entity_id"]),
                Convert.ToDouble(args["radius"]),
                !args.ContainsKey("trim") || Convert.ToBoolean(args["trim"])
            );
        }
        if (string.Equals(t, "cad.chamfer_lines", StringComparison.OrdinalIgnoreCase))
        {
            return ChamferLines(
                Convert.ToString(args["line1_entity_id"]),
                Convert.ToString(args["line2_entity_id"]),
                Convert.ToDouble(args["d1"]),
                Convert.ToDouble(args["d2"]),
                !args.ContainsKey("trim") || Convert.ToBoolean(args["trim"])
            );
        }
        if (string.Equals(t, "cad.insert_block", StringComparison.OrdinalIgnoreCase))
        {
            return InsertBlock(
                Convert.ToString(args["block_name"]),
                Convert.ToDouble(args["x"]),
                Convert.ToDouble(args["y"]),
                args.ContainsKey("scale") ? Convert.ToDouble(args["scale"]) : 1.0,
                args.ContainsKey("rotation_deg") ? Convert.ToDouble(args["rotation_deg"]) : 0.0,
                args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null
            );
        }
        if (string.Equals(t, "cad.create_block", StringComparison.OrdinalIgnoreCase))
        {
            var idsArr = args.ContainsKey("entity_ids") ? args["entity_ids"] as object[] : null;
            if (idsArr == null || idsArr.Length == 0)
            {
                return JsonUtil.Obj("ok", false, "error", "entity_ids required");
            }
            var ids = new List<string>();
            for (var i = 0; i < idsArr.Length; i++)
            {
                ids.Add(Convert.ToString(idsArr[i]));
            }
            return CreateBlock(
                Convert.ToString(args["block_name"]),
                Convert.ToDouble(args["base_x"]),
                Convert.ToDouble(args["base_y"]),
                ids,
                args.ContainsKey("erase_source") && Convert.ToBoolean(args["erase_source"])
            );
        }
        if (string.Equals(t, "cad.set_current_layout", StringComparison.OrdinalIgnoreCase))
        {
            return SetCurrentLayout(Convert.ToString(args["name"]));
        }
        if (string.Equals(t, "cad.zoom_extents", StringComparison.OrdinalIgnoreCase))
        {
            return ZoomExtents();
        }
        return JsonUtil.Obj("ok", false, "error", "unsupported tool", "tool", tool);
    }

    private static Dictionary<string, object> BatchAtomic(object[] opsArr)
    {
        var doc = RequireActiveDocument();
        var results = new List<Dictionary<string, object>>();
        using (doc.LockDocument())
        {
            var db = doc.Database;
            using var tr = db.TransactionManager.StartTransaction();
            var model = OpenModelSpace(tr, db, OpenMode.ForWrite);

            for (var i = 0; i < opsArr.Length; i++)
            {
                // 原子批遇到预算见底：不提交直接返回，事务随 using 释放整批回滚。
                // 宁可一步都不落图，也不能留下"跑了一半的原子批"——那比失败更糟
                if (WorkQueue.OutOfBudget())
                {
                    return JsonUtil.Obj(
                        "ok", false, "error", "batch_deadline",
                        "data", JsonUtil.Obj(
                            "atomic", true,
                            "results", results,
                            "executed", 0,
                            "remaining", opsArr.Length,
                            "note", "CAD 主线程这一次的时间预算用完了；原子批已整批回滚，图上一个都没改。"
                                    + "请用更小的 chunk_size 重发"));
                }
                var it = opsArr[i] as Dictionary<string, object>;
                if (it == null)
                {
                    return JsonUtil.Obj("ok", false, "error", "invalid op", "failed_index", i);
                }
                var tool = it.ContainsKey("tool") ? Convert.ToString(it["tool"]) : null;
                var args = it.ContainsKey("arguments") ? it["arguments"] as Dictionary<string, object> : null;
                if (string.IsNullOrWhiteSpace(tool) || args == null)
                {
                    return JsonUtil.Obj("ok", false, "error", "tool/arguments required", "failed_index", i);
                }

                try
                {
                    var data = ExecuteAtomic(tr, db, model, tool, args);
                    // 核心现在用 ok:false 报「这一步没成」而不是抛异常。不认这个字段就会把失败
                    // 记成成功、并且照样 Commit——那 atomic 就只剩名字了。不提交直接 return，
                    // using 的事务随作用域释放回滚，与 catch 分支同一条路。
                    if (data != null && data.ContainsKey("ok") && data["ok"] is bool stepOk && !stepOk)
                    {
                        return JsonUtil.Obj(
                            "ok",
                            false,
                            "error",
                            data.ContainsKey("error") ? Convert.ToString(data["error"]) : "step failed",
                            "failed_index",
                            i,
                            "data",
                            AtomicAborted(results)
                        );
                    }
                    results.Add(JsonUtil.Obj("ok", true, "index", i, "tool", tool, "data", data));
                }
                catch (Exception ex)
                {
                    return JsonUtil.Obj(
                        "ok",
                        false,
                        "error",
                        ex.Message,
                        "failed_index",
                        i,
                        "data",
                        AtomicAborted(results)
                    );
                }
            }

            tr.Commit();
            return JsonUtil.Obj("ok", true, "data", JsonUtil.Obj("atomic", true, "results", results));
        }
    }

    /// <summary>
    /// 原子批中途放弃时的回体：前面那些步骤虽然各自报过 entity_id，事务一回滚它们就不存在了。
    /// 不标这一层，调用方会拿这些作废句柄去改"刚画好的那几个"——实测接口报成功、图里查无此实体。
    /// </summary>
    private static Dictionary<string, object> AtomicAborted(List<Dictionary<string, object>> results)
    {
        return JsonUtil.Obj(
            "atomic", true,
            "rolled_back", true,
            "voided_steps", results.Count,
            "results", results,
            "note", "整批已回滚：上面列出的 entity_id 全部作废，图里没有这些实体，别拿它们继续操作");
    }

    private static Dictionary<string, object> ExecuteAtomic(Transaction tr, Database db, BlockTableRecord model, string tool, Dictionary<string, object> args)
    {
        var t = tool.Trim();
        // 每个 cad.* 都直接委托到 CadOps.<模块>.cs 里的 XxxCore——事务由外层 BatchAtomic 递进来，
        // 核心只干活不提交。取参与默认值与 ExecuteNonAtomic 同一工具一字不差，保证两条链同规则。
        if (string.Equals(t, "cad.draw_line", StringComparison.OrdinalIgnoreCase))
        {
            return DrawLineCore(tr, model, Convert.ToDouble(args["x1"]), Convert.ToDouble(args["y1"]), Convert.ToDouble(args["x2"]), Convert.ToDouble(args["y2"]), args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null);
        }
        if (string.Equals(t, "cad.draw_circle", StringComparison.OrdinalIgnoreCase))
        {
            return DrawCircleCore(tr, model, Convert.ToDouble(args["center_x"]), Convert.ToDouble(args["center_y"]), Convert.ToDouble(args["radius"]), args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null);
        }
        if (string.Equals(t, "cad.draw_arc", StringComparison.OrdinalIgnoreCase))
        {
            return DrawArcCore(
                tr,
                model,
                Convert.ToDouble(args["center_x"]),
                Convert.ToDouble(args["center_y"]),
                Convert.ToDouble(args["radius"]),
                Convert.ToDouble(args["start_angle_deg"]),
                Convert.ToDouble(args["end_angle_deg"]),
                args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null
            );
        }
        if (string.Equals(t, "cad.draw_rectangle", StringComparison.OrdinalIgnoreCase))
        {
            return DrawRectangleCore(
                tr,
                model,
                Convert.ToDouble(args["x"]),
                Convert.ToDouble(args["y"]),
                Convert.ToDouble(args["width"]),
                Convert.ToDouble(args["height"]),
                args.ContainsKey("rotation_deg") ? Convert.ToDouble(args["rotation_deg"]) : 0.0,
                args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null
            );
        }
        if (string.Equals(t, "cad.draw_polyline", StringComparison.OrdinalIgnoreCase))
        {
            var pts = args.ContainsKey("points") ? args["points"] as object[] : null;
            var closed = args.ContainsKey("closed") ? Convert.ToBoolean(args["closed"]) : false;
            var layer = args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null;
            if (pts == null || pts.Length < 2)
            {
                return JsonUtil.Obj("ok", false, "error", "points required");
            }
            var points = new List<Point2d>();
            var bulges = new List<double>();
            for (var i = 0; i < pts.Length; i++)
            {
                var p = pts[i] as object[];
                if (p == null || p.Length < 2)
                {
                    return JsonUtil.Obj("ok", false, "error", "invalid point");
                }
                points.Add(new Point2d(Convert.ToDouble(p[0]), Convert.ToDouble(p[1])));
                bulges.Add(p.Length >= 3 ? Convert.ToDouble(p[2]) : 0.0);
            }
            return DrawPolylineCore(tr, model, points, bulges, closed, layer);
        }
        if (string.Equals(t, "cad.add_text", StringComparison.OrdinalIgnoreCase))
        {
            return AddTextCore(
                tr,
                db,
                model,
                // 锚到对象中心时这两项可以缺席（中心由核心按句柄算），缺席按 0 占位
                args.ContainsKey("x") ? Convert.ToDouble(args["x"]) : 0.0,
                args.ContainsKey("y") ? Convert.ToDouble(args["y"]) : 0.0,
                Convert.ToString(args["text"]),
                Convert.ToDouble(args["height"]),
                args.ContainsKey("rotation_deg") ? Convert.ToDouble(args["rotation_deg"]) : 0.0,
                args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null,
                args.ContainsKey("style") ? Convert.ToString(args["style"]) : null,
                args.ContainsKey("align") ? Convert.ToString(args["align"]) : null,
                args.ContainsKey("on_entity_id") ? Convert.ToString(args["on_entity_id"]) : null
            );
        }
        if (string.Equals(t, "cad.add_dimension", StringComparison.OrdinalIgnoreCase))
        {
            double? textHeight = null;
            if (args.ContainsKey("text_height") && args["text_height"] != null)
            {
                textHeight = Convert.ToDouble(args["text_height"]);
            }
            return AddDimensionCore(
                tr,
                db,
                model,
                Convert.ToDouble(args["x1"]),
                Convert.ToDouble(args["y1"]),
                Convert.ToDouble(args["x2"]),
                Convert.ToDouble(args["y2"]),
                Convert.ToDouble(args["offset"]),
                args.ContainsKey("mode") ? Convert.ToString(args["mode"]) : "aligned",
                textHeight,
                args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null
            );
        }
        if (string.Equals(t, "cad.delete_entity", StringComparison.OrdinalIgnoreCase))
        {
            return DeleteEntityCore(tr, db, Convert.ToString(args["entity_id"]));
        }
        if (string.Equals(t, "cad.move_entity", StringComparison.OrdinalIgnoreCase))
        {
            return MoveEntityCore(tr, db, Convert.ToString(args["entity_id"]), Convert.ToDouble(args["dx"]), Convert.ToDouble(args["dy"]));
        }
        if (string.Equals(t, "cad.rotate_entity", StringComparison.OrdinalIgnoreCase))
        {
            return RotateEntityCore(tr, db, Convert.ToString(args["entity_id"]), Convert.ToDouble(args["base_x"]), Convert.ToDouble(args["base_y"]), Convert.ToDouble(args["angle_deg"]));
        }
        if (string.Equals(t, "cad.copy_entity", StringComparison.OrdinalIgnoreCase))
        {
            return CopyEntityCore(tr, db, model, Convert.ToString(args["entity_id"]), Convert.ToDouble(args["dx"]), Convert.ToDouble(args["dy"]));
        }
        if (string.Equals(t, "cad.set_entity_layer", StringComparison.OrdinalIgnoreCase))
        {
            return SetEntityLayerCore(tr, db, Convert.ToString(args["entity_id"]), Convert.ToString(args["layer"]));
        }
        if (string.Equals(t, "cad.create_layer", StringComparison.OrdinalIgnoreCase))
        {
            int? colorAci = null;
            if (args.ContainsKey("color_aci") && args["color_aci"] != null)
            {
                colorAci = Convert.ToInt32(args["color_aci"]);
            }
            var linetype = args.ContainsKey("linetype") ? Convert.ToString(args["linetype"]) : null;
            return CreateLayerCore(tr, db, Convert.ToString(args["name"]), colorAci, linetype);
        }
        if (string.Equals(t, "cad.set_current_layer", StringComparison.OrdinalIgnoreCase))
        {
            return SetCurrentLayerCore(tr, db, Convert.ToString(args["name"]));
        }
        if (string.Equals(t, "cad.set_layer_props", StringComparison.OrdinalIgnoreCase))
        {
            int? propColorAci = null;
            if (args.ContainsKey("color_aci") && args["color_aci"] != null)
            {
                propColorAci = Convert.ToInt32(args["color_aci"]);
            }
            return SetLayerPropsCore(tr, db, Convert.ToString(args["name"]), propColorAci,
                args.ContainsKey("linetype") ? Convert.ToString(args["linetype"]) : null);
        }
        if (string.Equals(t, "cad.hatch", StringComparison.OrdinalIgnoreCase))
        {
            int? hatchColorAci = null;
            if (args.ContainsKey("color_aci") && args["color_aci"] != null)
            {
                hatchColorAci = Convert.ToInt32(args["color_aci"]);
            }
            return HatchCore(
                tr,
                db,
                model,
                Convert.ToString(args["boundary_entity_id"]),
                Convert.ToString(args["pattern"]),
                args.ContainsKey("scale") ? Convert.ToDouble(args["scale"]) : 1.0,
                args.ContainsKey("angle_deg") ? Convert.ToDouble(args["angle_deg"]) : 0.0,
                hatchColorAci,
                args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null
            );
        }
        if (string.Equals(t, "cad.fillet_lines", StringComparison.OrdinalIgnoreCase))
        {
            return FilletLinesCore(
                tr,
                db,
                model,
                Convert.ToString(args["line1_entity_id"]),
                Convert.ToString(args["line2_entity_id"]),
                Convert.ToDouble(args["radius"]),
                !args.ContainsKey("trim") || Convert.ToBoolean(args["trim"])
            );
        }
        if (string.Equals(t, "cad.chamfer_lines", StringComparison.OrdinalIgnoreCase))
        {
            return ChamferLinesCore(
                tr,
                db,
                model,
                Convert.ToString(args["line1_entity_id"]),
                Convert.ToString(args["line2_entity_id"]),
                Convert.ToDouble(args["d1"]),
                Convert.ToDouble(args["d2"]),
                !args.ContainsKey("trim") || Convert.ToBoolean(args["trim"])
            );
        }
        if (string.Equals(t, "cad.insert_block", StringComparison.OrdinalIgnoreCase))
        {
            return InsertBlockCore(
                tr,
                db,
                model,
                Convert.ToString(args["block_name"]),
                Convert.ToDouble(args["x"]),
                Convert.ToDouble(args["y"]),
                args.ContainsKey("scale") ? Convert.ToDouble(args["scale"]) : 1.0,
                args.ContainsKey("rotation_deg") ? Convert.ToDouble(args["rotation_deg"]) : 0.0,
                args.ContainsKey("layer") ? Convert.ToString(args["layer"]) : null
            );
        }
        if (string.Equals(t, "cad.create_block", StringComparison.OrdinalIgnoreCase))
        {
            var idsArr = args.ContainsKey("entity_ids") ? args["entity_ids"] as object[] : null;
            if (idsArr == null || idsArr.Length == 0)
            {
                return JsonUtil.Obj("ok", false, "error", "entity_ids required");
            }
            var ids = new List<string>();
            for (var i = 0; i < idsArr.Length; i++)
            {
                ids.Add(Convert.ToString(idsArr[i]));
            }
            return CreateBlockCore(
                tr,
                db,
                Convert.ToString(args["block_name"]),
                Convert.ToDouble(args["base_x"]),
                Convert.ToDouble(args["base_y"]),
                ids,
                args.ContainsKey("erase_source") && Convert.ToBoolean(args["erase_source"])
            );
        }
        throw new InvalidOperationException("unsupported tool: " + tool);
    }
}
}

