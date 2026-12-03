using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.Colors;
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
    private static bool TryGetObjectIdFromHandle(Database db, string handleStr, out ObjectId objectId, out string error)
    {
        objectId = ObjectId.Null;
        error = null;
        if (db == null)
        {
            error = "No database";
            return false;
        }
        if (string.IsNullOrWhiteSpace(handleStr))
        {
            error = "entity_id required";
            return false;
        }
        try
        {
            var hValue = long.Parse(handleStr, NumberStyles.HexNumber, CultureInfo.InvariantCulture);
            var handle = new Handle(hValue);
            objectId = db.GetObjectId(false, handle, 0);
            if (objectId == ObjectId.Null)
            {
                error = "entity not found";
                return false;
            }
            return true;
        }
        catch (FormatException)
        {
            // 原来这里直接把 .NET 的中文异常消息（"输入字符串的格式不正确。"）当业务错误抛给模型，
            // 谁都推不出"是句柄不存在/写错了"
            error = "entity_id 不是合法的十六进制句柄：" + handleStr;
            return false;
        }
        catch (Exception ex)
        {
            error = "handle lookup failed: " + ex.Message;
            return false;
        }
    }

    private static string EntityId(Entity ent)
    {
        return ent != null ? ent.Handle.ToString() : null;
    }

    /// <summary>
    /// ACI → Color。0/256 是 ByBlock/ByLayer 的语义，不能当普通颜色号塞进 ByAci
    /// （实测会被静默涂成颜色 7，而工具照样返回 ok:true）。applied 回的是**实际生效**的写法。
    /// </summary>
    private static Color AciToColor(int colorAci, out string applied)
    {
        if (colorAci == 0)
        {
            applied = "ByBlock";
            return Color.FromColorIndex(ColorMethod.ByBlock, 0);
        }
        if (colorAci == 256)
        {
            applied = "ByLayer";
            return Color.FromColorIndex(ColorMethod.ByLayer, 256);
        }
        applied = colorAci.ToString();
        return Color.FromColorIndex(ColorMethod.ByAci, (short)colorAci);
    }

    /// <summary>
    /// 取线型 id：表里没有就试着从标准线型文件加载，仍拿不到就返回 Null（**不算失败**）。
    /// </summary>
    /// <remarks>
    /// 新图纸的线型表里默认只有 ByBlock/ByLayer/Continuous，CENTER/DASHDOT 这类标准线型躺在
    /// acadiso.lin 里但没被加载。以前这里判 "linetype not found" 让 create_layer 直接拒建这一层，
    /// 而骨架的 create_layer 是 on_error:continue —— 于是层没建出来，11 步之后 draw_line 才在
    /// 缺失图层上炸成 eKeyNotFound，报错的地方和真正的原因隔了十一步。
    /// 线型是观感问题，缺层是结构问题：层必须照样建出来，线型拿不到就退回 ByLayer 并回显出来。
    /// </remarks>
    private static ObjectId ResolveLinetypeId(Transaction tr, Database db, string linetypeName)
    {
        if (string.IsNullOrWhiteSpace(linetypeName))
        {
            return ObjectId.Null;
        }
        var lt = (LinetypeTable)tr.GetObject(db.LinetypeTableId, OpenMode.ForRead);
        if (lt.Has(linetypeName))
        {
            return lt[linetypeName];
        }
        // 加载失败（文件找不到、线型名不在文件里、当前事务不允许）一律按"没有这个线型"处理，
        // 不把建层一起拖下水
        try
        {
            var linFile = HostApplicationServices.Current.FindFile("acadiso.lin", db, FindFileHint.Default);
            if (string.IsNullOrEmpty(linFile))
            {
                linFile = HostApplicationServices.Current.FindFile("acad.lin", db, FindFileHint.Default);
            }
            if (!string.IsNullOrEmpty(linFile))
            {
                db.LoadLineTypeFile(linetypeName, linFile);
                var again = (LinetypeTable)tr.GetObject(db.LinetypeTableId, OpenMode.ForRead);
                if (again.Has(linetypeName))
                {
                    return again[linetypeName];
                }
            }
        }
        catch (System.Exception)
        {
            return ObjectId.Null;
        }
        return ObjectId.Null;
    }

    /// <summary>
    /// 把请求的线型挂到层上，并算出「实际用了哪条线型 / 是不是被替换了」两个回显字段。
    /// </summary>
    private static void ApplyLinetypeToLayer(Transaction tr, Database db, LayerTableRecord ltr, string requested, out string applied, out bool substituted)
    {
        applied = "";
        substituted = false;
        if (string.IsNullOrWhiteSpace(requested))
        {
            return;
        }
        var id = ResolveLinetypeId(tr, db, requested);
        if (id != ObjectId.Null)
        {
            ltr.LinetypeObjectId = id;
            applied = requested;
            return;
        }
        applied = "ByLayer";
        substituted = true;
    }

    private static Document RequireActiveDocument()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null)
        {
            throw new InvalidOperationException("No active document");
        }
        return doc;
    }

    private static BlockTableRecord OpenModelSpace(Transaction tr, Database db, OpenMode mode)
    {
        var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
        return (BlockTableRecord)tr.GetObject(bt[BlockTableRecord.ModelSpace], mode);
    }

    private static string GetPluginVersion()
    {
        var asm = typeof(CadOps).Assembly;
        // .NET 4.0 没有 Assembly.GetCustomAttribute<T>() 扩展方法，只能走老的 GetCustomAttributes
        var attrs = asm.GetCustomAttributes(typeof(AssemblyInformationalVersionAttribute), false);
        var info = attrs.Length > 0 ? ((AssemblyInformationalVersionAttribute)attrs[0]).InformationalVersion : null;
        if (!string.IsNullOrWhiteSpace(info))
        {
            return info;
        }
        return asm.GetName().Version?.ToString() ?? "unknown";
    }

    /// <summary>
    /// 执行Health相关逻辑。
    /// </summary>
    public static Dictionary<string, object> Health()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        var docName = doc != null ? doc.Name : null;
        var result = JsonUtil.Obj(
            "ok", true,
            "plugin", "CadMcpPlugin",
            "version", GetPluginVersion(),
            "active_document", docName,
            "queue_len", WorkQueue.Count,
            // 白名单根目录必须可被发现：403 只说"不允许"而不说允许到哪，
            // 调用方没有任何办法自己改对，只能回头问用户
            "export_whitelist_dir", PluginConfig.Load().ExportWhitelistDir
        );
        // 能力表读 DLL 同目录的 capabilities.json。没有这份文件就干脆不带 capabilities 字段，
        // 服务端会当成「不过滤」；凭空报一份没在真机上验过的清单比不报更坏。
        var caps = PluginConfig.Load().Capabilities;
        if (caps.Count > 0)
        {
            result["capabilities"] = caps;
        }
        return result;
    }

    /// <summary>
    /// 执行ListDocuments相关逻辑。
    /// </summary>
    /// <summary>
    /// 强制刷新当前文档的显示。由 WorkQueue.AfterDrain 在每次执行过数据请求后调用。
    /// </summary>
    public static void RefreshView()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null)
        {
            return;
        }
        var mode = PluginConfig.Load().ViewRefresh;
        if (string.Equals(mode, "none", StringComparison.OrdinalIgnoreCase))
        {
            return;
        }
        // 只调 Editor.UpdateScreen() 不够：在命令之外写进数据库的实体并没有进视口的显示列表，
        // 于是画面要等窗口重新被激活才更新。
        // Regen() 才是重建显示列表那一步，大图上代价明显，所以留了 view_refresh 开关。
        if (!string.Equals(mode, "screen", StringComparison.OrdinalIgnoreCase))
        {
            doc.Editor.Regen();
        }
        doc.Editor.UpdateScreen();
        ForceAppScreenUpdate();
    }

    private static void ForceAppScreenUpdate()
    {
        try
        {
            Autodesk.AutoCAD.ApplicationServices.Core.Application.UpdateScreen();
        }
        catch (System.Exception ex)
        {
            PluginDiag.Log("Core.Application.UpdateScreen failed: " + ex.Message);
        }
    }

    public static Dictionary<string, object> ListDocuments()
    {
        StatusManager.Instance.SetStatus("获取文档列表", 10, "正在读取当前会话中已打开的图形文档...");
        try
        {
            var docs = Application.DocumentManager;
            var list = new List<Dictionary<string, object>>();
            var count = 0;
            foreach (Document d in docs)
            {
                var active = docs.MdiActiveDocument != null && docs.MdiActiveDocument == d;
                list.Add(JsonUtil.Obj("name", d.Name, "path", d.Name, "active", active));
                count++;
            }
            StatusManager.Instance.SetStatus("获取文档列表", 100, $"完成：已返回 {count} 个文档。");
            return JsonUtil.Obj("ok", true, "documents", list);
        }
        catch (Exception ex)
        {
            StatusManager.Instance.SetStatus("获取文档列表", 100, $"失败：{ex.Message}");
            // 以前这里返回空表且不带 ok，MCP 侧会当成成功，异常被彻底吞掉
            return JsonUtil.Obj("ok", false, "error", ex.GetType().Name, "message", ex.Message, "documents", new List<Dictionary<string, object>>());
        }
    }

    /// <summary>
    /// 执行文字相关逻辑。
    /// </summary>
    public static Dictionary<string, object> AddText(double x, double y, string text, double height, double rotationDeg, string layer, string style, string align, string onEntityId)
    {
        var s = text ?? "";
        if (s.Length > 40) s = s.Substring(0, 40) + "…";
        var layerPart = string.IsNullOrWhiteSpace(layer) ? "默认" : layer;
        StatusManager.Instance.SetStatus("添加文本标注", 10, $"处理中：创建文本（位置: {x:F2},{y:F2}；高度: {height:F2}；旋转: {rotationDeg:F2}°；图层: {layerPart}；内容: {s}）");
        try
        {
            var result = WithModel((tr, db, model) => AddTextCore(tr, db, model, x, y, text, height, rotationDeg, layer, style, align, onEntityId));
            // 锚点句柄查不到时核心直接回 ok:false，那份返回体里没有 entity_id：
            // 照原样取键会把干净的人话错误换成 KeyNotFoundException 抛给桥端
            var stepOk = result.ContainsKey("ok") && result["ok"] is bool okFlag && okFlag;
            StatusManager.Instance.SetStatus("添加文本标注", 100, stepOk
                ? $"完成：文本已写入模型空间（entity_id={result["entity_id"]}）。"
                : $"失败：{Convert.ToString(result["error"])}");
            return result;
        }
        catch (Exception ex)
        {
            StatusManager.Instance.SetStatus("添加文本标注", 100, $"失败：{ex.Message}");
            throw;
        }
    }

    internal static Dictionary<string, object> AddTextCore(Transaction tr, Database db, BlockTableRecord model, double x, double y, string text, double height, double rotationDeg, string layer, string style, string align, string onEntityId)
    {
        bool substituted;
        var styleId = TextStyleUtil.Resolve(db, tr, style, out substituted);

        // 传了对象句柄，中心就由这张图自己算：调用方（模型）抄 500 个中心坐标时是拿等差数列外推的，
        // 实测 0/50 命中、中位偏 161 个单位（块宽才 3.2）。给它一个不用写坐标的写法。
        var anchored = !string.IsNullOrWhiteSpace(onEntityId);
        var positionFrom = "arguments";
        var anchorHandle = "";
        if (anchored)
        {
            ObjectId anchorId;
            string anchorErr;
            if (!TryGetObjectIdFromHandle(db, onEntityId, out anchorId, out anchorErr))
            {
                return JsonUtil.Obj("ok", false, "error", anchorErr, "anchor_entity_id", onEntityId.Trim());
            }
            var anchor = tr.GetObject(anchorId, OpenMode.ForRead) as Entity;
            if (anchor == null)
            {
                return JsonUtil.Obj("ok", false, "error", "anchor entity not readable: " + onEntityId,
                    "anchor_entity_id", onEntityId.Trim());
            }
            try
            {
                var aext = anchor.GeometricExtents;
                x = (aext.MinPoint.X + aext.MaxPoint.X) / 2.0;
                y = (aext.MinPoint.Y + aext.MaxPoint.Y) / 2.0;
            }
            catch
            {
                return JsonUtil.Obj("ok", false, "error", "entity has no geometric extents: " + onEntityId,
                    "anchor_entity_id", onEntityId.Trim());
            }
            positionFrom = "entity_center";
            anchorHandle = onEntityId.Trim();
        }

        var t = new DBText();
        t.Position = new Point3d(x, y, 0.0);
        t.TextString = text ?? "";
        t.Height = height;
        // MCP 侧 cad.add_text 的 rotation 是角度，DBText.Rotation 收弧度
        t.Rotation = rotationDeg * Math.PI / 180.0;
        // 不设对齐时 DBText 就是「左边线 + 基线」插在这个点上：把标注放到块中心，
        // 字会整体挂在右上方（实测 ZK500 宽 7.54 → 偏 4.2）。center 才是视觉上的居中。
        // 锚到对象中心时默认就是 center：都说到对象中心了，再把左边线压上去没意义。
        var alignWanted = string.IsNullOrWhiteSpace(align) && anchored ? "center" : align;
        var wantCenter = !string.IsNullOrWhiteSpace(alignWanted)
            && string.Equals(alignWanted.Trim(), "center", StringComparison.OrdinalIgnoreCase);
        var alignApplied = wantCenter ? "center" : "left";
        if (wantCenter)
        {
            t.HorizontalMode = TextHorizontalMode.TextCenter;
            t.VerticalMode = TextVerticalMode.TextVerticalMid;
            t.AlignmentPoint = t.Position;
        }
        // 不显式挂样式就继承当前样式，Standard=txt.shx 时中文一律画成 ?
        t.TextStyleId = styleId;
        // 指定了一个没有中文字形的样式时不能静默 ok：中文会画成 ?，必须回警告
        var styleWarn = "";
        var styleRec = tr.GetObject(styleId, OpenMode.ForRead) as TextStyleTableRecord;
        if (styleRec != null && TextStyleUtil.HasCjk(text) && !TextStyleUtil.CanRenderCjk(styleRec))
        {
            styleWarn = t.TextStyleName + " 无中文字形，中文会显示为 ?；请改用 CAD_MCP_CN 或不传 style 走兜底";
        }
        if (!string.IsNullOrWhiteSpace(layer))
        {
            t.Layer = layer;
        }
        model.AppendEntity(t);
        tr.AddNewlyCreatedDBObject(t, true);
        // 提交前取：样式真实字体形状要回传给调用方，否则中文画成 ? 时无从定位。
        // 图层/样式名也一并读进返回字典——核心不 Commit，WithModel 提交后再读已不安全。
        var fontInfo = TextStyleUtil.DescribeFont(tr, styleId);
        return JsonUtil.Obj(
            "ok", true,
            "entity_id", EntityId(t),
            // 生效位置原样回传：锚到对象中心时调用方要能核对「这个号配的是哪个对象、落在哪」，
            // 不必再读一次图（读一次 500 条就是几十万字符）
            "position", new[] { t.Position.X, t.Position.Y },
            "entity", JsonUtil.Obj("type", "TEXT", "layer", t.Layer, "text_style", t.TextStyleName, "text_style_font", fontInfo, "style_substituted", substituted, "style_warns", styleWarn, "align_applied", alignApplied, "position_from", positionFrom, "anchor_entity_id", anchorHandle));
    }

    /// <summary>
    /// 执行标注相关逻辑。
    /// </summary>
    public static Dictionary<string, object> AddDimension(double x1, double y1, double x2, double y2, double offset, string mode, double? textHeight, string layer)
    {
        var m = string.IsNullOrWhiteSpace(mode) ? "aligned" : mode.Trim().ToLowerInvariant();
        var layerPart = string.IsNullOrWhiteSpace(layer) ? "默认" : layer;
        var textH = textHeight.HasValue ? textHeight.Value.ToString("F2", CultureInfo.InvariantCulture) : "默认";
        StatusManager.Instance.SetStatus("添加尺寸标注", 10, $"处理中：创建尺寸标注（模式: {m}；图层: {layerPart}；文字高度: {textH}）");

        try
        {
            var result = WithModel((tr, db, model) => AddDimensionCore(tr, db, model, x1, y1, x2, y2, offset, mode, textHeight, layer));
            StatusManager.Instance.SetStatus("添加尺寸标注", 100, $"完成：尺寸标注已写入模型空间（entity_id={result["entity_id"]}）。");
            return result;
        }
        catch (Exception ex)
        {
            StatusManager.Instance.SetStatus("添加尺寸标注", 100, $"失败：{ex.Message}");
            throw;
        }
    }

    // mode 归一化放在核心里：单条外壳与批量原子链都只递原始 args，一处归一化不会分家
    internal static Dictionary<string, object> AddDimensionCore(Transaction tr, Database db, BlockTableRecord model, double x1, double y1, double x2, double y2, double offset, string mode, double? textHeight, string layer)
    {
        var m = string.IsNullOrWhiteSpace(mode) ? "aligned" : mode.Trim().ToLowerInvariant();
        var p1 = new Point3d(x1, y1, 0.0);
        var p2 = new Point3d(x2, y2, 0.0);
        var midX = (x1 + x2) * 0.5;
        var midY = (y1 + y2) * 0.5;

        Dimension d;
        if (m == "horizontal")
        {
            var dimLinePoint = new Point3d(midX, midY + offset, 0.0);
            d = new RotatedDimension(0.0, p1, p2, dimLinePoint, "", db.Dimstyle);
        }
        else if (m == "vertical")
        {
            var dimLinePoint = new Point3d(midX + offset, midY, 0.0);
            d = new RotatedDimension(Math.PI / 2.0, p1, p2, dimLinePoint, "", db.Dimstyle);
        }
        else
        {
            var dx = x2 - x1;
            var dy = y2 - y1;
            var len = Math.Sqrt(dx * dx + dy * dy);
            if (len <= 1e-9)
            {
                throw new InvalidOperationException("Invalid points: length is zero");
            }
            var nx = -dy / len;
            var ny = dx / len;
            var dimLinePoint = new Point3d(midX + nx * offset, midY + ny * offset, 0.0);
            d = new AlignedDimension(p1, p2, dimLinePoint, "", db.Dimstyle);
        }

        if (textHeight.HasValue && textHeight.Value > 0.0)
        {
            d.Dimtxt = textHeight.Value;
        }
        if (!string.IsNullOrWhiteSpace(layer))
        {
            d.Layer = layer;
        }
        model.AppendEntity(d);
        tr.AddNewlyCreatedDBObject(d, true);
        // 图层在事务内读进返回字典：核心不 Commit，提交后不再依赖已提交对象
        return JsonUtil.Obj("ok", true, "entity_id", EntityId(d), "entity", JsonUtil.Obj("type", "DIMENSION", "mode", m, "layer", d.Layer));
    }

    /// <summary>
    /// 执行ZoomExtents相关逻辑。
    /// </summary>
    public static Dictionary<string, object> ZoomExtents()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null)
        {
            throw new InvalidOperationException("No active document");
        }
        StatusManager.Instance.SetStatus("视图缩放", 10, "处理中：缩放视图至全图范围（ZOOM EXTENTS）...");
        doc.SendStringToExecute("._ZOOM _E ", true, false, false);
        StatusManager.Instance.SetStatus("视图缩放", 100, "完成：已触发缩放至全图范围。");
        return JsonUtil.Obj("ok", true, "view", "extents", "applied", "queued");
    }

    /// <summary>
    /// 执行导出相关逻辑。
    /// </summary>
    public static Dictionary<string, object> ExportPdf(string outputPath, string layout)
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null)
        {
            throw new InvalidOperationException("No active document");
        }
        var layoutPart = string.IsNullOrWhiteSpace(layout) ? "默认" : layout;
        var filePart = string.IsNullOrWhiteSpace(outputPath) ? "未指定" : Path.GetFileName(outputPath);
        StatusManager.Instance.SetStatus("导出PDF", 10, $"处理中：导出 PDF（布局: {layoutPart}；文件: {filePart}）...");
        try
        {
            using (doc.LockDocument())
            {
                PdfPlot.PlotToPdf(doc, outputPath, layout);
            }
            StatusManager.Instance.SetStatus("导出PDF", 100, $"完成：PDF 已导出（{filePart}）。");
            return JsonUtil.Obj("ok", true, "output_path", outputPath);
        }
        catch (Exception ex)
        {
            StatusManager.Instance.SetStatus("导出PDF", 100, $"失败：{ex.Message}");
            throw;
        }
    }
}
}
