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
    private async Task<bool> TryHandleDocuments(HttpListenerContext ctx, string method, string path)
    {
        if (method == "GET" && string.Equals(path, "/documents/active", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.GetActiveDocument()).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/documents/activate", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var name = body.ContainsKey("name") ? Convert.ToString(body["name"]) : null;
            var docPath = body.ContainsKey("path") ? Convert.ToString(body["path"]) : null;
            var data = await WorkQueue.Enqueue(() => CadOps.ActivateDocument(name, docPath)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/documents/new", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var template = body.ContainsKey("template") ? Convert.ToString(body["template"]) : null;
            var data = await WorkQueue.Enqueue(() => CadOps.NewDocument(template)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/documents/save", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.SaveDocument()).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/documents/save_as", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var outputPath = body.ContainsKey("output_path") ? Convert.ToString(body["output_path"]) : "";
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
            var data = await WorkQueue.Enqueue(() => CadOps.SaveDocumentAs(outputPath)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/documents/close", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            bool? saveChanges = null;
            if (body.ContainsKey("save_changes") && body["save_changes"] != null)
            {
                saveChanges = Convert.ToBoolean(body["save_changes"]);
            }
            var data = await WorkQueue.Enqueue(() => CadOps.CloseActiveDocument(saveChanges)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "GET" && string.Equals(path, "/layouts", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.ListLayouts()).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/layouts/current", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var name = body.ContainsKey("name") ? Convert.ToString(body["name"]) : null;
            var data = await WorkQueue.Enqueue(() => CadOps.SetCurrentLayout(name)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        return false;
    }
}
}

