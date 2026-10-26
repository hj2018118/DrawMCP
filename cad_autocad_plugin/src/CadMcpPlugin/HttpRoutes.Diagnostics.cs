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
    private async Task<bool> TryHandleDiagnostics(HttpListenerContext ctx, string method, string path)
    {
        if (method == "GET" && string.Equals(path, "/health", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.Health()).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "GET" && string.Equals(path, "/documents", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.ListDocuments()).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        return false;
    }
}
}
