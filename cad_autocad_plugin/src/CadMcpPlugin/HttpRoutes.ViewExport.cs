using System;
using System.Net;
using System.Threading.Tasks;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed partial class HttpServer
{
    private async Task<bool> TryHandleViewExport(HttpListenerContext ctx, string method, string path)
    {
        if (method == "POST" && string.Equals(path, "/view/zoom", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var mode = body.ContainsKey("mode") ? Convert.ToString(body["mode"]) : null;
            if (string.Equals(mode, "extents", StringComparison.OrdinalIgnoreCase))
            {
                var data = await WorkQueue.Enqueue(() => CadOps.ZoomExtents()).ConfigureAwait(false);
                await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
                return true;
            }
            await WriteJson(ctx, 400, JsonUtil.Obj("ok", false, "error", "unsupported mode")).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/export/pdf", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var outputPath = body.ContainsKey("output_path") ? Convert.ToString(body["output_path"]) : "";
            var layout = body.ContainsKey("layout") ? Convert.ToString(body["layout"]) : null;
            if (string.IsNullOrWhiteSpace(outputPath))
            {
                await WriteJson(ctx, 400, JsonUtil.Obj("ok", false, "error", "output_path required")).ConfigureAwait(false);
                return true;
            }
            if (!_cfg.IsPathAllowed(outputPath))
            {
                // 只说"不允许"等于没报错：被拒的是哪条、允许写到哪，调用方一条都推不出来
                await WriteJson(ctx, 403, JsonUtil.Obj("ok", false, "error", "path not allowed",
                    "rejected_path", outputPath,
                    "allowed_dir", _cfg.ExportWhitelistDir)).ConfigureAwait(false);
                return true;
            }
            var data = await WorkQueue.Enqueue(() => CadOps.ExportPdf(outputPath, layout)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        return false;
    }
}
}
