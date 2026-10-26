using System;
using System.Collections.Generic;
using System.Collections.Specialized;
using System.Text.RegularExpressions;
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
    /// 执行文字相关逻辑。
    /// </summary>
    public static Dictionary<string, object> SearchText(NameValueCollection qs)
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null) return JsonUtil.Obj("ok", false, "error", "No active document");
        var query = qs != null ? qs["query"] : null;
        if (string.IsNullOrWhiteSpace(query)) return JsonUtil.Obj("ok", false, "error", "query required");

        var mode = qs != null ? qs["mode"] : null;
        if (string.IsNullOrWhiteSpace(mode)) mode = "substring";

        var caseSensitive = false;
        if (qs != null && !string.IsNullOrWhiteSpace(qs["case_sensitive"]))
        {
            bool.TryParse(qs["case_sensitive"], out caseSensitive);
        }

        var space = qs != null ? qs["space"] : null;
        if (string.IsNullOrWhiteSpace(space)) space = "model";

        var includeBlocks = false;
        if (qs != null && !string.IsNullOrWhiteSpace(qs["include_blocks"]))
        {
            bool.TryParse(qs["include_blocks"], out includeBlocks);
        }

        // 取数不设限制：不传就是全量，传了按这个数分页，没有硬顶
        var maxResults = int.MaxValue;
        if (qs != null && int.TryParse(qs["max_results"], out var t) && t > 0) maxResults = t;

        // 游标与"扫完整个范围数总数"是开关，不是默认值：都不传时取数行为与今天一字不变
        var offset = 0;
        if (qs != null && int.TryParse(qs["offset"], out var tOff) && tOff > 0) offset = tOff;
        var includeTotal = false;
        if (qs != null && !string.IsNullOrWhiteSpace(qs["include_total"]))
        {
            bool.TryParse(qs["include_total"], out includeTotal);
        }

        double? minX = null;
        double? minY = null;
        double? maxX = null;
        double? maxY = null;
        if (qs != null)
        {
            if (double.TryParse(qs["min_x"], out var t1)) minX = t1;
            if (double.TryParse(qs["min_y"], out var t2)) minY = t2;
            if (double.TryParse(qs["max_x"], out var t3)) maxX = t3;
            if (double.TryParse(qs["max_y"], out var t4)) maxY = t4;
        }
        var hasBounds = minX.HasValue && minY.HasValue && maxX.HasValue && maxY.HasValue;

        Regex re = null;
        if (string.Equals(mode, "regex", StringComparison.OrdinalIgnoreCase))
        {
            try
            {
                re = new Regex(query, caseSensitive ? RegexOptions.None : RegexOptions.IgnoreCase);
            }
            catch
            {
                re = null;
            }
        }

        using (doc.LockDocument())
        {
            var db = doc.Database;
            using var tr = db.TransactionManager.StartTransaction();
            var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);

            var matches = new List<Dictionary<string, object>>();
            var truncated = false;
            // matched 数的是「范围内匹配到第几条」，与这一页装了几条是两件事：
            // 只有把它单独记下来，offset 翻页与 include_total 才有依据，也才说得出总共几条
            var matched = 0;

            if (string.Equals(space, "model", StringComparison.OrdinalIgnoreCase) || string.Equals(space, "both", StringComparison.OrdinalIgnoreCase))
            {
                ScanTextInBtr(tr, (BlockTableRecord)tr.GetObject(bt[BlockTableRecord.ModelSpace], OpenMode.ForRead), "model", query, re, caseSensitive, includeBlocks, hasBounds, minX, minY, maxX, maxY, maxResults, offset, includeTotal, matches, ref matched, ref truncated);
            }
            if ((!truncated || includeTotal) && (string.Equals(space, "paper", StringComparison.OrdinalIgnoreCase) || string.Equals(space, "both", StringComparison.OrdinalIgnoreCase)))
            {
                ScanTextInBtr(tr, (BlockTableRecord)tr.GetObject(bt[BlockTableRecord.PaperSpace], OpenMode.ForRead), "paper", query, re, caseSensitive, includeBlocks, hasBounds, minX, minY, maxX, maxY, maxResults, offset, includeTotal, matches, ref matched, ref truncated);
            }

            tr.Commit();
            var returned = matches.Count;
            // 总数只在我们真的扫完整个范围（或对方就是要总数）时才给得起；
            // 到上限收手那一刻后面的实体没打开，报出来的数就是编的
            var totalKnown = includeTotal || !truncated;
            var hasMore = totalKnown ? matched > offset + returned : true;
            var data = JsonUtil.Obj(
                "matches", matches,
                "returned", returned,
                "offset", offset,
                "max_results", (object)(maxResults == int.MaxValue ? (int?)null : maxResults),
                "truncated", truncated,
                "has_more", hasMore,
                "next_offset", hasMore ? (object)(offset + returned) : null);
            if (totalKnown) data["total_matched"] = matched;
            return JsonUtil.Obj("ok", true, "data", data);
        }
    }

    private static void ScanTextInBtr(
        Transaction tr,
        BlockTableRecord btr,
        string space,
        string query,
        Regex re,
        bool caseSensitive,
        bool includeBlocks,
        bool hasBounds,
        double? minX,
        double? minY,
        double? maxX,
        double? maxY,
        int maxResults,
        int offset,
        bool includeTotal,
        List<Dictionary<string, object>> matches,
        ref int matched,
        ref bool truncated
    )
    {
        foreach (ObjectId id in btr)
        {
            // 只要一页时到上限就收手（与今天一致，后面的实体不再打开）；
            // 要总数时不能收手，否则报出来的 total_matched 是半程数
            if (!includeTotal && matches.Count >= maxResults)
            {
                truncated = true;
                return;
            }
            var ent = tr.GetObject(id, OpenMode.ForRead) as Entity;
            if (ent == null) continue;

            if (hasBounds)
            {
                try
                {
                    var ext = ent.GeometricExtents;
                    if (ext.MaxPoint.X < minX.Value || ext.MinPoint.X > maxX.Value || ext.MaxPoint.Y < minY.Value || ext.MinPoint.Y > maxY.Value)
                    {
                        continue;
                    }
                }
                catch
                {
                    continue;
                }
            }

            var dxf = ent.GetRXClass().DxfName;
            var layer = ent.Layer;

            var dt = ent as DBText;
            if (dt != null)
            {
                var plain = dt.TextString ?? "";
                if (IsMatch(plain, query, re, caseSensitive))
                {
                    if (ShouldCollect(ref matched, matches.Count, offset, maxResults))
                    matches.Add(JsonUtil.Obj(
                        "entity_id", dt.Handle.ToString(),
                        "type", dxf,
                        "layer", layer,
                        "plain_text", plain,
                        "position", new[] { dt.Position.X, dt.Position.Y },
                        "rotation_deg", dt.Rotation * 180.0 / Math.PI,
                        "height", dt.Height,
                        "space", space,
                        "block_path", null
                    ));
                }
                continue;
            }

            var mt = ent as MText;
            if (mt != null)
            {
                var plain = "";
                try
                {
                    plain = mt.Text ?? "";
                }
                catch
                {
                    plain = mt.Contents ?? "";
                    plain = plain.Replace("\\P", "\n");
                }
                if (IsMatch(plain, query, re, caseSensitive))
                {
                    if (ShouldCollect(ref matched, matches.Count, offset, maxResults))
                    matches.Add(JsonUtil.Obj(
                        "entity_id", mt.Handle.ToString(),
                        "type", dxf,
                        "layer", layer,
                        "plain_text", plain,
                        "position", new[] { mt.Location.X, mt.Location.Y },
                        "rotation_deg", mt.Rotation * 180.0 / Math.PI,
                        "height", mt.TextHeight,
                        "space", space,
                        "block_path", null
                    ));
                }
                continue;
            }

            var dim = ent as Dimension;
            if (dim != null)
            {
                var plain = dim.DimensionText;
                if (string.IsNullOrWhiteSpace(plain))
                {
                    try
                    {
                        plain = dim.Measurement.ToString();
                    }
                    catch
                    {
                        plain = "";
                    }
                }
                if (IsMatch(plain ?? "", query, re, caseSensitive))
                {
                    var tp = dim.TextPosition;
                    if (ShouldCollect(ref matched, matches.Count, offset, maxResults))
                    matches.Add(JsonUtil.Obj(
                        "entity_id", dim.Handle.ToString(),
                        "type", dxf,
                        "layer", layer,
                        "plain_text", plain ?? "",
                        "position", new[] { tp.X, tp.Y },
                        "rotation_deg", null,
                        "height", null,
                        "space", space,
                        "block_path", null
                    ));
                }
                continue;
            }

            if (includeBlocks)
            {
                var br = ent as BlockReference;
                if (br != null)
                {
                    var blockName = "Block";
                    try
                    {
                        var btr2 = (BlockTableRecord)tr.GetObject(br.BlockTableRecord, OpenMode.ForRead);
                        if (btr2 != null && !string.IsNullOrWhiteSpace(btr2.Name)) blockName = btr2.Name;
                    }
                    catch
                    {
                    }
                    try
                    {
                        foreach (ObjectId aid in br.AttributeCollection)
                        {
                            if (!includeTotal && matches.Count >= maxResults)
                            {
                                truncated = true;
                                return;
                            }
                            if (aid.IsNull) continue;
                            var ar = tr.GetObject(aid, OpenMode.ForRead) as AttributeReference;
                            if (ar == null) continue;
                            var plain = ar.TextString ?? "";
                            if (!IsMatch(plain, query, re, caseSensitive)) continue;
                            if (ShouldCollect(ref matched, matches.Count, offset, maxResults))
                            matches.Add(JsonUtil.Obj(
                                "entity_id", ar.Handle.ToString(),
                                "type", "ATTRIB",
                                "layer", ar.Layer,
                                "plain_text", plain,
                                "position", new[] { ar.Position.X, ar.Position.Y },
                                "rotation_deg", ar.Rotation * 180.0 / Math.PI,
                                "height", ar.Height,
                                "space", "block",
                                "block_path", new[] { blockName }
                            ));
                        }
                    }
                    catch
                    {
                    }
                }
            }
        }
    }

    private static bool ShouldCollect(ref int matched, int pageCount, int offset, int maxResults)
    {
        matched++;
        if (matched <= offset) return false;   // 前面几页已经给过
        return pageCount < maxResults;         // include_total 时到上限只计数，不再进这一页
    }

    private static bool IsMatch(string plain, string query, Regex re, bool caseSensitive)
    {
        if (re != null)
        {
            try
            {
                return re.IsMatch(plain ?? "");
            }
            catch
            {
                return false;
            }
        }
        if (plain == null) plain = "";
        if (query == null) query = "";
        return plain.IndexOf(query, caseSensitive ? StringComparison.Ordinal : StringComparison.OrdinalIgnoreCase) >= 0;
    }
}
}

