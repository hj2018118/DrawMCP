using System;
using System.Net;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed partial class HttpServer
{
    private bool TryHandleViewExport(HttpListenerContext ctx, string method, string path)
    {
        if (method == "POST" && string.Equals(path, "/view/zoom", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var mode = body.ContainsKey("mode") ? Convert.ToString(body["mode"]) : null;
            if (string.Equals(mode, "extents", StringComparison.OrdinalIgnoreCase))
            {
                var data = WorkQueue.Enqueue(() => CadOps.ZoomExtents());
                WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
                return true;
            }
            WriteJson(ctx, 400, JsonUtil.Obj("ok", false, "error", "unsupported mode"));
            return true;
        }

        if (method == "POST" && string.Equals(path, "/export/pdf", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var outputPath = body.ContainsKey("output_path") ? Convert.ToString(body["output_path"]) : "";
            var layout = body.ContainsKey("layout") ? Convert.ToString(body["layout"]) : null;
            if (string.IsNullOrWhiteSpace(outputPath))
            {
                WriteJson(ctx, 400, JsonUtil.Obj("ok", false, "error", "output_path required"));
                return true;
            }
            if (!_cfg.IsPathAllowed(outputPath))
            {
                // 只说"不允许"等于没报错：被拒的是哪条、允许写到哪，调用方一条都推不出来
                WriteJson(ctx, 403, JsonUtil.Obj("ok", false, "error", "path not allowed",
                    "rejected_path", outputPath,
                    "allowed_dir", _cfg.ExportWhitelistDir));
                return true;
            }
            var data = WorkQueue.Enqueue(() => CadOps.ExportPdf(outputPath, layout));
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }

        return false;
    }
}
}
